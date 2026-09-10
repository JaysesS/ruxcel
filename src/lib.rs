use std::cell::RefCell;
use std::collections::{HashMap, HashSet};
use std::io::{Cursor, Read, Write};
use std::path::{Path, PathBuf};
use std::rc::Rc;

use arrow_array::{
    Array, ArrayRef, BooleanArray, Date32Array, Date64Array, Decimal128Array, Decimal256Array,
    Float32Array, Float64Array, Int16Array, Int32Array, Int64Array, Int8Array, LargeStringArray,
    StringArray, TimestampMicrosecondArray, TimestampMillisecondArray, TimestampNanosecondArray,
    TimestampSecondArray, UInt16Array, UInt32Array, UInt64Array, UInt8Array,
};
use arrow_cast::cast;
use arrow_schema::{DataType, TimeUnit};
use calamine::{Data, Reader, Xlsx};
use pyo3::exceptions::{
    PyAttributeError, PyImportError, PyRuntimeError, PyTypeError, PyUserWarning, PyValueError,
};
use pyo3::prelude::*;
use pyo3::types::{PyAny, PyBool, PyBytes, PyDict, PyType};
use pyo3::PyTypeInfo;
use pyo3_arrow::PyTable;
use rust_xlsxwriter::{Format, Formula, Workbook as XlsxWorkbook, XlsxError};
use zip::write::SimpleFileOptions;
use zip::{ZipArchive, ZipWriter};

#[pyclass(unsendable)]
struct Workbook {
    state: Rc<RefCell<WorkbookState>>,
    origin: Option<Vec<u8>>,
}

#[pyclass(skip_from_py_object)]
struct OpenOptions {
    warn_on_unsupported_artifacts: bool,
}

struct WorkbookState {
    worksheets: Vec<String>,
    values: HashMap<(usize, usize, usize), CellValue>,
    patches: HashMap<(usize, usize, usize), CellValue>,
    styles: HashMap<(usize, usize, usize), StyleData>,
    named_styles: HashMap<String, StyleData>,
    column_widths: HashMap<(usize, usize), f64>,
    row_heights: HashMap<(usize, usize), f64>,
    freeze_panes: HashMap<usize, (usize, usize)>,
    merges: Vec<Merge>,
    clears: HashSet<(usize, usize, usize)>,
    clear_sheets: HashSet<usize>,
}

#[derive(Clone, PartialEq)]
struct Merge {
    sheet: usize,
    first_row: usize,
    first_column: usize,
    last_row: usize,
    last_column: usize,
}

type Layout = (Vec<(usize, f64)>, Vec<(usize, f64)>, Option<(usize, usize)>);

#[derive(Clone)]
struct StyleData {
    number_format: String,
    font: FontData,
}

#[derive(Clone)]
struct FontData {
    bold: bool,
    color: Option<String>,
}

#[derive(Clone)]
enum NumberFormatPatch {
    Unset,
    Reset,
    Set(String),
}

#[derive(Clone)]
struct FontPatch {
    bold: Option<Option<bool>>,
    color: Option<Option<String>>,
}

#[derive(Clone)]
enum FontStylePatch {
    Unset,
    Reset,
    Set(FontPatch),
}

#[pyclass(skip_from_py_object)]
#[derive(Clone)]
struct Font {
    patch: FontPatch,
}

#[pyclass(skip_from_py_object)]
#[derive(Clone)]
struct Style {
    patch: NumberFormatPatch,
    font: FontStylePatch,
}

#[derive(Clone)]
enum CellValue {
    Text(String),
    Number(f64),
    Boolean(bool),
    Blank,
    Date(DateValue),
    DateTime(DateTimeValue),
    Formula(String),
    Link(String),
    Error(&'static str),
}

#[derive(Clone)]
struct DateValue {
    year: i32,
    month: u8,
    day: u8,
}

#[derive(Clone)]
struct DateTimeValue {
    date: DateValue,
    hour: u8,
    minute: u8,
    second: u8,
    microsecond: u32,
}

#[pyclass(unsendable)]
struct ReadWorkbook {
    state: Rc<RefCell<WorkbookState>>,
}

#[pyclass(unsendable)]
struct Worksheet {
    index: usize,
    state: Rc<RefCell<WorkbookState>>,
}

#[pyclass(unsendable)]
struct Range {
    sheet: usize,
    first_row: usize,
    first_column: usize,
    last_row: usize,
    last_column: usize,
    state: Rc<RefCell<WorkbookState>>,
}

#[pyclass(unsendable)]
struct Cell {
    value: String,
    number: Option<f64>,
    boolean: Option<bool>,
    date: Option<DateValue>,
    datetime: Option<DateTimeValue>,
    formula: Option<String>,
    link: Option<String>,
    error: Option<&'static str>,
    style: StyleData,
    position: (usize, usize, usize),
    state: Rc<RefCell<WorkbookState>>,
    kind: &'static str,
}

#[pymethods]
impl Workbook {
    #[classmethod]
    #[pyo3(signature = (named_styles=None))]
    fn new(_: &Bound<'_, PyType>, named_styles: Option<&Bound<'_, PyDict>>) -> PyResult<Self> {
        let mut styles = HashMap::new();
        if let Some(named_styles) = named_styles {
            for (name, style) in named_styles.iter() {
                styles.insert(
                    name.extract::<String>()?,
                    style.extract::<PyRef<'_, Style>>()?.resolve_full(),
                );
            }
        }
        Ok(Self {
            state: Rc::new(RefCell::new(WorkbookState {
                worksheets: Vec::new(),
                values: HashMap::new(),
                patches: HashMap::new(),
                styles: HashMap::new(),
                named_styles: styles,
                column_widths: HashMap::new(),
                row_heights: HashMap::new(),
                freeze_panes: HashMap::new(),
                merges: Vec::new(),
                clears: HashSet::new(),
                clear_sheets: HashSet::new(),
            })),
            origin: None,
        })
    }

    #[classmethod]
    fn open_read_bytes(_: &Bound<'_, PyType>, bytes: &[u8]) -> PyResult<ReadWorkbook> {
        let bytes = bytes.to_vec();
        let mut workbook = Xlsx::new(Cursor::new(&bytes))
            .map_err(|error| PyValueError::new_err(error.to_string()))?;
        Ok(ReadWorkbook {
            state: Rc::new(RefCell::new(WorkbookState::from_xlsx(
                &mut workbook,
                &bytes,
            )?)),
        })
    }

    #[classmethod]
    fn open_read(_: &Bound<'_, PyType>, path: PathBuf) -> PyResult<ReadWorkbook> {
        let bytes =
            std::fs::read(path).map_err(|error| PyValueError::new_err(error.to_string()))?;
        let mut workbook = Xlsx::new(Cursor::new(&bytes))
            .map_err(|error| PyValueError::new_err(error.to_string()))?;
        Ok(ReadWorkbook {
            state: Rc::new(RefCell::new(WorkbookState::from_xlsx(
                &mut workbook,
                &bytes,
            )?)),
        })
    }

    #[classmethod]
    #[pyo3(signature = (bytes, options=None))]
    fn open_edit_bytes(
        _: &Bound<'_, PyType>,
        bytes: &[u8],
        options: Option<&OpenOptions>,
        py: Python<'_>,
    ) -> PyResult<Self> {
        let origin = bytes.to_vec();
        warn_unsupported_artifacts(
            py,
            &origin,
            options.is_none_or(|options| options.warn_on_unsupported_artifacts),
        )?;
        let mut workbook = Xlsx::new(Cursor::new(&origin))
            .map_err(|error| PyValueError::new_err(error.to_string()))?;
        Ok(Self {
            state: Rc::new(RefCell::new(WorkbookState::from_xlsx(
                &mut workbook,
                &origin,
            )?)),
            origin: Some(origin),
        })
    }

    #[classmethod]
    #[pyo3(signature = (path, options=None))]
    fn open_edit(
        _: &Bound<'_, PyType>,
        path: PathBuf,
        options: Option<&OpenOptions>,
        py: Python<'_>,
    ) -> PyResult<Self> {
        let origin =
            std::fs::read(path).map_err(|error| PyValueError::new_err(error.to_string()))?;
        warn_unsupported_artifacts(
            py,
            &origin,
            options.is_none_or(|options| options.warn_on_unsupported_artifacts),
        )?;
        let mut workbook = Xlsx::new(Cursor::new(&origin))
            .map_err(|error| PyValueError::new_err(error.to_string()))?;
        Ok(Self {
            state: Rc::new(RefCell::new(WorkbookState::from_xlsx(
                &mut workbook,
                &origin,
            )?)),
            origin: Some(origin),
        })
    }

    fn add_worksheet(&mut self, name: String) -> PyResult<Worksheet> {
        let mut state = self.state.borrow_mut();
        validate_worksheet_name(&name, &state.worksheets)?;
        let index = state.worksheets.len();
        state.worksheets.push(name);
        Ok(Worksheet {
            index,
            state: Rc::clone(&self.state),
        })
    }

    fn worksheet(&self, name: String) -> PyResult<Worksheet> {
        let index = self
            .state
            .borrow()
            .worksheets
            .iter()
            .position(|worksheet| worksheet == &name)
            .ok_or_else(|| {
                PyValueError::new_err(format!("worksheet: worksheet not found: {name}"))
            })?;
        Ok(Worksheet {
            index,
            state: Rc::clone(&self.state),
        })
    }

    fn to_bytes<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyBytes>> {
        let bytes = self.to_xlsx_bytes().map_err(PyRuntimeError::new_err)?;
        Ok(PyBytes::new(py, &bytes))
    }

    fn save(&self, path: PathBuf) -> PyResult<()> {
        self.save_to_path(&path).map_err(PyRuntimeError::new_err)
    }

    fn commit(&self) {}
}

#[pymethods]
impl OpenOptions {
    #[new]
    #[pyo3(signature = (warn_on_unsupported_artifacts=true))]
    fn new(warn_on_unsupported_artifacts: bool) -> Self {
        Self {
            warn_on_unsupported_artifacts,
        }
    }
}

#[pymethods]
impl Style {
    #[new]
    #[pyo3(signature = (**kwargs))]
    fn new(kwargs: Option<&Bound<'_, PyDict>>) -> PyResult<Self> {
        let patch = match kwargs.and_then(|kwargs| kwargs.get_item("number_format").ok().flatten())
        {
            None => NumberFormatPatch::Unset,
            Some(value) if value.is_none() => NumberFormatPatch::Reset,
            Some(value) => {
                let number_format = value.extract::<String>()?;
                if number_format.is_empty() {
                    return Err(PyValueError::new_err(
                        "Style: number_format must not be empty",
                    ));
                }
                NumberFormatPatch::Set(number_format)
            }
        };
        let font = match kwargs.and_then(|kwargs| kwargs.get_item("font").ok().flatten()) {
            None => FontStylePatch::Unset,
            Some(value) if value.is_none() => FontStylePatch::Reset,
            Some(value) => FontStylePatch::Set(value.extract::<PyRef<'_, Font>>()?.patch.clone()),
        };
        Ok(Self { patch, font })
    }

    #[getter]
    fn number_format(&self) -> Option<String> {
        match &self.patch {
            NumberFormatPatch::Unset => None,
            NumberFormatPatch::Reset => Some("General".to_owned()),
            NumberFormatPatch::Set(number_format) => Some(number_format.clone()),
        }
    }

    #[getter]
    fn font(&self) -> Option<Font> {
        match &self.font {
            FontStylePatch::Unset => None,
            FontStylePatch::Reset => Some(Font {
                patch: full_font_patch(&default_font()),
            }),
            FontStylePatch::Set(patch) => Some(Font {
                patch: patch.clone(),
            }),
        }
    }

    fn apply(&self, patch: &Style) -> Self {
        let data = patch.apply_to(self.resolve_full());
        Self {
            patch: NumberFormatPatch::Set(data.number_format.clone()),
            font: FontStylePatch::Set(full_font_patch(&data.font)),
        }
    }
}

#[pymethods]
impl Font {
    #[new]
    #[pyo3(signature = (**kwargs))]
    fn new(kwargs: Option<&Bound<'_, PyDict>>) -> PyResult<Self> {
        let value = |name| kwargs.and_then(|kwargs| kwargs.get_item(name).ok().flatten());
        let bold = value("bold")
            .map(|item| {
                if item.is_none() {
                    Ok(None)
                } else {
                    item.extract::<bool>().map(Some)
                }
            })
            .transpose()?;
        let color = value("color")
            .map(|item| {
                if item.is_none() {
                    Ok(None)
                } else {
                    item.extract::<String>().map(Some)
                }
            })
            .transpose()?;
        Ok(Self {
            patch: FontPatch { bold, color },
        })
    }

    #[getter]
    fn bold(&self) -> Option<bool> {
        self.patch.bold.flatten()
    }

    #[getter]
    fn color(&self) -> Option<String> {
        self.patch.color.clone().flatten()
    }
}

impl Style {
    fn resolve_full(&self) -> StyleData {
        self.apply_to(default_style())
    }

    fn apply_to(&self, mut style: StyleData) -> StyleData {
        match &self.patch {
            NumberFormatPatch::Unset => {}
            NumberFormatPatch::Reset => style = default_style(),
            NumberFormatPatch::Set(number_format) => style.number_format = number_format.clone(),
        }
        match &self.font {
            FontStylePatch::Unset => {}
            FontStylePatch::Reset => style.font = default_font(),
            FontStylePatch::Set(patch) => apply_font_patch(&mut style.font, patch),
        }
        style
    }
}

fn default_style() -> StyleData {
    StyleData {
        number_format: "General".to_owned(),
        font: default_font(),
    }
}

fn default_font() -> FontData {
    FontData {
        bold: false,
        color: None,
    }
}

fn full_font_patch(font: &FontData) -> FontPatch {
    FontPatch {
        bold: Some(Some(font.bold)),
        color: Some(font.color.clone()),
    }
}

fn apply_font_patch(font: &mut FontData, patch: &FontPatch) {
    if let Some(bold) = patch.bold {
        font.bold = bold.unwrap_or(false);
    }
    if let Some(color) = &patch.color {
        font.color = color.clone();
    }
}

impl Workbook {
    fn build_xlsx(&self) -> Result<XlsxWorkbook, XlsxError> {
        let state = self.state.borrow();
        let mut workbook = XlsxWorkbook::new();

        for (index, name) in state.worksheets.iter().enumerate() {
            let worksheet = workbook.add_worksheet();
            worksheet.set_name(name)?;
            for (&(sheet, column), &width) in &state.column_widths {
                if sheet == index {
                    worksheet.set_column_width(column as u16, width)?;
                }
            }
            for (&(sheet, row), &height) in &state.row_heights {
                if sheet == index {
                    worksheet.set_row_height(row as u32, height)?;
                }
            }
            if let Some(&(rows, columns)) = state.freeze_panes.get(&index) {
                worksheet.set_freeze_panes(rows as u32, columns as u16)?;
            }
            for (&(worksheet_index, row, column), value) in &state.values {
                if worksheet_index == index {
                    match value {
                        CellValue::Text(value) => {
                            worksheet.write_string(row as u32, column as u16, value)?;
                        }
                        CellValue::Number(value) => {
                            let style = state
                                .styles
                                .get(&(worksheet_index, row, column))
                                .cloned()
                                .unwrap_or_else(default_style);
                            if style.number_format == "General" {
                                worksheet.write_number(row as u32, column as u16, *value)?;
                            } else {
                                worksheet.write_with_format(
                                    row as u32,
                                    column as u16,
                                    *value,
                                    &Format::new().set_num_format(&style.number_format),
                                )?;
                            }
                        }
                        CellValue::Boolean(value) => {
                            worksheet.write_boolean(row as u32, column as u16, *value)?;
                        }
                        CellValue::Blank => {}
                        CellValue::Date(value) => {
                            let format = Format::new().set_num_format("yyyy-mm-dd");
                            worksheet.write_with_format(
                                row as u32,
                                column as u16,
                                date_to_serial(value),
                                &format,
                            )?;
                        }
                        CellValue::DateTime(value) => {
                            let format = Format::new().set_num_format("yyyy-mm-dd hh:mm:ss");
                            worksheet.write_with_format(
                                row as u32,
                                column as u16,
                                datetime_to_serial(value),
                                &format,
                            )?;
                        }
                        CellValue::Formula(value) => {
                            worksheet.write_formula(
                                row as u32,
                                column as u16,
                                Formula::new(value),
                            )?;
                        }
                        CellValue::Link(value) => {
                            worksheet.write_url(row as u32, column as u16, value.as_str())?;
                        }
                        CellValue::Error(value) => {
                            worksheet.write_string(row as u32, column as u16, *value)?;
                        }
                    }
                }
            }
        }

        Ok(workbook)
    }

    fn to_xlsx_bytes(&self) -> Result<Vec<u8>, String> {
        if let Some(origin) = &self.origin {
            let state = self.state.borrow();
            return patch_xlsx(origin, &state);
        }
        let bytes = self
            .build_xlsx()
            .and_then(|mut workbook| workbook.save_to_buffer())
            .map_err(|error| error.to_string())?;
        let errors = self
            .state
            .borrow()
            .values
            .iter()
            .filter_map(|(&(sheet, row, column), value)| match value {
                CellValue::Error(error) => Some((sheet, row, column, *error)),
                _ => None,
            })
            .collect::<Vec<_>>();

        write_merges(
            write_error_cells(bytes, &errors)?,
            &self.state.borrow().merges,
        )
    }

    fn save_to_path(&self, path: &Path) -> Result<(), String> {
        let temporary_path = path.with_extension(format!(
            "{}.tmp",
            path.extension()
                .and_then(|extension| extension.to_str())
                .unwrap_or_default()
        ));
        if let Err(error) = self.to_xlsx_bytes().and_then(|bytes| {
            std::fs::write(&temporary_path, bytes).map_err(|error| error.to_string())
        }) {
            let _ = std::fs::remove_file(&temporary_path);
            return Err(error);
        }

        std::fs::rename(&temporary_path, path).map_err(|error| {
            let _ = std::fs::remove_file(&temporary_path);
            error.to_string()
        })
    }
}

impl WorkbookState {
    fn from_xlsx<R: Read + std::io::Seek>(workbook: &mut Xlsx<R>, bytes: &[u8]) -> PyResult<Self> {
        let worksheets = workbook.sheet_names().to_vec();
        let mut values = HashMap::new();
        let mut column_widths = HashMap::new();
        let mut row_heights = HashMap::new();
        let mut freeze_panes = HashMap::new();
        let mut merges = Vec::new();

        for (worksheet, name) in worksheets.iter().enumerate() {
            let range = workbook
                .worksheet_range(name)
                .map_err(|error| PyValueError::new_err(error.to_string()))?;
            if let Some((start_row, start_column)) = range.start() {
                for (row, cells) in range.rows().enumerate() {
                    for (column, cell) in cells.iter().enumerate() {
                        let value = match cell {
                            Data::String(value) => Some(CellValue::Text(value.clone())),
                            Data::Int(value) => Some(CellValue::Number(*value as f64)),
                            Data::Float(value) => Some(CellValue::Number(*value)),
                            Data::Bool(value) => Some(CellValue::Boolean(*value)),
                            Data::Error(value) => {
                                excel_error_from_code(&value.to_string()).map(CellValue::Error)
                            }
                            Data::DateTime(value) => {
                                let serial = value.as_f64();
                                match serial_to_datetime(serial) {
                                    Some(datetime)
                                        if datetime.hour == 0
                                            && datetime.minute == 0
                                            && datetime.second == 0
                                            && datetime.microsecond == 0 =>
                                    {
                                        Some(CellValue::Date(datetime.date))
                                    }
                                    Some(datetime) => Some(CellValue::DateTime(datetime)),
                                    None => Some(CellValue::Number(serial)),
                                }
                            }
                            _ => None,
                        };
                        if let Some(value) = value {
                            values.insert(
                                (
                                    worksheet,
                                    start_row as usize + row,
                                    start_column as usize + column,
                                ),
                                value,
                            );
                        }
                    }
                }
            }

            let formulas = workbook
                .worksheet_formula(name)
                .map_err(|error| PyValueError::new_err(error.to_string()))?;
            if let Some((start_row, start_column)) = formulas.start() {
                for (row, cells) in formulas.rows().enumerate() {
                    for (column, formula) in cells.iter().enumerate() {
                        if !formula.is_empty() {
                            let formula = if formula.starts_with('=') {
                                formula.clone()
                            } else {
                                format!("={formula}")
                            };
                            values.insert(
                                (
                                    worksheet,
                                    start_row as usize + row,
                                    start_column as usize + column,
                                ),
                                CellValue::Formula(formula),
                            );
                        }
                    }
                }
            }

            for (row, column, target) in read_links(bytes, worksheet)? {
                values.insert((worksheet, row, column), CellValue::Link(target));
            }
            let (columns, rows, panes) = read_layout(bytes, worksheet)?;
            column_widths.extend(
                columns
                    .into_iter()
                    .map(|(column, width)| ((worksheet, column), width)),
            );
            row_heights.extend(
                rows.into_iter()
                    .map(|(row, height)| ((worksheet, row), height)),
            );
            if let Some(panes) = panes {
                freeze_panes.insert(worksheet, panes);
            }
            merges.extend(read_merges(bytes, worksheet)?);
        }

        Ok(Self {
            worksheets,
            values,
            patches: HashMap::new(),
            styles: HashMap::new(),
            named_styles: HashMap::new(),
            column_widths,
            row_heights,
            freeze_panes,
            merges,
            clears: HashSet::new(),
            clear_sheets: HashSet::new(),
        })
    }
}

fn write_error_cells(
    bytes: Vec<u8>,
    errors: &[(usize, usize, usize, &'static str)],
) -> Result<Vec<u8>, String> {
    if errors.is_empty() {
        return Ok(bytes);
    }

    let mut archive = ZipArchive::new(Cursor::new(bytes)).map_err(|error| error.to_string())?;
    let mut output = ZipWriter::new(Cursor::new(Vec::new()));
    for index in 0..archive.len() {
        let (name, mut contents) = {
            let mut file = archive.by_index(index).map_err(|error| error.to_string())?;
            let name = file.name().to_owned();
            let mut contents = Vec::new();
            file.read_to_end(&mut contents)
                .map_err(|error| error.to_string())?;
            (name, contents)
        };
        if let Some(sheet) = name
            .strip_prefix("xl/worksheets/sheet")
            .and_then(|name| name.strip_suffix(".xml"))
            .and_then(|name| name.parse::<usize>().ok())
        {
            let mut xml = String::from_utf8(contents).map_err(|error| error.to_string())?;
            for &(_, row, column, error) in errors.iter().filter(|(index, ..)| *index + 1 == sheet)
            {
                replace_error_cell(&mut xml, &cell_reference(row, column), error)?;
            }
            contents = xml.into_bytes();
        }
        output
            .start_file(name, SimpleFileOptions::default())
            .map_err(|error| error.to_string())?;
        output
            .write_all(&contents)
            .map_err(|error| error.to_string())?;
    }
    output
        .finish()
        .map(|cursor| cursor.into_inner())
        .map_err(|error| error.to_string())
}

fn patch_xlsx(origin: &[u8], state: &WorkbookState) -> Result<Vec<u8>, String> {
    let mut archive = ZipArchive::new(Cursor::new(origin)).map_err(|error| error.to_string())?;
    let mut output = ZipWriter::new(Cursor::new(Vec::new()));
    for index in 0..archive.len() {
        let (name, mut contents) = {
            let mut file = archive.by_index(index).map_err(|error| error.to_string())?;
            let name = file.name().to_owned();
            let mut contents = Vec::new();
            file.read_to_end(&mut contents)
                .map_err(|error| error.to_string())?;
            (name, contents)
        };
        if let Some(sheet) = name
            .strip_prefix("xl/worksheets/sheet")
            .and_then(|name| name.strip_suffix(".xml"))
            .and_then(|name| name.parse::<usize>().ok())
        {
            let mut xml = String::from_utf8(contents).map_err(|error| error.to_string())?;
            let worksheet = sheet - 1;
            if state.clear_sheets.contains(&worksheet) {
                clear_sheet_data(&mut xml)?;
            } else {
                for (&(_, row, column), value) in state
                    .patches
                    .iter()
                    .filter(|((index, ..), _)| *index + 1 == sheet)
                {
                    patch_cell(&mut xml, &cell_reference(row, column), value)?;
                }
                for &(_, row, column) in state
                    .clears
                    .iter()
                    .filter(|(index, ..)| *index + 1 == sheet)
                {
                    remove_cell(&mut xml, &cell_reference(row, column))?;
                }
            }
            patch_layout(
                &mut xml,
                worksheet,
                &state.column_widths,
                &state.row_heights,
                &state.freeze_panes,
                state.clear_sheets.contains(&worksheet),
            )?;
            patch_merges(&mut xml, worksheet, &state.merges);
            contents = xml.into_bytes();
        }
        output
            .start_file(name, SimpleFileOptions::default())
            .map_err(|error| error.to_string())?;
        output
            .write_all(&contents)
            .map_err(|error| error.to_string())?;
    }
    output
        .finish()
        .map(|cursor| cursor.into_inner())
        .map_err(|error| error.to_string())
}

fn warn_unsupported_artifacts(py: Python<'_>, bytes: &[u8], enabled: bool) -> PyResult<()> {
    if !enabled {
        return Ok(());
    }
    let mut archive = ZipArchive::new(Cursor::new(bytes))
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    if (0..archive.len()).any(|index| {
        archive.by_index(index).is_ok_and(|file| {
            [
                "xl/charts/",
                "xl/slicers/",
                "xl/activeX/",
                "xl/externalLinks/",
                "xl/drawings/",
            ]
            .iter()
            .any(|prefix| file.name().starts_with(prefix))
        })
    }) {
        PyModule::import(py, "warnings")?.getattr("warn")?.call1((
            "open_edit: unsupported OOXML artifacts may not round-trip",
            PyUserWarning::type_object(py),
        ))?;
    }
    Ok(())
}

fn patch_cell(xml: &mut String, reference: &str, value: &CellValue) -> Result<(), String> {
    let marker = format!("<c r=\"{reference}\"");
    let start = xml
        .find(&marker)
        .ok_or_else(|| format!("missing cell for edit: {reference}"))?;
    let tag_end = xml[start..]
        .find('>')
        .map(|end| start + end)
        .ok_or_else(|| format!("invalid cell: {reference}"))?;
    let tag = &xml[start..=tag_end];
    let end = if tag.ends_with("/>") {
        tag_end + 1
    } else {
        xml[tag_end..]
            .find("</c>")
            .map(|end| tag_end + end + 4)
            .ok_or_else(|| format!("invalid cell: {reference}"))?
    };
    let style = xml_attribute(tag, "s")
        .map(|style| format!(" s=\"{style}\""))
        .unwrap_or_default();
    let replacement = match value {
        CellValue::Text(value) => format!(
            "<c r=\"{reference}\"{style} t=\"inlineStr\"><is><t>{}</t></is></c>",
            xml_escape(value)
        ),
        CellValue::Number(value) => format!("<c r=\"{reference}\"{style}><v>{value}</v></c>"),
        _ => return Err("open_edit: only text and number are supported".to_owned()),
    };
    xml.replace_range(start..end, &replacement);
    Ok(())
}

fn xml_escape(value: &str) -> String {
    value
        .replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
}

fn replace_error_cell(xml: &mut String, reference: &str, error: &str) -> Result<(), String> {
    let marker = format!("<c r=\"{reference}\"");
    let start = xml
        .find(&marker)
        .ok_or_else(|| format!("missing error cell: {reference}"))?;
    let end = xml[start..]
        .find("</c>")
        .map(|end| start + end + 4)
        .ok_or_else(|| format!("invalid error cell: {reference}"))?;
    xml.replace_range(
        start..end,
        &format!("<c r=\"{reference}\" t=\"e\"><v>{error}</v></c>"),
    );
    Ok(())
}

fn read_links(bytes: &[u8], worksheet: usize) -> PyResult<Vec<(usize, usize, String)>> {
    let mut archive = ZipArchive::new(Cursor::new(bytes))
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    let sheet = worksheet + 1;
    let xml = zip_text(&mut archive, &format!("xl/worksheets/sheet{sheet}.xml"))?;
    let relationships = zip_text(
        &mut archive,
        &format!("xl/worksheets/_rels/sheet{sheet}.xml.rels"),
    )
    .unwrap_or_default();
    let mut links = Vec::new();
    let mut remaining = xml.as_str();
    while let Some(start) = remaining.find("<hyperlink ") {
        remaining = &remaining[start..];
        let Some(end) = remaining.find('>') else {
            break;
        };
        let tag = &remaining[..=end];
        if let Some(reference) = xml_attribute(tag, "ref") {
            let target = xml_attribute(tag, "location").or_else(|| {
                xml_attribute(tag, "r:id").and_then(|id| relationship_target(&relationships, &id))
            });
            if let Some(target) = target {
                if let Ok((row, column)) = cell_position(reference.split(':').next().unwrap()) {
                    links.push((row, column, target));
                }
            }
        }
        remaining = &remaining[end + 1..];
    }
    Ok(links)
}

fn zip_text(archive: &mut ZipArchive<Cursor<&[u8]>>, name: &str) -> PyResult<String> {
    let mut file = archive
        .by_name(name)
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    let mut bytes = Vec::new();
    file.read_to_end(&mut bytes)
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    String::from_utf8(bytes).map_err(|error| PyValueError::new_err(error.to_string()))
}

fn read_layout(bytes: &[u8], worksheet: usize) -> PyResult<Layout> {
    let mut archive = ZipArchive::new(Cursor::new(bytes))
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    let xml = zip_text(
        &mut archive,
        &format!("xl/worksheets/sheet{}.xml", worksheet + 1),
    )?;
    let mut columns = Vec::new();
    for tag in xml.split("<col ").skip(1) {
        let tag = tag.split_once('>').map(|(tag, _)| tag).unwrap_or(tag);
        let (Some(min), Some(max), Some(width)) = (
            xml_attribute(tag, "min").and_then(|value| value.parse::<usize>().ok()),
            xml_attribute(tag, "max").and_then(|value| value.parse::<usize>().ok()),
            xml_attribute(tag, "width").and_then(|value| value.parse::<f64>().ok()),
        ) else {
            continue;
        };
        columns.extend((min..=max).map(|column| (column - 1, width)));
    }
    let mut rows = Vec::new();
    for tag in xml.split("<row ").skip(1) {
        let tag = tag.split_once('>').map(|(tag, _)| tag).unwrap_or(tag);
        if let (Some(row), Some(height)) = (
            xml_attribute(tag, "r").and_then(|value| value.parse::<usize>().ok()),
            xml_attribute(tag, "ht").and_then(|value| value.parse::<f64>().ok()),
        ) {
            rows.push((row - 1, height));
        }
    }
    let panes = xml.split("<pane ").nth(1).and_then(|tag| {
        let tag = tag.split_once('>').map(|(tag, _)| tag).unwrap_or(tag);
        let rows = xml_attribute(tag, "ySplit")?.parse::<f64>().ok()? as usize;
        let columns = xml_attribute(tag, "xSplit")
            .and_then(|value| value.parse::<f64>().ok())
            .unwrap_or_default() as usize;
        Some((rows, columns))
    });
    Ok((columns, rows, panes))
}

fn read_merges(bytes: &[u8], worksheet: usize) -> PyResult<Vec<Merge>> {
    let mut archive = ZipArchive::new(Cursor::new(bytes))
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    let xml = zip_text(
        &mut archive,
        &format!("xl/worksheets/sheet{}.xml", worksheet + 1),
    )?;
    Ok(xml
        .split("<mergeCell ")
        .skip(1)
        .filter_map(|tag| xml_attribute(tag, "ref"))
        .filter_map(|range| cell_range(&range).ok())
        .map(|(first_row, first_column, last_row, last_column)| Merge {
            sheet: worksheet,
            first_row,
            first_column,
            last_row,
            last_column,
        })
        .collect())
}

fn write_merges(bytes: Vec<u8>, merges: &[Merge]) -> Result<Vec<u8>, String> {
    let mut archive = ZipArchive::new(Cursor::new(bytes)).map_err(|error| error.to_string())?;
    let mut output = ZipWriter::new(Cursor::new(Vec::new()));
    for index in 0..archive.len() {
        let (name, mut contents) = {
            let mut file = archive.by_index(index).map_err(|error| error.to_string())?;
            let name = file.name().to_owned();
            let mut contents = Vec::new();
            file.read_to_end(&mut contents)
                .map_err(|error| error.to_string())?;
            (name, contents)
        };
        if let Some(sheet) = name
            .strip_prefix("xl/worksheets/sheet")
            .and_then(|name| name.strip_suffix(".xml"))
            .and_then(|name| name.parse::<usize>().ok())
        {
            let mut xml = String::from_utf8(contents).map_err(|error| error.to_string())?;
            patch_merges(&mut xml, sheet - 1, merges);
            contents = xml.into_bytes();
        }
        output
            .start_file(name, SimpleFileOptions::default())
            .map_err(|error| error.to_string())?;
        output
            .write_all(&contents)
            .map_err(|error| error.to_string())?;
    }
    output
        .finish()
        .map(|cursor| cursor.into_inner())
        .map_err(|error| error.to_string())
}

fn patch_merges(xml: &mut String, worksheet: usize, merges: &[Merge]) {
    if let Some(start) = xml.find("<mergeCells") {
        if let Some(end) = xml[start..].find("</mergeCells>") {
            xml.replace_range(start..start + end + 13, "");
        }
    }
    let merges = merges
        .iter()
        .filter(|merge| merge.sheet == worksheet)
        .map(|merge| {
            format!(
                "<mergeCell ref=\"{}:{}\"/>",
                cell_reference(merge.first_row, merge.first_column),
                cell_reference(merge.last_row, merge.last_column)
            )
        })
        .collect::<String>();
    if !merges.is_empty() {
        let merge_cells = format!(
            "<mergeCells count=\"{}\">{merges}</mergeCells>",
            merges.matches("<mergeCell ").count()
        );
        if let Some(start) = xml.find("<hyperlinks") {
            xml.insert_str(start, &merge_cells);
        } else if let Some(start) = xml.find("</worksheet>") {
            xml.insert_str(start, &merge_cells);
        }
    }
}

fn patch_layout(
    xml: &mut String,
    worksheet: usize,
    column_widths: &HashMap<(usize, usize), f64>,
    row_heights: &HashMap<(usize, usize), f64>,
    freeze_panes: &HashMap<usize, (usize, usize)>,
    clear: bool,
) -> Result<(), String> {
    let columns = column_widths
        .iter()
        .filter(|((sheet, _), _)| *sheet == worksheet)
        .map(|((_, column), width)| (*column, *width))
        .collect::<Vec<_>>();
    if !columns.is_empty() {
        let columns = columns
            .into_iter()
            .map(|(column, width)| {
                format!(
                    "<col min=\"{}\" max=\"{}\" width=\"{width}\" customWidth=\"1\"/>",
                    column + 1,
                    column + 1
                )
            })
            .collect::<String>();
        let replacement = format!("<cols>{columns}</cols>");
        if let Some(start) = xml.find("<cols>") {
            let end = xml[start..]
                .find("</cols>")
                .map(|end| start + end + 7)
                .ok_or_else(|| "invalid columns".to_owned())?;
            xml.replace_range(start..end, &replacement);
        } else if let Some(start) = xml.find("<sheetData") {
            xml.insert_str(start, &replacement);
        }
    } else if clear {
        remove_xml_element(xml, "<cols>", "</cols>");
    }
    for ((_, row), height) in row_heights
        .iter()
        .filter(|((sheet, _), _)| *sheet == worksheet)
    {
        let marker = format!("<row r=\"{}\"", row + 1);
        let start = xml
            .find(&marker)
            .ok_or_else(|| format!("missing row for edit: {}", row + 1))?;
        let end = xml[start..]
            .find('>')
            .map(|end| start + end + 1)
            .ok_or_else(|| "invalid row".to_owned())?;
        let tag = replace_xml_attribute(&xml[start..end], "ht", &height.to_string());
        let tag = replace_xml_attribute(&tag, "customHeight", "1");
        xml.replace_range(start..end, &tag);
    }
    if let Some(&(rows, columns)) = freeze_panes.get(&worksheet) {
        let pane = format!("<pane xSplit=\"{columns}\" ySplit=\"{rows}\" state=\"frozen\"/>");
        if let Some(start) = xml.find("<pane ") {
            let end = xml[start..]
                .find('>')
                .map(|end| start + end + 1)
                .ok_or_else(|| "invalid pane".to_owned())?;
            xml.replace_range(start..end, &pane);
        } else if let Some(start) = xml.find("<sheetView") {
            let end = xml[start..]
                .find('>')
                .map(|end| start + end + 1)
                .ok_or_else(|| "invalid sheet view".to_owned())?;
            xml.insert_str(end, &pane);
        }
    } else if clear {
        remove_xml_element(xml, "<pane ", ">");
    }
    Ok(())
}

fn clear_sheet_data(xml: &mut String) -> Result<(), String> {
    let start = xml
        .find("<sheetData")
        .ok_or_else(|| "missing sheet data".to_owned())?;
    let end = xml[start..]
        .find("</sheetData>")
        .map(|end| start + end + 12)
        .ok_or_else(|| "invalid sheet data".to_owned())?;
    xml.replace_range(start..end, "<sheetData/>");
    Ok(())
}

fn remove_cell(xml: &mut String, reference: &str) -> Result<(), String> {
    let marker = format!("<c r=\"{reference}\"");
    let start = xml
        .find(&marker)
        .ok_or_else(|| format!("missing cell for clear: {reference}"))?;
    let tag_end = xml[start..]
        .find('>')
        .map(|end| start + end)
        .ok_or_else(|| format!("invalid cell: {reference}"))?;
    let end = if xml[start..=tag_end].ends_with("/>") {
        tag_end + 1
    } else {
        xml[tag_end..]
            .find("</c>")
            .map(|end| tag_end + end + 4)
            .ok_or_else(|| format!("invalid cell: {reference}"))?
    };
    xml.replace_range(start..end, "");
    Ok(())
}

fn remove_xml_element(xml: &mut String, start_marker: &str, end_marker: &str) {
    if let Some(start) = xml.find(start_marker) {
        if let Some(end) = xml[start..].find(end_marker) {
            xml.replace_range(start..start + end + end_marker.len(), "");
        }
    }
}

fn replace_xml_attribute(tag: &str, name: &str, value: &str) -> String {
    let marker = format!("{name}=\"");
    if let Some(start) = tag.find(&marker) {
        let value_start = start + marker.len();
        if let Some(end) = tag[value_start..].find('"') {
            let mut tag = tag.to_owned();
            tag.replace_range(value_start..value_start + end, value);
            return tag;
        }
    }
    let end = tag.rfind('>').unwrap_or(tag.len());
    format!("{} {name}=\"{value}\"{}", &tag[..end], &tag[end..])
}

fn relationship_target(xml: &str, id: &str) -> Option<String> {
    xml.split("<Relationship ").find_map(|tag| {
        (xml_attribute(tag, "Id").as_deref() == Some(id))
            .then(|| xml_attribute(tag, "Target"))
            .flatten()
    })
}

fn xml_attribute(tag: &str, name: &str) -> Option<String> {
    let marker = format!("{name}=\"");
    let value = tag.split_once(&marker)?.1.split_once('"')?.0;
    Some(
        value
            .replace("&quot;", "\"")
            .replace("&apos;", "'")
            .replace("&lt;", "<")
            .replace("&gt;", ">")
            .replace("&amp;", "&"),
    )
}

#[pymethods]
impl ReadWorkbook {
    fn worksheet(&self, name: String) -> PyResult<Worksheet> {
        let index = self
            .state
            .borrow()
            .worksheets
            .iter()
            .position(|worksheet| worksheet == &name)
            .ok_or_else(|| {
                PyValueError::new_err(format!("worksheet: worksheet not found: {name}"))
            })?;

        Ok(Worksheet {
            index,
            state: Rc::clone(&self.state),
        })
    }
}

#[pymethods]
impl Worksheet {
    #[getter]
    fn name(&self) -> String {
        self.state.borrow().worksheets[self.index].clone()
    }

    fn set_named_style(&self, address: String, name: String) -> PyResult<()> {
        let (row, column) = cell_position(&address)?;
        let mut state = self.state.borrow_mut();
        let style = state
            .named_styles
            .get(&name)
            .cloned()
            .ok_or_else(|| PyErr::new::<pyo3::exceptions::PyKeyError, _>(name))?;
        state.styles.insert((self.index, row, column), style);
        Ok(())
    }

    fn set_column_width(&self, column: String, width: f64) -> PyResult<()> {
        if !width.is_finite() || width <= 0.0 {
            return Err(PyValueError::new_err(
                "set_column_width: width must be positive",
            ));
        }
        let (_, column) = cell_position(&format!("{column}1"))?;
        self.state
            .borrow_mut()
            .column_widths
            .insert((self.index, column), width);
        Ok(())
    }

    fn set_row_height(&self, row: usize, height: f64) -> PyResult<()> {
        if !(1..=1_048_576).contains(&row) || !height.is_finite() || height <= 0.0 {
            return Err(PyValueError::new_err(
                "set_row_height: invalid row or height",
            ));
        }
        self.state
            .borrow_mut()
            .row_heights
            .insert((self.index, row - 1), height);
        Ok(())
    }

    fn freeze_panes(&self, rows: usize, columns: usize) -> PyResult<()> {
        self.state
            .borrow_mut()
            .freeze_panes
            .insert(self.index, (rows, columns));
        Ok(())
    }

    fn column_width(&self, column: String) -> PyResult<Option<f64>> {
        let (_, column) = cell_position(&format!("{column}1"))?;
        Ok(self
            .state
            .borrow()
            .column_widths
            .get(&(self.index, column))
            .copied())
    }

    fn row_height(&self, row: usize) -> PyResult<Option<f64>> {
        if !(1..=1_048_576).contains(&row) {
            return Err(PyValueError::new_err("row_height: invalid row"));
        }
        Ok(self
            .state
            .borrow()
            .row_heights
            .get(&(self.index, row - 1))
            .copied())
    }

    fn frozen_panes(&self) -> Option<(usize, usize)> {
        self.state.borrow().freeze_panes.get(&self.index).copied()
    }

    fn merge(&self, range: String) -> PyResult<()> {
        let (first_row, first_column, last_row, last_column) = cell_range(&range)?;
        if first_row == last_row && first_column == last_column {
            return Err(PyValueError::new_err(
                "merge: range must contain multiple cells",
            ));
        }
        let merge = Merge {
            sheet: self.index,
            first_row,
            first_column,
            last_row,
            last_column,
        };
        let mut state = self.state.borrow_mut();
        if state
            .merges
            .iter()
            .any(|existing| merges_intersect(existing, &merge))
        {
            return Err(PyValueError::new_err(
                "merge: range intersects an existing merge",
            ));
        }
        for row in first_row..=last_row {
            for column in first_column..=last_column {
                if row != first_row || column != first_column {
                    state.values.remove(&(self.index, row, column));
                    state.styles.remove(&(self.index, row, column));
                }
            }
        }
        state.merges.push(merge);
        Ok(())
    }

    fn unmerge(&self, range: String) -> PyResult<()> {
        let (first_row, first_column, last_row, last_column) = cell_range(&range)?;
        let mut state = self.state.borrow_mut();
        let Some(index) = state.merges.iter().position(|merge| {
            merge.sheet == self.index
                && merge.first_row == first_row
                && merge.first_column == first_column
                && merge.last_row == last_row
                && merge.last_column == last_column
        }) else {
            return Err(PyValueError::new_err("unmerge: range is not merged"));
        };
        state.merges.remove(index);
        Ok(())
    }

    fn clear(&self) {
        let mut state = self.state.borrow_mut();
        state.values.retain(|(sheet, _, _), _| *sheet != self.index);
        state
            .patches
            .retain(|(sheet, _, _), _| *sheet != self.index);
        state.styles.retain(|(sheet, _, _), _| *sheet != self.index);
        state.clears.retain(|(sheet, _, _)| *sheet != self.index);
        state
            .column_widths
            .retain(|(sheet, _), _| *sheet != self.index);
        state
            .row_heights
            .retain(|(sheet, _), _| *sheet != self.index);
        state.freeze_panes.remove(&self.index);
        state.merges.retain(|merge| merge.sheet != self.index);
        state.clear_sheets.insert(self.index);
    }

    fn range(&self, address: String) -> PyResult<Range> {
        let (first_row, first_column, last_row, last_column) = cell_range(&address)?;
        Ok(Range {
            sheet: self.index,
            first_row,
            first_column,
            last_row,
            last_column,
            state: Rc::clone(&self.state),
        })
    }

    fn fill_range(&self, address: String, value: &Bound<'_, PyAny>) -> PyResult<()> {
        self.range(address)?.fill(value)
    }

    fn cell(&self, address: String) -> PyResult<Cell> {
        let (row, column) = cell_position(&address)?;
        let state = self.state.borrow();
        let value = state.values.get(&(self.index, row, column)).cloned();
        let style = state
            .styles
            .get(&(self.index, row, column))
            .cloned()
            .unwrap_or_else(default_style);
        Ok(match value {
            Some(CellValue::Text(value)) => Cell {
                value,
                number: None,
                boolean: None,
                date: None,
                datetime: None,
                formula: None,
                link: None,
                error: None,
                style: style.clone(),
                position: (self.index, row, column),
                state: Rc::clone(&self.state),
                kind: "TEXT",
            },
            Some(CellValue::Number(number)) => Cell {
                value: number.to_string(),
                number: Some(number),
                boolean: None,
                date: None,
                datetime: None,
                formula: None,
                link: None,
                error: None,
                style: style.clone(),
                position: (self.index, row, column),
                state: Rc::clone(&self.state),
                kind: "NUMBER",
            },
            Some(CellValue::Boolean(boolean)) => Cell {
                value: boolean.to_string().to_uppercase(),
                number: None,
                boolean: Some(boolean),
                date: None,
                datetime: None,
                formula: None,
                link: None,
                error: None,
                style: style.clone(),
                position: (self.index, row, column),
                state: Rc::clone(&self.state),
                kind: "BOOLEAN",
            },
            Some(CellValue::Blank) => Cell {
                value: String::new(),
                number: None,
                boolean: None,
                date: None,
                datetime: None,
                formula: None,
                link: None,
                error: None,
                style: style.clone(),
                position: (self.index, row, column),
                state: Rc::clone(&self.state),
                kind: "EMPTY",
            },
            Some(CellValue::Date(date)) => Cell {
                value: format_date(&date),
                number: None,
                boolean: None,
                date: Some(date),
                datetime: None,
                formula: None,
                link: None,
                error: None,
                style: style.clone(),
                position: (self.index, row, column),
                state: Rc::clone(&self.state),
                kind: "DATE",
            },
            Some(CellValue::DateTime(datetime)) => Cell {
                value: format_datetime(&datetime),
                number: None,
                boolean: None,
                date: None,
                datetime: Some(datetime),
                formula: None,
                link: None,
                error: None,
                style: style.clone(),
                position: (self.index, row, column),
                state: Rc::clone(&self.state),
                kind: "DATETIME",
            },
            Some(CellValue::Formula(formula)) => Cell {
                value: formula.clone(),
                number: None,
                boolean: None,
                date: None,
                datetime: None,
                formula: Some(formula),
                link: None,
                error: None,
                style: style.clone(),
                position: (self.index, row, column),
                state: Rc::clone(&self.state),
                kind: "FORMULA",
            },
            Some(CellValue::Link(link)) => Cell {
                value: link.clone(),
                number: None,
                boolean: None,
                date: None,
                datetime: None,
                formula: None,
                link: Some(link),
                error: None,
                style: style.clone(),
                position: (self.index, row, column),
                state: Rc::clone(&self.state),
                kind: "LINK",
            },
            Some(CellValue::Error(error)) => Cell {
                value: error.to_owned(),
                number: None,
                boolean: None,
                date: None,
                datetime: None,
                formula: None,
                link: None,
                error: Some(error),
                style: style.clone(),
                position: (self.index, row, column),
                state: Rc::clone(&self.state),
                kind: "ERROR",
            },
            None => Cell {
                value: String::new(),
                number: None,
                boolean: None,
                date: None,
                datetime: None,
                formula: None,
                link: None,
                error: None,
                style,
                position: (self.index, row, column),
                state: Rc::clone(&self.state),
                kind: "EMPTY",
            },
        })
    }

    #[pyo3(signature = (address, **aliases))]
    fn write(&self, address: String, aliases: Option<&Bound<'_, PyDict>>) -> PyResult<()> {
        let (row, column) = cell_position(&address)?;
        let Some(aliases) = aliases else {
            return Err(PyTypeError::new_err(
                "write: exactly one semantic alias is required",
            ));
        };
        let mut semantic = None;
        let mut style = None;
        for (alias, value) in aliases.iter() {
            let alias = alias.extract::<String>()?;
            if alias == "style" {
                style = Some(value.extract::<PyRef<'_, Style>>()?.resolve_full());
            } else if semantic.replace((alias, value)).is_some() {
                return Err(PyTypeError::new_err(
                    "write: exactly one semantic alias is required",
                ));
            }
        }
        let Some((alias, value)) = semantic else {
            return Err(PyTypeError::new_err(
                "write: exactly one semantic alias is required",
            ));
        };
        let value = match alias.as_str() {
            "text" if value.is_none() => CellValue::Blank,
            "text" => CellValue::Text(value.extract::<String>()?),
            "number" if value.is_none() => CellValue::Blank,
            "number" => CellValue::Number(number_from_python(&value)?),
            "money" => CellValue::Number(number_from_python(&value)?),
            "percent" => CellValue::Number(number_from_python(&value)?),
            "boolean" if value.is_none() => CellValue::Blank,
            "boolean" => CellValue::Boolean(value.extract::<bool>()?),
            "blank" if value.extract::<bool>()? => CellValue::Blank,
            "blank" => return Err(PyTypeError::new_err("write: blank must be True")),
            "date" if value.is_none() => CellValue::Blank,
            "date" => CellValue::Date(date_from_python(&value)?),
            "datetime" if value.is_none() => CellValue::Blank,
            "datetime" => CellValue::DateTime(datetime_from_python(&value)?),
            "formula" if value.is_none() => CellValue::Blank,
            "formula" => CellValue::Formula(value.extract::<String>()?),
            "link" if value.is_none() => CellValue::Blank,
            "link" => CellValue::Link(value.extract::<String>()?),
            "error" if value.is_none() => CellValue::Blank,
            "error" => CellValue::Error(error_from_python(&value)?),
            _ => return Err(PyTypeError::new_err("write: unknown semantic alias")),
        };
        let mut state = self.state.borrow_mut();
        let position = (self.index, row, column);
        if state.merges.iter().any(|merge| {
            merge.sheet == self.index
                && row >= merge.first_row
                && row <= merge.last_row
                && column >= merge.first_column
                && column <= merge.last_column
                && (row != merge.first_row || column != merge.first_column)
        }) {
            return Err(PyValueError::new_err(
                "write: cannot write to a non-anchor merged cell",
            ));
        }
        let format = style.or_else(|| match alias.as_str() {
            "money" => Some(StyleData {
                number_format: "#,##0.00".to_owned(),
                font: default_font(),
            }),
            "percent" => Some(StyleData {
                number_format: "0.00%".to_owned(),
                font: default_font(),
            }),
            "date" => Some(StyleData {
                number_format: "yyyy-mm-dd".to_owned(),
                font: default_font(),
            }),
            "datetime" => Some(StyleData {
                number_format: "yyyy-mm-dd hh:mm:ss".to_owned(),
                font: default_font(),
            }),
            _ => None,
        });
        if let Some(style) = format {
            state.styles.insert(position, style);
        }
        state.values.insert(position, value.clone());
        state.patches.insert(position, value);
        state.clears.remove(&position);
        Ok(())
    }

    fn write_row(&self, address: String, values: &Bound<'_, PyAny>) -> PyResult<()> {
        let (row, column) = cell_position(&address)?;
        write_batch(
            self.index,
            &self.state,
            row,
            column,
            vec![cell_values(values)?],
        )
    }

    fn write_column(&self, address: String, values: &Bound<'_, PyAny>) -> PyResult<()> {
        let (row, column) = cell_position(&address)?;
        write_batch(
            self.index,
            &self.state,
            row,
            column,
            cell_values(values)?
                .into_iter()
                .map(|value| vec![value])
                .collect(),
        )
    }

    fn write_matrix(&self, address: String, values: &Bound<'_, PyAny>) -> PyResult<()> {
        let (row, column) = cell_position(&address)?;
        if let Some(rows) = buffer_matrix(values)? {
            return write_batch(self.index, &self.state, row, column, rows);
        }
        let rows = values
            .try_iter()?
            .map(|value| cell_values(&value?))
            .collect::<PyResult<Vec<_>>>()?;
        if rows.windows(2).any(|pair| pair[0].len() != pair[1].len()) {
            return Err(PyValueError::new_err(
                "write_matrix: matrix must be rectangular",
            ));
        }
        write_batch(self.index, &self.state, row, column, rows)
    }

    fn write_dataframe(&self, address: String, values: &Bound<'_, PyAny>) -> PyResult<()> {
        let (row, column) = cell_position(&address)?;
        let module = values
            .get_type()
            .getattr("__module__")?
            .extract::<String>()?;
        let extra = if module == "pandas" || module.starts_with("pandas.") {
            "pandas"
        } else if module.starts_with("polars.") {
            "polars"
        } else {
            "arrow"
        };
        let pyarrow = PyModule::import(values.py(), "pyarrow").map_err(|_| {
            PyImportError::new_err(format!("write_dataframe: install ruxcel[{extra}]"))
        })?;
        let table_type = pyarrow.getattr("Table")?;
        let record_batch_type = pyarrow.getattr("RecordBatch")?;
        let table = if module == "pandas" || module.starts_with("pandas.") {
            let pandas = PyModule::import(values.py(), "pandas")?;
            if values
                .getattr("index")?
                .is_instance(&pandas.getattr("MultiIndex")?)?
            {
                return Err(PyValueError::new_err(
                    "write_dataframe: pandas MultiIndex is not supported",
                ));
            }
            let kwargs = PyDict::new(values.py());
            kwargs.set_item("preserve_index", false)?;
            table_type.call_method("from_pandas", (values,), Some(&kwargs))?
        } else if module.starts_with("polars.") {
            values.call_method0("to_arrow")?
        } else if values.is_instance(&record_batch_type)? {
            table_type.call_method1("from_batches", (vec![values],))?
        } else if values.is_instance(&table_type)? {
            values.clone()
        } else {
            return Err(PyTypeError::new_err(
                "write_dataframe: expected pyarrow.Table or RecordBatch, pandas.DataFrame, or polars.DataFrame",
            ));
        };
        let table = table.extract::<PyTable>()?;
        write_batch(
            self.index,
            &self.state,
            row,
            column,
            arrow_table_values(table)?,
        )
    }
}

fn arrow_table_values(table: PyTable) -> PyResult<Vec<Vec<CellValue>>> {
    let (batches, schema) = table.into_inner();
    if schema.fields().is_empty() {
        return Err(PyValueError::new_err(
            "write_dataframe: dataframe must have at least one column",
        ));
    }
    let mut rows = vec![schema
        .fields()
        .iter()
        .map(|field| CellValue::Text(field.name().to_owned()))
        .collect()];
    for batch in batches {
        for row in 0..batch.num_rows() {
            rows.push(
                batch
                    .columns()
                    .iter()
                    .zip(schema.fields())
                    .map(|(array, field)| arrow_cell_value(array, field.data_type(), row))
                    .collect::<PyResult<Vec<_>>>()?,
            );
        }
    }
    Ok(rows)
}

fn arrow_cell_value(array: &ArrayRef, data_type: &DataType, row: usize) -> PyResult<CellValue> {
    if array.is_null(row) {
        return Ok(CellValue::Blank);
    }
    match data_type {
        DataType::Null => Ok(CellValue::Blank),
        DataType::Boolean => Ok(CellValue::Boolean(
            arrow_array::<BooleanArray>(array)?.value(row),
        )),
        DataType::Int8 => arrow_number(arrow_array::<Int8Array>(array)?.value(row)),
        DataType::Int16 => arrow_number(arrow_array::<Int16Array>(array)?.value(row)),
        DataType::Int32 => arrow_number(arrow_array::<Int32Array>(array)?.value(row)),
        DataType::Int64 => arrow_number(arrow_array::<Int64Array>(array)?.value(row)),
        DataType::UInt8 => arrow_number(arrow_array::<UInt8Array>(array)?.value(row)),
        DataType::UInt16 => arrow_number(arrow_array::<UInt16Array>(array)?.value(row)),
        DataType::UInt32 => arrow_number(arrow_array::<UInt32Array>(array)?.value(row)),
        DataType::UInt64 => arrow_number(arrow_array::<UInt64Array>(array)?.value(row)),
        DataType::Float32 => arrow_number(arrow_array::<Float32Array>(array)?.value(row)),
        DataType::Float64 => arrow_number(arrow_array::<Float64Array>(array)?.value(row)),
        DataType::Utf8 => Ok(CellValue::Text(
            arrow_array::<StringArray>(array)?.value(row).to_owned(),
        )),
        DataType::LargeUtf8 => Ok(CellValue::Text(
            arrow_array::<LargeStringArray>(array)?
                .value(row)
                .to_owned(),
        )),
        DataType::Date32 => {
            date_from_arrow_days(i64::from(arrow_array::<Date32Array>(array)?.value(row)))
        }
        DataType::Date64 => date_from_arrow_days(
            arrow_array::<Date64Array>(array)?
                .value(row)
                .div_euclid(86_400_000),
        ),
        DataType::Timestamp(unit, _) => datetime_from_arrow_timestamp(array, *unit, row),
        DataType::Decimal128(_, scale) => arrow_decimal(
            &arrow_array::<Decimal128Array>(array)?
                .value(row)
                .to_string(),
            *scale,
        ),
        DataType::Decimal256(_, scale) => arrow_decimal(
            &arrow_array::<Decimal256Array>(array)?
                .value(row)
                .to_string(),
            *scale,
        ),
        DataType::Dictionary(_, value_type) => {
            let flattened = cast(array, value_type.as_ref())
                .map_err(|error| PyValueError::new_err(error.to_string()))?;
            arrow_cell_value(&flattened, value_type, row)
        }
        _ => Err(PyValueError::new_err(format!(
            "write_dataframe: unsupported Arrow type: {data_type}"
        ))),
    }
}

fn arrow_number(value: impl ToString) -> PyResult<CellValue> {
    Ok(CellValue::Number(number_from_text(
        &value.to_string(),
        "write_dataframe",
    )?))
}

fn arrow_decimal(unscaled: &str, scale: i8) -> PyResult<CellValue> {
    let negative = unscaled.starts_with('-');
    let digits = unscaled.trim_start_matches('-');
    let value = if scale <= 0 {
        format!("{unscaled}{}", "0".repeat(scale.unsigned_abs() as usize))
    } else if digits.len() > scale as usize {
        let split = digits.len() - scale as usize;
        format!(
            "{}{}.{}",
            if negative { "-" } else { "" },
            &digits[..split],
            &digits[split..]
        )
    } else {
        format!(
            "{}0.{}{}",
            if negative { "-" } else { "" },
            "0".repeat(scale as usize - digits.len()),
            digits
        )
    };
    Ok(CellValue::Number(number_from_text(
        &value,
        "write_dataframe",
    )?))
}

fn arrow_array<T: Array + 'static>(array: &ArrayRef) -> PyResult<&T> {
    array.as_any().downcast_ref::<T>().ok_or_else(|| {
        PyValueError::new_err("write_dataframe: Arrow array does not match its schema")
    })
}

fn date_from_arrow_days(days: i64) -> PyResult<CellValue> {
    let (year, month, day) = civil_from_days(days_from_civil(1970, 1, 1) + days);
    Ok(CellValue::Date(DateValue { year, month, day }))
}

fn datetime_from_arrow_timestamp(
    array: &ArrayRef,
    unit: TimeUnit,
    row: usize,
) -> PyResult<CellValue> {
    let micros = match unit {
        TimeUnit::Second => arrow_array::<TimestampSecondArray>(array)?
            .value(row)
            .checked_mul(1_000_000),
        TimeUnit::Millisecond => arrow_array::<TimestampMillisecondArray>(array)?
            .value(row)
            .checked_mul(1_000),
        TimeUnit::Microsecond => Some(arrow_array::<TimestampMicrosecondArray>(array)?.value(row)),
        TimeUnit::Nanosecond => Some(
            arrow_array::<TimestampNanosecondArray>(array)?
                .value(row)
                .div_euclid(1_000),
        ),
    }
    .ok_or_else(|| PyValueError::new_err("write_dataframe: timestamp is out of range"))?;
    let days = micros.div_euclid(86_400_000_000);
    let time = micros.rem_euclid(86_400_000_000);
    let (year, month, day) = civil_from_days(days_from_civil(1970, 1, 1) + days);
    Ok(CellValue::DateTime(DateTimeValue {
        date: DateValue { year, month, day },
        hour: (time / 3_600_000_000) as u8,
        minute: ((time / 60_000_000) % 60) as u8,
        second: ((time / 1_000_000) % 60) as u8,
        microsecond: (time % 1_000_000) as u32,
    }))
}

fn buffer_matrix(values: &Bound<'_, PyAny>) -> PyResult<Option<Vec<Vec<CellValue>>>> {
    let memoryview = PyModule::import(values.py(), "builtins")?.getattr("memoryview")?;
    let view = match memoryview.call1((values,)) {
        Ok(view) => view,
        Err(error) if error.is_instance_of::<PyTypeError>(values.py()) => return Ok(None),
        Err(error) => return Err(error),
    };
    if has_temporal_dtype(&view.getattr("obj")?)? {
        return Err(PyValueError::new_err(
            "write_matrix: datetime64 and timedelta64 buffers are not supported",
        ));
    }
    let format = view.getattr("format")?.extract::<String>()?;
    if view.getattr("ndim")?.extract::<usize>()? != 2
        || !view.getattr("c_contiguous")?.extract::<bool>()?
        || !supported_buffer_format(&format)
    {
        return Err(PyValueError::new_err(
            "write_matrix: buffer must be two-dimensional C-contiguous native-endian bool, integer, float32, or float64",
        ));
    }
    view.call_method0("tolist")
        .and_then(|rows| rows.try_iter()?.map(|row| cell_values(&row?)).collect())
        .map(Some)
}

fn has_temporal_dtype(value: &Bound<'_, PyAny>) -> PyResult<bool> {
    let dtype = match value.getattr("dtype") {
        Ok(dtype) => dtype,
        Err(error) if error.is_instance_of::<PyAttributeError>(value.py()) => return Ok(false),
        Err(error) => return Err(error),
    };
    let kind = match dtype.getattr("kind") {
        Ok(kind) => kind,
        Err(error) if error.is_instance_of::<PyAttributeError>(value.py()) => return Ok(false),
        Err(error) => return Err(error),
    };
    Ok(kind
        .extract::<String>()
        .is_ok_and(|kind| kind == "M" || kind == "m"))
}

fn supported_buffer_format(format: &str) -> bool {
    let (byte_order, code) = match format.as_bytes().first() {
        Some(b'@' | b'=' | b'<' | b'>' | b'!') => (&format[..1], &format[1..]),
        _ => ("", format),
    };
    if (byte_order == "<" && cfg!(target_endian = "big"))
        || ((byte_order == ">" || byte_order == "!") && cfg!(target_endian = "little"))
    {
        return false;
    }
    matches!(
        code,
        "?" | "b" | "B" | "h" | "H" | "i" | "I" | "l" | "L" | "q" | "Q" | "f" | "d"
    )
}

fn cell_values(values: &Bound<'_, PyAny>) -> PyResult<Vec<CellValue>> {
    values
        .try_iter()?
        .map(|value| cell_value_from_python(&value?))
        .collect()
}

fn cell_value_from_python(value: &Bound<'_, PyAny>) -> PyResult<CellValue> {
    if value.is_none() {
        return Ok(CellValue::Blank);
    }
    if value.is_instance_of::<PyBool>() {
        return Ok(CellValue::Boolean(value.extract()?));
    }
    if let Ok(value) = value.extract::<String>() {
        return Ok(CellValue::Text(value));
    }
    if let Ok(value) = number_from_python(value) {
        return Ok(CellValue::Number(value));
    }
    Err(PyTypeError::new_err("write: unsupported batch value"))
}

fn write_batch(
    sheet: usize,
    state: &Rc<RefCell<WorkbookState>>,
    first_row: usize,
    first_column: usize,
    rows: Vec<Vec<CellValue>>,
) -> PyResult<()> {
    let last_row = first_row + rows.len().saturating_sub(1);
    let width = rows.first().map_or(0, Vec::len);
    let last_column = first_column + width.saturating_sub(1);
    if last_row >= 1_048_576 || last_column >= 16_384 {
        return Err(PyValueError::new_err(
            "write: range exceeds worksheet bounds",
        ));
    }
    let mut state = state.borrow_mut();
    for (row_offset, values) in rows.iter().enumerate() {
        for column_offset in 0..values.len() {
            let row = first_row + row_offset;
            let column = first_column + column_offset;
            if state.merges.iter().any(|merge| {
                merge.sheet == sheet
                    && row >= merge.first_row
                    && row <= merge.last_row
                    && column >= merge.first_column
                    && column <= merge.last_column
                    && (row != merge.first_row || column != merge.first_column)
            }) {
                return Err(PyValueError::new_err(
                    "write: cannot write to a non-anchor merged cell",
                ));
            }
        }
    }
    for (row_offset, values) in rows.into_iter().enumerate() {
        for (column_offset, value) in values.into_iter().enumerate() {
            let position = (sheet, first_row + row_offset, first_column + column_offset);
            state.values.insert(position, value.clone());
            state.patches.insert(position, value);
            state.clears.remove(&position);
        }
    }
    Ok(())
}

#[pymethods]
impl Range {
    fn fill(&self, value: &Bound<'_, PyAny>) -> PyResult<()> {
        let value = cell_value_from_python(value)?;
        let width = self.last_column - self.first_column + 1;
        let rows = (self.first_row..=self.last_row)
            .map(|_| vec![value.clone(); width])
            .collect();
        write_batch(
            self.sheet,
            &self.state,
            self.first_row,
            self.first_column,
            rows,
        )
    }

    fn set_style(&self, style: &Style) {
        let style = style.resolve_full();
        let mut state = self.state.borrow_mut();
        for row in self.first_row..=self.last_row {
            for column in self.first_column..=self.last_column {
                state
                    .styles
                    .insert((self.sheet, row, column), style.clone());
            }
        }
    }

    fn patch_style(&self, style: &Style) {
        let mut state = self.state.borrow_mut();
        for row in self.first_row..=self.last_row {
            for column in self.first_column..=self.last_column {
                let position = (self.sheet, row, column);
                let current = state
                    .styles
                    .get(&position)
                    .cloned()
                    .unwrap_or_else(default_style);
                state.styles.insert(position, style.apply_to(current));
            }
        }
    }
}

fn number_from_python(value: &Bound<'_, PyAny>) -> PyResult<f64> {
    if value.is_instance_of::<PyBool>() {
        return Err(PyTypeError::new_err("write: number must not be bool"));
    }
    number_from_text(value.str()?.to_str()?, "write")
}

fn number_from_text(value: &str, operation: &str) -> PyResult<f64> {
    let number = value
        .parse::<f64>()
        .map_err(|_| PyTypeError::new_err(format!("{operation}: number is invalid")))?;
    let digits = value
        .split(['e', 'E'])
        .next()
        .unwrap()
        .chars()
        .filter(char::is_ascii_digit)
        .collect::<String>();
    let significant_digits = digits.trim_start_matches('0').trim_end_matches('0').len();

    if !number.is_finite() || significant_digits > 15 {
        return Err(PyValueError::new_err(format!(
            "{operation}: number must be finite with at most 15 significant digits"
        )));
    }
    Ok(number)
}

fn error_from_python(value: &Bound<'_, PyAny>) -> PyResult<&'static str> {
    let errors = PyModule::import(value.py(), "ruxcel")?.getattr("ExcelError")?;
    if !value.is_instance(&errors)? {
        return Err(PyTypeError::new_err("write: error must be ExcelError"));
    }
    excel_error_from_code(&value.getattr("value")?.extract::<String>()?)
        .ok_or_else(|| PyValueError::new_err("write: unsupported ExcelError"))
}

fn excel_error_from_code(code: &str) -> Option<&'static str> {
    match code {
        "#NULL!" => Some("#NULL!"),
        "#DIV/0!" => Some("#DIV/0!"),
        "#VALUE!" => Some("#VALUE!"),
        "#REF!" => Some("#REF!"),
        "#NAME?" => Some("#NAME?"),
        "#NUM!" => Some("#NUM!"),
        "#N/A" => Some("#N/A"),
        _ => None,
    }
}

fn excel_error_name(error: &str) -> &'static str {
    match error {
        "#NULL!" => "NULL",
        "#DIV/0!" => "DIV0",
        "#VALUE!" => "VALUE",
        "#REF!" => "REF",
        "#NAME?" => "NAME",
        "#NUM!" => "NUM",
        "#N/A" => "NA",
        _ => unreachable!(),
    }
}

fn date_from_python(value: &Bound<'_, PyAny>) -> PyResult<DateValue> {
    let datetime = PyModule::import(value.py(), "datetime")?;
    if !value.is_instance(&datetime.getattr("date")?)?
        || value.is_instance(&datetime.getattr("datetime")?)?
    {
        return Err(PyTypeError::new_err("write: date must be datetime.date"));
    }
    Ok(DateValue {
        year: value.getattr("year")?.extract()?,
        month: value.getattr("month")?.extract()?,
        day: value.getattr("day")?.extract()?,
    })
}

fn datetime_from_python(value: &Bound<'_, PyAny>) -> PyResult<DateTimeValue> {
    let datetime = PyModule::import(value.py(), "datetime")?;
    if !value.is_instance(&datetime.getattr("datetime")?)? {
        return Err(PyTypeError::new_err(
            "write: datetime must be datetime.datetime",
        ));
    }
    let value = if value.getattr("tzinfo")?.is_none() {
        value.clone()
    } else {
        value.call_method1(
            "astimezone",
            (datetime.getattr("timezone")?.getattr("utc")?,),
        )?
    };
    Ok(DateTimeValue {
        date: DateValue {
            year: value.getattr("year")?.extract()?,
            month: value.getattr("month")?.extract()?,
            day: value.getattr("day")?.extract()?,
        },
        hour: value.getattr("hour")?.extract()?,
        minute: value.getattr("minute")?.extract()?,
        second: value.getattr("second")?.extract()?,
        microsecond: value.getattr("microsecond")?.extract()?,
    })
}

fn date_to_serial(date: &DateValue) -> f64 {
    let mut serial =
        days_from_civil(date.year, date.month, date.day) - days_from_civil(1899, 12, 31);
    if (date.year, date.month, date.day) >= (1900, 3, 1) {
        serial += 1;
    }
    serial as f64
}

fn datetime_to_serial(datetime: &DateTimeValue) -> f64 {
    date_to_serial(&datetime.date)
        + (f64::from(datetime.hour) * 3_600.0
            + f64::from(datetime.minute) * 60.0
            + f64::from(datetime.second)
            + f64::from(datetime.microsecond) / 1_000_000.0)
            / 86_400.0
}

fn serial_to_datetime(serial: f64) -> Option<DateTimeValue> {
    let whole_days = serial.floor() as i64;
    if !serial.is_finite() || whole_days == 60 || whole_days < 1 {
        return None;
    }
    let days = days_from_civil(1899, 12, 31) + whole_days - i64::from(whole_days > 60);
    let (year, month, day) = civil_from_days(days);
    let seconds = ((serial - whole_days as f64) * 86_400.0).round() as u32;
    Some(DateTimeValue {
        date: DateValue { year, month, day },
        hour: (seconds / 3_600) as u8,
        minute: ((seconds % 3_600) / 60) as u8,
        second: (seconds % 60) as u8,
        microsecond: 0,
    })
}

fn days_from_civil(year: i32, month: u8, day: u8) -> i64 {
    let year = i64::from(year) - i64::from(month <= 2);
    let era = if year >= 0 { year } else { year - 399 } / 400;
    let yoe = year - era * 400;
    let month = i64::from(month);
    let day = i64::from(day);
    let doy = (153 * (month + if month > 2 { -3 } else { 9 }) + 2) / 5 + day - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    era * 146_097 + doe - 719_468
}

fn civil_from_days(days: i64) -> (i32, u8, u8) {
    let days = days + 719_468;
    let era = if days >= 0 { days } else { days - 146_096 } / 146_097;
    let doe = days - era * 146_097;
    let yoe = (doe - doe / 1_460 + doe / 36_524 - doe / 146_096) / 365;
    let year = yoe + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let month_index = (5 * doy + 2) / 153;
    let day = doy - (153 * month_index + 2) / 5 + 1;
    let month = month_index + if month_index < 10 { 3 } else { -9 };
    (
        (year + i64::from(month <= 2)) as i32,
        month as u8,
        day as u8,
    )
}

fn format_date(date: &DateValue) -> String {
    format!("{:04}-{:02}-{:02}", date.year, date.month, date.day)
}

fn format_datetime(datetime: &DateTimeValue) -> String {
    format!(
        "{}T{:02}:{:02}:{:02}",
        format_date(&datetime.date),
        datetime.hour,
        datetime.minute,
        datetime.second
    )
}

#[pymethods]
impl Cell {
    #[getter]
    fn value(&self) -> String {
        self.value.clone()
    }

    #[getter]
    fn style(&self) -> Style {
        Style {
            patch: NumberFormatPatch::Set(self.style.number_format.clone()),
            font: FontStylePatch::Set(full_font_patch(&self.style.font)),
        }
    }

    fn set_style(&self, style: &Style) {
        self.state
            .borrow_mut()
            .styles
            .insert(self.position, style.resolve_full());
    }

    fn patch_style(&self, style: &Style) {
        let current = self
            .state
            .borrow()
            .styles
            .get(&self.position)
            .cloned()
            .unwrap_or_else(default_style);
        self.state
            .borrow_mut()
            .styles
            .insert(self.position, style.apply_to(current));
    }

    fn set_named_style(&self, name: String) -> PyResult<()> {
        let style = self
            .state
            .borrow()
            .named_styles
            .get(&name)
            .cloned()
            .ok_or_else(|| PyErr::new::<pyo3::exceptions::PyKeyError, _>(name))?;
        self.state.borrow_mut().styles.insert(self.position, style);
        Ok(())
    }

    fn clear(&self) {
        let mut state = self.state.borrow_mut();
        state.values.remove(&self.position);
        state.patches.remove(&self.position);
        state.styles.remove(&self.position);
        state.clears.insert(self.position);
        let (sheet, row, column) = self.position;
        state.merges.retain(|merge| {
            merge.sheet != sheet
                || row < merge.first_row
                || row > merge.last_row
                || column < merge.first_column
                || column > merge.last_column
        });
    }

    #[getter]
    fn get_type(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        Ok(PyModule::import(py, "ruxcel")?
            .getattr("CellType")?
            .getattr(self.kind)?
            .unbind())
    }

    #[getter]
    fn number(&self) -> PyResult<f64> {
        self.number
            .ok_or_else(|| PyTypeError::new_err("cell.number: cell is not NUMBER"))
    }

    #[getter]
    fn boolean(&self) -> PyResult<bool> {
        self.boolean
            .ok_or_else(|| PyTypeError::new_err("cell.boolean: cell is not BOOLEAN"))
    }

    #[getter]
    fn date(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        let date = self
            .date
            .as_ref()
            .ok_or_else(|| PyTypeError::new_err("cell.date: cell is not DATE"))?;
        Ok(PyModule::import(py, "datetime")?
            .getattr("date")?
            .call1((date.year, date.month, date.day))?
            .unbind())
    }

    #[getter]
    fn datetime(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        let datetime = self
            .datetime
            .as_ref()
            .ok_or_else(|| PyTypeError::new_err("cell.datetime: cell is not DATETIME"))?;
        Ok(PyModule::import(py, "datetime")?
            .getattr("datetime")?
            .call1((
                datetime.date.year,
                datetime.date.month,
                datetime.date.day,
                datetime.hour,
                datetime.minute,
                datetime.second,
                datetime.microsecond,
            ))?
            .unbind())
    }

    #[getter]
    fn formula(&self) -> PyResult<String> {
        self.formula
            .clone()
            .ok_or_else(|| PyTypeError::new_err("cell.formula: cell is not FORMULA"))
    }

    #[getter]
    fn link(&self) -> PyResult<String> {
        self.link
            .clone()
            .ok_or_else(|| PyTypeError::new_err("cell.link: cell is not LINK"))
    }

    #[getter]
    fn error(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        let error = self
            .error
            .ok_or_else(|| PyTypeError::new_err("cell.error: cell is not ERROR"))?;
        Ok(PyModule::import(py, "ruxcel")?
            .getattr("ExcelError")?
            .getattr(excel_error_name(error))?
            .unbind())
    }
}

fn validate_worksheet_name(name: &str, worksheets: &[String]) -> PyResult<()> {
    if name.is_empty()
        || name.chars().count() > 31
        || name.contains([':', '\\', '/', '?', '*', '[', ']'])
        || worksheets
            .iter()
            .any(|worksheet| worksheet.eq_ignore_ascii_case(name))
    {
        return Err(PyValueError::new_err(
            "add_worksheet: invalid worksheet name",
        ));
    }

    Ok(())
}

fn cell_position(address: &str) -> PyResult<(usize, usize)> {
    let split = address
        .find(|character: char| character.is_ascii_digit())
        .unwrap_or(0);
    let (column, row) = address.split_at(split);
    let valid_column = !column.is_empty()
        && column.len() <= 3
        && column
            .bytes()
            .all(|character| character.is_ascii_uppercase());
    let column_number = valid_column.then(|| {
        column.bytes().fold(0_usize, |number, character| {
            number * 26 + usize::from(character - b'A' + 1)
        })
    });
    let valid = valid_column
        && !row.is_empty()
        && row.bytes().all(|character| character.is_ascii_digit())
        && row
            .parse::<u32>()
            .is_ok_and(|number| (1..=1_048_576).contains(&number))
        && column_number.is_some_and(|number| number <= 16_384);

    if valid {
        Ok((
            row.parse::<usize>().unwrap() - 1,
            column_number.unwrap() - 1,
        ))
    } else {
        Err(PyValueError::new_err(format!(
            "cell: invalid address: {address}"
        )))
    }
}

fn cell_range(range: &str) -> PyResult<(usize, usize, usize, usize)> {
    let (first, last) = range
        .split_once(':')
        .ok_or_else(|| PyValueError::new_err(format!("merge: invalid range: {range}")))?;
    let (first_row, first_column) = cell_position(first)?;
    let (last_row, last_column) = cell_position(last)?;
    if first_row > last_row || first_column > last_column {
        return Err(PyValueError::new_err(format!(
            "merge: invalid range: {range}"
        )));
    }
    Ok((first_row, first_column, last_row, last_column))
}

fn merges_intersect(first: &Merge, second: &Merge) -> bool {
    first.sheet == second.sheet
        && first.first_row <= second.last_row
        && second.first_row <= first.last_row
        && first.first_column <= second.last_column
        && second.first_column <= first.last_column
}

fn cell_reference(row: usize, column: usize) -> String {
    let mut column = column + 1;
    let mut letters = String::new();
    while column > 0 {
        column -= 1;
        letters.insert(0, char::from(b'A' + (column % 26) as u8));
        column /= 26;
    }
    format!("{letters}{}", row + 1)
}

#[cfg(test)]
mod tests {
    use std::cell::RefCell;
    use std::collections::{HashMap, HashSet};
    use std::io::Cursor;
    use std::rc::Rc;

    use calamine::{Reader, Xlsx};
    use rust_xlsxwriter::Workbook as XlsxWorkbook;

    use super::{CellValue, Workbook, WorkbookState};

    #[test]
    fn serializes_named_worksheet() {
        let workbook = Workbook {
            state: Rc::new(RefCell::new(WorkbookState {
                worksheets: vec!["Report".to_owned()],
                values: HashMap::new(),
                patches: HashMap::new(),
                styles: HashMap::new(),
                named_styles: HashMap::new(),
                column_widths: HashMap::new(),
                row_heights: HashMap::new(),
                freeze_panes: HashMap::new(),
                merges: Vec::new(),
                clears: HashSet::new(),
                clear_sheets: HashSet::new(),
            })),
            origin: None,
        };

        let bytes = workbook.build_xlsx().unwrap().save_to_buffer().unwrap();
        let reader = Xlsx::new(Cursor::new(bytes)).unwrap();

        assert_eq!(reader.sheet_names(), ["Report"]);
    }

    #[test]
    fn saves_named_worksheet() {
        let workbook = Workbook {
            state: Rc::new(RefCell::new(WorkbookState {
                worksheets: vec!["Report".to_owned()],
                values: HashMap::new(),
                patches: HashMap::new(),
                styles: HashMap::new(),
                named_styles: HashMap::new(),
                column_widths: HashMap::new(),
                row_heights: HashMap::new(),
                freeze_panes: HashMap::new(),
                merges: Vec::new(),
                clears: HashSet::new(),
                clear_sheets: HashSet::new(),
            })),
            origin: None,
        };
        let path = std::env::temp_dir().join(format!("ruxcel-save-{}.xlsx", std::process::id()));

        workbook.save_to_path(&path).unwrap();
        let reader = Xlsx::new(std::fs::File::open(&path).unwrap()).unwrap();

        assert_eq!(reader.sheet_names(), ["Report"]);
        std::fs::remove_file(path).unwrap();
    }

    #[test]
    fn preserves_target_when_serialization_fails() {
        let workbook = Workbook {
            state: Rc::new(RefCell::new(WorkbookState {
                worksheets: vec!["Report".to_owned(), "REPORT".to_owned()],
                values: HashMap::new(),
                patches: HashMap::new(),
                styles: HashMap::new(),
                named_styles: HashMap::new(),
                column_widths: HashMap::new(),
                row_heights: HashMap::new(),
                freeze_panes: HashMap::new(),
                merges: Vec::new(),
                clears: HashSet::new(),
                clear_sheets: HashSet::new(),
            })),
            origin: None,
        };
        let path =
            std::env::temp_dir().join(format!("ruxcel-save-error-{}.xlsx", std::process::id()));
        std::fs::write(&path, b"existing workbook").unwrap();

        assert!(workbook.save_to_path(&path).is_err());
        assert_eq!(std::fs::read(&path).unwrap(), b"existing workbook");

        std::fs::remove_file(path).unwrap();
    }

    #[test]
    fn reads_text_cell() {
        let mut workbook = XlsxWorkbook::new();
        workbook
            .add_worksheet()
            .set_name("Report")
            .unwrap()
            .write_string(0, 0, "Hello")
            .unwrap();
        let bytes = workbook.save_to_buffer().unwrap();
        let mut reader = Xlsx::new(Cursor::new(&bytes)).unwrap();

        let state = WorkbookState::from_xlsx(&mut reader, &bytes).unwrap();

        assert!(matches!(
            state.values.get(&(0, 0, 0)),
            Some(CellValue::Text(value)) if value == "Hello"
        ));
    }
}

#[pymodule]
fn ruxcel(py: Python<'_>, module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add("__version__", env!("CARGO_PKG_VERSION"))?;
    module.add_class::<ReadWorkbook>()?;
    module.add_class::<Workbook>()?;
    module.add_class::<OpenOptions>()?;
    module.add_class::<Style>()?;
    module.add_class::<Font>()?;
    module.add_class::<Worksheet>()?;
    module.add_class::<Range>()?;
    module.add_class::<Cell>()?;
    module.add(
        "CellType",
        PyModule::import(py, "enum")?.getattr("Enum")?.call1((
            "CellType",
            "EMPTY TEXT NUMBER BOOLEAN DATE DATETIME FORMULA LINK ERROR",
        ))?,
    )?;
    let errors = PyDict::new(py);
    errors.set_item("NULL", "#NULL!")?;
    errors.set_item("DIV0", "#DIV/0!")?;
    errors.set_item("VALUE", "#VALUE!")?;
    errors.set_item("REF", "#REF!")?;
    errors.set_item("NAME", "#NAME?")?;
    errors.set_item("NUM", "#NUM!")?;
    errors.set_item("NA", "#N/A")?;
    module.add(
        "ExcelError",
        PyModule::import(py, "enum")?
            .getattr("Enum")?
            .call1(("ExcelError", errors))?,
    )
}
