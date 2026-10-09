use std::cell::RefCell;
use std::cmp::Ordering as CmpOrdering;
use std::collections::{HashMap, HashSet};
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
use domain::operations::WriteBlock;
use domain::styles::{AlignmentData, BorderData, BorderSideData, FillData, FontData, StyleData};
use domain::template::TemplateBlock;
use domain::values::{
    CachedValue, CellValue, DateTimeValue, DateValue, FormulaCache, FormulaCacheRows, LinkData,
};
use domain::workbook::{
    Merge, SortColumn, SortKeyData, TableData, WorkbookDefaults as WorkbookDefaultsData,
    WorkbookState,
};
use pyo3::exceptions::{
    PyAttributeError, PyImportError, PyOSError, PyRuntimeError, PyTypeError, PyUserWarning,
    PyValueError,
};
use pyo3::prelude::*;
use pyo3::types::{PyAny, PyBool, PyBytes, PyDict, PyType};
use pyo3::PyTypeInfo;
use pyo3_arrow::PyTable;
use ruxcel_adapters::filesystem::FileSystemStorage;
use ruxcel_adapters::ooxml::{self, DeletedTable, OoxmlBatchReader, OoxmlCodec, OoxmlMetadata};
use ruxcel_application::workbook_service::{
    BatchScan, BatchScanConfig, BatchScanSource, OpenedWorkbook, WorkbookLoadLimits,
    WorkbookService,
};
use ruxcel_domain as domain;

#[pyclass(unsendable)]
struct Workbook {
    state: Rc<RefCell<WorkbookSession>>,
}

#[pyclass(skip_from_py_object)]
struct OpenOptions {
    warn_on_unsupported_artifacts: bool,
    load_limits: LoadLimits,
}

#[pyclass(skip_from_py_object)]
#[derive(Clone)]
struct LoadLimits {
    max_compressed_bytes: u64,
    max_uncompressed_bytes: u64,
    max_compression_ratio: u64,
    max_xml_depth: usize,
}

#[derive(Clone)]
struct WorkbookSession {
    state: WorkbookState,
    ooxml: OoxmlMetadata,
    operation_log: OperationLog,
}

#[derive(Clone, Default)]
struct OperationLog {
    write_blocks: Vec<WriteBlock>,
    style_blocks: Vec<StyleBlock>,
}

fn table_key(table: &TableData) -> (usize, String) {
    (table.sheet, table.name.clone())
}

impl std::ops::Deref for WorkbookSession {
    type Target = WorkbookState;

    fn deref(&self) -> &Self::Target {
        &self.state
    }
}

impl std::ops::DerefMut for WorkbookSession {
    fn deref_mut(&mut self) -> &mut Self::Target {
        &mut self.state
    }
}

impl WorkbookSession {
    fn new(state: WorkbookState) -> Self {
        Self {
            state,
            ooxml: OoxmlMetadata::default(),
            operation_log: OperationLog::default(),
        }
    }
}

fn application_load_limits(limits: &LoadLimits) -> WorkbookLoadLimits {
    WorkbookLoadLimits {
        max_compressed_bytes: limits.max_compressed_bytes,
        max_uncompressed_bytes: limits.max_uncompressed_bytes,
        max_compression_ratio: limits.max_compression_ratio,
        max_xml_depth: limits.max_xml_depth,
    }
}

fn session_from_opened(opened: OpenedWorkbook<OoxmlMetadata>) -> WorkbookSession {
    WorkbookSession {
        state: opened.state,
        ooxml: opened.metadata,
        operation_log: OperationLog::default(),
    }
}

fn session_from_ooxml(
    bytes: &[u8],
    limits: &LoadLimits,
    operation: &str,
) -> Result<(WorkbookSession, bool), String> {
    let opened = WorkbookService::new(OoxmlCodec, FileSystemStorage)
        .open_checked_bytes(bytes, application_load_limits(limits), operation)
        .map_err(|error| error.to_string())?;
    Ok((
        session_from_opened(opened.workbook),
        opened.has_unsupported_artifacts,
    ))
}

fn session_from_ooxml_path(
    path: &Path,
    limits: &LoadLimits,
    operation: &str,
) -> Result<(WorkbookSession, bool), String> {
    let opened = WorkbookService::new(OoxmlCodec, FileSystemStorage)
        .open_checked_path(path, application_load_limits(limits), operation)
        .map_err(|error| error.to_string())?;
    Ok((
        session_from_opened(opened.workbook),
        opened.has_unsupported_artifacts,
    ))
}

#[derive(Clone)]
struct StyleBlock {
    sheet: usize,
    first_row: usize,
    first_column: usize,
    last_row: usize,
    last_column: usize,
    operation: StyleBlockOperation,
}

#[derive(Clone)]
enum StyleBlockOperation {
    Set(Box<StyleData>),
    Patch(Box<Style>),
}

#[pyclass(skip_from_py_object)]
#[derive(Clone, Default)]
struct WorkbookDefaults {
    data: WorkbookDefaultsData,
}

impl std::ops::Deref for WorkbookDefaults {
    type Target = WorkbookDefaultsData;
    fn deref(&self) -> &Self::Target {
        &self.data
    }
}

#[pyclass(skip_from_py_object)]
#[derive(Clone)]
struct TableSpec {
    headers: Option<Vec<String>>,
    header_first_row: bool,
    name: Option<String>,
    style: Option<String>,
    totals: Option<HashMap<String, String>>,
    range: Option<String>,
    column_formats: HashMap<String, String>,
    sort_by: Vec<SortKeyData>,
}

#[pyclass(skip_from_py_object)]
#[derive(Clone)]
struct SortKey {
    data: SortKeyData,
}

#[pyclass(unsendable)]
struct ExcelTable {
    index: usize,
    state: Rc<RefCell<WorkbookSession>>,
}

#[pyclass(unsendable)]
struct Template {
    state: WorkbookSession,
    origin: Option<Vec<u8>>,
    render_formulas: bool,
}

#[derive(Clone)]
enum NumberFormatPatch {
    Unset,
    Reset,
    Set(String),
}

#[derive(Clone)]
struct FontPatch {
    name: Option<Option<String>>,
    size: Option<Option<f64>>,
    bold: Option<Option<bool>>,
    italic: Option<Option<bool>>,
    underline: Option<Option<String>>,
    strike: Option<Option<bool>>,
    color: Option<Option<String>>,
}

#[derive(Clone)]
enum FontStylePatch {
    Unset,
    Reset,
    Set(FontPatch),
}

#[derive(Clone)]
struct FillPatch {
    pattern: Option<Option<String>>,
    color: Option<Option<String>>,
}

#[derive(Clone)]
enum FillStylePatch {
    Unset,
    Reset,
    Set(FillPatch),
}

#[derive(Clone)]
struct BorderSidePatch {
    style: Option<Option<String>>,
    color: Option<Option<String>>,
}

#[derive(Clone)]
enum BorderSideStylePatch {
    Unset,
    Reset,
    Set(BorderSidePatch),
}

#[derive(Clone)]
struct BorderPatch {
    left: BorderSideStylePatch,
    right: BorderSideStylePatch,
    top: BorderSideStylePatch,
    bottom: BorderSideStylePatch,
    diagonal: BorderSideStylePatch,
}

#[derive(Clone)]
enum BorderStylePatch {
    Unset,
    Reset,
    Set(Box<BorderPatch>),
}

#[derive(Clone)]
struct AlignmentPatch {
    horizontal: Option<Option<String>>,
    vertical: Option<Option<String>>,
    wrap: Option<Option<bool>>,
    shrink: Option<Option<bool>>,
    indent: Option<Option<u32>>,
    rotation: Option<Option<i16>>,
}

#[derive(Clone)]
enum AlignmentStylePatch {
    Unset,
    Reset,
    Set(AlignmentPatch),
}

#[pyclass(name = "Color", skip_from_py_object)]
#[derive(Clone)]
struct ColorValue {
    value: String,
}

#[pyclass(skip_from_py_object)]
#[derive(Clone)]
struct Font {
    patch: FontPatch,
}

#[pyclass(skip_from_py_object)]
#[derive(Clone)]
struct Fill {
    patch: FillPatch,
}

#[pyclass(skip_from_py_object)]
#[derive(Clone)]
struct BorderSide {
    patch: BorderSidePatch,
}

#[pyclass(skip_from_py_object)]
#[derive(Clone)]
struct Border {
    patch: BorderPatch,
}

#[pyclass(skip_from_py_object)]
#[derive(Clone)]
struct Alignment {
    patch: AlignmentPatch,
}

#[pyclass(skip_from_py_object)]
#[derive(Clone)]
struct Style {
    patch: NumberFormatPatch,
    font: FontStylePatch,
    fill: FillStylePatch,
    border: BorderStylePatch,
    alignment: AlignmentStylePatch,
}

#[pyclass(name = "_Unset", frozen)]
struct Unset;

#[derive(Clone)]
#[pyclass(name = "Formula", skip_from_py_object)]
struct FormulaValue {
    expression: String,
    cached_value: Option<CachedValue>,
}

#[pyclass(name = "Link", skip_from_py_object)]
#[derive(Clone)]
struct LinkValue {
    data: LinkData,
}

impl std::ops::Deref for LinkValue {
    type Target = LinkData;

    fn deref(&self) -> &Self::Target {
        &self.data
    }
}

#[pyclass(unsendable)]
struct ReadWorkbook {
    state: Rc<RefCell<WorkbookSession>>,
}

#[pyclass(unsendable)]
struct Worksheet {
    index: usize,
    state: Rc<RefCell<WorkbookSession>>,
}

#[pyclass(unsendable)]
struct Range {
    sheet: usize,
    first_row: usize,
    first_column: usize,
    last_row: usize,
    last_column: usize,
    state: Rc<RefCell<WorkbookSession>>,
}

#[pyclass(unsendable)]
struct Cell {
    value: String,
    number: Option<f64>,
    boolean: Option<bool>,
    date: Option<DateValue>,
    datetime: Option<DateTimeValue>,
    formula: Option<String>,
    link: Option<LinkValue>,
    error: Option<&'static str>,
    style: StyleData,
    position: (usize, usize, usize),
    state: Rc<RefCell<WorkbookSession>>,
    kind: &'static str,
}

#[pyclass(skip_from_py_object)]
struct BatchConfig {
    start_row: usize,
    start_column: usize,
    end_column: usize,
    batch_size: usize,
    metadata: bool,
}

#[pyclass(skip_from_py_object)]
#[derive(Clone)]
struct BatchCell {
    value: String,
    number: Option<f64>,
    boolean: Option<bool>,
    date: Option<DateValue>,
    datetime: Option<DateTimeValue>,
    formula: Option<String>,
    cached_value: Option<String>,
    link: Option<LinkValue>,
    error: Option<&'static str>,
    kind: &'static str,
}

struct BatchRows {
    start_row: usize,
    rows: Vec<Vec<BatchCell>>,
}

impl From<ooxml::BatchCellData> for BatchCell {
    fn from(cell: ooxml::BatchCellData) -> Self {
        Self {
            value: cell.value,
            number: cell.number,
            boolean: cell.boolean,
            date: cell.date,
            datetime: cell.datetime,
            formula: cell.formula,
            cached_value: cell.cached_value,
            link: cell.link.map(|data| LinkValue { data }),
            error: cell.error,
            kind: cell.kind,
        }
    }
}

impl From<ooxml::BatchRowsData> for BatchRows {
    fn from(batch: ooxml::BatchRowsData) -> Self {
        Self {
            start_row: batch.start_row,
            rows: batch
                .rows
                .into_iter()
                .map(|row| row.into_iter().map(BatchCell::from).collect())
                .collect(),
        }
    }
}

#[pyclass(skip_from_py_object)]
struct RowBatch {
    start_row: usize,
    rows: Vec<Vec<BatchCell>>,
}

#[pyclass(unsendable)]
struct BatchScanner {
    scan: BatchScan<ooxml::BatchRowsData>,
}

#[pymethods]
impl Workbook {
    #[classmethod]
    #[pyo3(signature = (named_styles=None, *, defaults=None))]
    fn new(
        _: &Bound<'_, PyType>,
        named_styles: Option<&Bound<'_, PyAny>>,
        defaults: Option<PyRef<'_, WorkbookDefaults>>,
    ) -> PyResult<Self> {
        let styles = named_styles_from_python(named_styles)?;
        Ok(Self {
            state: Rc::new(RefCell::new(WorkbookSession::new(
                WorkbookService::<(), ()>::create(
                    styles,
                    defaults.map_or_else(WorkbookDefaultsData::default, |defaults| {
                        defaults.data.clone()
                    }),
                ),
            ))),
        })
    }

    #[classmethod]
    #[pyo3(signature = (bytes, options=None))]
    fn open_read_bytes(
        _: &Bound<'_, PyType>,
        bytes: &[u8],
        options: Option<&OpenOptions>,
    ) -> PyResult<ReadWorkbook> {
        let default = LoadLimits::default();
        let limits = options.map_or(&default, |options| &options.load_limits);
        let (mut state, _) = session_from_ooxml(bytes, limits, "open_read")
            .map_err(|error| PyOSError::new_err(format!("open_read: {error}")))?;
        state.read_only = true;
        Ok(ReadWorkbook {
            state: Rc::new(RefCell::new(state)),
        })
    }

    #[classmethod]
    #[pyo3(signature = (path, options=None))]
    fn open_read(
        _: &Bound<'_, PyType>,
        path: PathBuf,
        options: Option<&OpenOptions>,
    ) -> PyResult<ReadWorkbook> {
        let default = LoadLimits::default();
        let limits = options.map_or(&default, |options| &options.load_limits);
        let (mut state, _) = session_from_ooxml_path(&path, limits, "open_read")
            .map_err(|error| PyOSError::new_err(format!("open_read: {error}")))?;
        state.read_only = true;
        Ok(ReadWorkbook {
            state: Rc::new(RefCell::new(state)),
        })
    }

    #[classmethod]
    #[pyo3(signature = (bytes, options=None, *, named_styles=None))]
    fn open_edit_bytes(
        _: &Bound<'_, PyType>,
        bytes: &[u8],
        options: Option<&OpenOptions>,
        named_styles: Option<&Bound<'_, PyAny>>,
        py: Python<'_>,
    ) -> PyResult<Self> {
        let default = LoadLimits::default();
        let limits = options.map_or(&default, |options| &options.load_limits);
        let (mut state, has_unsupported_artifacts) = session_from_ooxml(bytes, limits, "open_edit")
            .map_err(|error| PyOSError::new_err(format!("open_edit: {error}")))?;
        warn_unsupported_artifacts(
            py,
            has_unsupported_artifacts,
            options.is_none_or(|options| options.warn_on_unsupported_artifacts),
        )?;
        state.named_styles = named_styles_from_python(named_styles)?;
        Ok(Self {
            state: Rc::new(RefCell::new(state)),
        })
    }

    #[classmethod]
    #[pyo3(signature = (path, options=None, *, named_styles=None))]
    fn open_edit(
        _: &Bound<'_, PyType>,
        path: PathBuf,
        options: Option<&OpenOptions>,
        named_styles: Option<&Bound<'_, PyAny>>,
        py: Python<'_>,
    ) -> PyResult<Self> {
        let default = LoadLimits::default();
        let limits = options.map_or(&default, |options| &options.load_limits);
        let (mut state, has_unsupported_artifacts) =
            session_from_ooxml_path(&path, limits, "open_edit")
                .map_err(|error| PyOSError::new_err(format!("open_edit: {error}")))?;
        warn_unsupported_artifacts(
            py,
            has_unsupported_artifacts,
            options.is_none_or(|options| options.warn_on_unsupported_artifacts),
        )?;
        state.named_styles = named_styles_from_python(named_styles)?;
        Ok(Self {
            state: Rc::new(RefCell::new(state)),
        })
    }

    #[classmethod]
    #[pyo3(signature = (bytes, options=None, *, render_formulas=false))]
    fn open_template_bytes(
        _: &Bound<'_, PyType>,
        bytes: &[u8],
        options: Option<&OpenOptions>,
        render_formulas: bool,
        py: Python<'_>,
    ) -> PyResult<Template> {
        let default = LoadLimits::default();
        let limits = options.map_or(&default, |options| &options.load_limits);
        let (state, has_unsupported_artifacts) = session_from_ooxml(bytes, limits, "open_template")
            .map_err(|error| PyOSError::new_err(format!("open_template: {error}")))?;
        warn_unsupported_artifacts(
            py,
            has_unsupported_artifacts,
            options.is_none_or(|options| options.warn_on_unsupported_artifacts),
        )?;
        Ok(Template {
            origin: state.ooxml.origin.clone(),
            state,
            render_formulas,
        })
    }

    #[classmethod]
    #[pyo3(signature = (path, options=None, *, render_formulas=false))]
    fn open_template(
        _: &Bound<'_, PyType>,
        path: PathBuf,
        options: Option<&OpenOptions>,
        render_formulas: bool,
        py: Python<'_>,
    ) -> PyResult<Template> {
        let default = LoadLimits::default();
        let limits = options.map_or(&default, |options| &options.load_limits);
        let (state, has_unsupported_artifacts) =
            session_from_ooxml_path(&path, limits, "open_template")
                .map_err(|error| PyOSError::new_err(format!("open_template: {error}")))?;
        warn_unsupported_artifacts(
            py,
            has_unsupported_artifacts,
            options.is_none_or(|options| options.warn_on_unsupported_artifacts),
        )?;
        Ok(Template {
            origin: state.ooxml.origin.clone(),
            state,
            render_formulas,
        })
    }

    fn add_worksheet(&mut self, name: String) -> PyResult<Worksheet> {
        let mut state = self.state.borrow_mut();
        let index = WorkbookService::<(), ()>::add_worksheet(&mut state.state, name)
            .map_err(|error| PyValueError::new_err(error.to_string()))?;
        Ok(Worksheet {
            index,
            state: Rc::clone(&self.state),
        })
    }

    fn worksheet(&self, name: String) -> PyResult<Worksheet> {
        let index = WorkbookService::<(), ()>::worksheet(&self.state.borrow().state, &name)
            .map_err(|error| PyValueError::new_err(error.to_string()))?;
        Ok(Worksheet {
            index,
            state: Rc::clone(&self.state),
        })
    }

    fn to_bytes<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyBytes>> {
        materialize_write_blocks(&mut self.state.borrow_mut());
        let bytes = self.to_xlsx_bytes().map_err(PyRuntimeError::new_err)?;
        Ok(PyBytes::new(py, &bytes))
    }

    fn save(&self, path: PathBuf) -> PyResult<()> {
        materialize_write_blocks(&mut self.state.borrow_mut());
        self.save_to_path(&path).map_err(PyRuntimeError::new_err)
    }

    fn commit(&self) {
        let mut state = self.state.borrow_mut();
        materialize_write_blocks(&mut state);
        state.requires_commit = false;
    }
}

fn named_styles_from_python(
    named_styles: Option<&Bound<'_, PyAny>>,
) -> PyResult<HashMap<String, StyleData>> {
    let mut styles = HashMap::new();
    if let Some(named_styles) = named_styles {
        for item in named_styles.call_method0("items")?.try_iter()? {
            let (name, style) = item?.extract::<(String, PyRef<'_, Style>)>()?;
            styles.insert(name, style.resolve_full());
        }
    }
    Ok(styles)
}

#[pymethods]
impl OpenOptions {
    #[new]
    #[pyo3(signature = (warn_on_unsupported_artifacts=true, load_limits=None))]
    fn new(
        warn_on_unsupported_artifacts: bool,
        load_limits: Option<PyRef<'_, LoadLimits>>,
    ) -> Self {
        Self {
            warn_on_unsupported_artifacts,
            load_limits: load_limits.map_or_else(LoadLimits::default, |limits| limits.clone()),
        }
    }
}

impl Default for LoadLimits {
    fn default() -> Self {
        Self {
            max_compressed_bytes: 100 * 1024 * 1024,
            max_uncompressed_bytes: 1024 * 1024 * 1024,
            max_compression_ratio: 100,
            max_xml_depth: 128,
        }
    }
}

#[pymethods]
impl LoadLimits {
    #[new]
    #[pyo3(signature = (max_compressed_bytes=100 * 1024 * 1024, max_uncompressed_bytes=1024 * 1024 * 1024, max_compression_ratio=100, max_xml_depth=128))]
    fn new(
        max_compressed_bytes: u64,
        max_uncompressed_bytes: u64,
        max_compression_ratio: u64,
        max_xml_depth: usize,
    ) -> PyResult<Self> {
        if max_compressed_bytes == 0
            || max_uncompressed_bytes == 0
            || max_compression_ratio == 0
            || max_xml_depth == 0
        {
            return Err(PyValueError::new_err("LoadLimits: values must be positive"));
        }
        Ok(Self {
            max_compressed_bytes,
            max_uncompressed_bytes,
            max_compression_ratio,
            max_xml_depth,
        })
    }
}

#[pymethods]
impl WorkbookDefaults {
    #[new]
    #[pyo3(signature = (timezone=None, number=None, money=None, percent=None, date=None, datetime=None, time=None))]
    fn new(
        timezone: Option<String>,
        number: Option<String>,
        money: Option<String>,
        percent: Option<String>,
        date: Option<String>,
        datetime: Option<String>,
        time: Option<String>,
    ) -> PyResult<Self> {
        let defaults = Self::default();
        let timezone = timezone.unwrap_or(defaults.timezone.clone());
        let number = number.unwrap_or(defaults.number.clone());
        let money = money.unwrap_or(defaults.money.clone());
        let percent = percent.unwrap_or(defaults.percent.clone());
        let date = date.unwrap_or(defaults.date.clone());
        let datetime = datetime.unwrap_or(defaults.datetime.clone());
        let time = time.unwrap_or(defaults.time.clone());
        if [&number, &money, &percent, &date, &datetime, &time]
            .iter()
            .any(|format| format.is_empty())
        {
            return Err(PyValueError::new_err(
                "WorkbookDefaults: formats must not be empty",
            ));
        }
        Python::attach(|py| {
            PyModule::import(py, "zoneinfo")?
                .getattr("ZoneInfo")?
                .call1((&timezone,))?;
            Ok(Self {
                data: WorkbookDefaultsData {
                    timezone,
                    number,
                    money,
                    percent,
                    date,
                    datetime,
                    time,
                },
            })
        })
    }
}

#[pymethods]
impl TableSpec {
    #[new]
    #[allow(clippy::too_many_arguments)]
    #[pyo3(signature = (headers=None, header_first_row=false, name=None, style=None, totals=None, range=None, column_formats=None, sort_by=None))]
    fn new(
        headers: Option<Vec<String>>,
        header_first_row: bool,
        name: Option<String>,
        style: Option<String>,
        totals: Option<HashMap<String, String>>,
        range: Option<String>,
        column_formats: Option<HashMap<String, String>>,
        sort_by: Option<&Bound<'_, PyAny>>,
    ) -> PyResult<Self> {
        if headers.is_some() && header_first_row {
            return Err(PyValueError::new_err(
                "TableSpec: headers and header_first_row are mutually exclusive",
            ));
        }
        if headers.as_ref().is_some_and(|headers| headers.is_empty()) {
            return Err(PyValueError::new_err(
                "TableSpec: headers must not be empty",
            ));
        }
        if name.as_ref().is_some_and(String::is_empty) {
            return Err(PyValueError::new_err("TableSpec: name must not be empty"));
        }
        if totals.as_ref().is_some_and(HashMap::is_empty) {
            return Err(PyValueError::new_err("TableSpec: totals must not be empty"));
        }
        let sort_by = sort_by
            .map(|sort_by| {
                sort_by
                    .try_iter()?
                    .map(|key| Ok(key?.extract::<PyRef<'_, SortKey>>()?.data.clone()))
                    .collect::<PyResult<Vec<_>>>()
            })
            .transpose()?
            .unwrap_or_default();
        Ok(Self {
            headers,
            header_first_row,
            name,
            style,
            totals,
            range,
            column_formats: column_formats.unwrap_or_default(),
            sort_by,
        })
    }

    #[getter]
    fn headers(&self) -> Option<Vec<String>> {
        self.headers.clone()
    }

    #[setter]
    fn set_headers(&mut self, headers: Option<Vec<String>>) -> PyResult<()> {
        if headers.as_ref().is_some_and(Vec::is_empty) {
            return Err(PyValueError::new_err(
                "TableSpec: headers must not be empty",
            ));
        }
        self.headers = headers;
        Ok(())
    }

    #[getter]
    fn header_first_row(&self) -> bool {
        self.header_first_row
    }

    #[getter]
    fn name(&self) -> Option<String> {
        self.name.clone()
    }

    #[setter]
    fn set_name(&mut self, name: Option<String>) -> PyResult<()> {
        if name.as_ref().is_some_and(String::is_empty) {
            return Err(PyValueError::new_err("TableSpec: name must not be empty"));
        }
        self.name = name;
        Ok(())
    }

    #[getter]
    fn style(&self) -> Option<String> {
        self.style.clone()
    }

    #[setter]
    fn set_style(&mut self, style: Option<String>) {
        self.style = style;
    }

    #[getter]
    fn totals(&self) -> Option<HashMap<String, String>> {
        self.totals.clone()
    }

    #[setter]
    fn set_totals(&mut self, totals: Option<HashMap<String, String>>) -> PyResult<()> {
        if totals.as_ref().is_some_and(HashMap::is_empty) {
            return Err(PyValueError::new_err("TableSpec: totals must not be empty"));
        }
        self.totals = totals;
        Ok(())
    }

    #[getter]
    fn range(&self) -> Option<String> {
        self.range.clone()
    }

    #[setter]
    fn set_range(&mut self, range: Option<String>) {
        self.range = range;
    }

    #[getter]
    fn column_formats(&self) -> HashMap<String, String> {
        self.column_formats.clone()
    }

    #[setter]
    fn set_column_formats(&mut self, column_formats: HashMap<String, String>) {
        self.column_formats = column_formats;
    }

    #[getter]
    fn sort_by(&self) -> Vec<SortKey> {
        self.sort_by
            .iter()
            .cloned()
            .map(|data| SortKey { data })
            .collect()
    }

    #[setter]
    fn set_sort_by(&mut self, sort_by: &Bound<'_, PyAny>) -> PyResult<()> {
        self.sort_by = sort_by
            .try_iter()?
            .map(|key| Ok(key?.extract::<PyRef<'_, SortKey>>()?.data.clone()))
            .collect::<PyResult<Vec<_>>>()?;
        Ok(())
    }
}

#[pymethods]
impl SortKey {
    #[new]
    #[pyo3(signature = (column, descending=false))]
    fn new(column: &Bound<'_, PyAny>, descending: bool) -> PyResult<Self> {
        let column = if let Ok(column) = column.extract::<String>() {
            if column.is_empty() {
                return Err(PyValueError::new_err("SortKey: column must not be empty"));
            }
            SortColumn::Header(column)
        } else if column.is_instance_of::<PyBool>() {
            return Err(PyTypeError::new_err(
                "SortKey: column must be a header name or 1-based index",
            ));
        } else {
            let index = column.extract::<usize>().map_err(|_| {
                PyTypeError::new_err("SortKey: column must be a header name or 1-based index")
            })?;
            if index == 0 {
                return Err(PyValueError::new_err(
                    "SortKey: column index must be 1-based",
                ));
            }
            SortColumn::Index(index)
        };
        Ok(Self {
            data: SortKeyData { column, descending },
        })
    }

    #[getter]
    fn column(&self, py: Python<'_>) -> Py<PyAny> {
        match &self.data.column {
            SortColumn::Header(column) => column.into_pyobject(py).unwrap().into_any().unbind(),
            SortColumn::Index(column) => column.into_pyobject(py).unwrap().into_any().unbind(),
        }
    }

    #[getter]
    fn descending(&self) -> bool {
        self.data.descending
    }
}

#[pymethods]
impl ExcelTable {
    #[getter]
    fn name(&self) -> String {
        self.state.borrow().tables[self.index].name.clone()
    }

    #[getter]
    fn spec(&self) -> TableSpec {
        let table = &self.state.borrow().tables[self.index];
        TableSpec {
            headers: Some(table.headers.clone()),
            header_first_row: false,
            name: Some(table.name.clone()),
            style: table.style.clone(),
            totals: table.totals.clone(),
            range: Some(cell_range_reference(table)),
            column_formats: table.column_formats.clone(),
            sort_by: table.sort_by.clone(),
        }
    }

    #[getter]
    fn top_left(&self) -> PyResult<Cell> {
        let table = self.state.borrow().tables[self.index].clone();
        Worksheet {
            index: table.sheet,
            state: Rc::clone(&self.state),
        }
        .cell(cell_reference(table.first_row, table.first_column))
    }

    fn apply_spec(&self, spec: PyRef<'_, TableSpec>) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        let mut state = self.state.borrow_mut();
        if !spec.sort_by.is_empty() && state.requires_commit {
            return Err(PyValueError::new_err(
                "ExcelTable.apply_spec: call workbook.commit() before sorting",
            ));
        }
        let current = state.tables[self.index].clone();
        materialize_intersecting_write_blocks(
            &mut state,
            current.sheet,
            current.first_row,
            current.first_column,
            current.last_row,
            current.last_column,
        );
        let mut updated = current.clone();
        if let Some(range) = &spec.range {
            let (first_row, first_column, last_row, last_column) = cell_range(range)?;
            updated.first_row = first_row;
            updated.first_column = first_column;
            updated.last_row = last_row;
            updated.last_column = last_column;
        }
        if let Some(headers) = &spec.headers {
            if headers.len() != updated.last_column - updated.first_column + 1 {
                return Err(PyValueError::new_err(
                    "ExcelTable.apply_spec: headers length must match range width",
                ));
            }
            updated.headers = headers.clone();
        }
        if let Some(name) = &spec.name {
            updated.name = name.clone();
        }
        updated.style = spec.style.clone();
        updated.totals = spec.totals.clone();
        match (current.totals.is_some(), updated.totals.is_some()) {
            (false, true) => {
                updated.last_row = updated.last_row.checked_add(1).ok_or_else(|| {
                    PyValueError::new_err("ExcelTable.apply_spec: totals exceed worksheet bounds")
                })?;
            }
            (true, false) => updated.last_row -= 1,
            _ => {}
        }
        updated.column_formats = spec.column_formats.clone();
        updated.sort_by = spec.sort_by.clone();
        if updated.totals.as_ref().is_some_and(|totals| {
            totals.is_empty()
                || totals.keys().any(|name| !updated.headers.contains(name))
                || totals.values().any(|total| {
                    !matches!(total.as_str(), "sum" | "average" | "count" | "min" | "max")
                })
        }) {
            return Err(PyValueError::new_err(
                "ExcelTable.apply_spec: totals must name existing columns and use a supported function",
            ));
        }
        if updated
            .column_formats
            .iter()
            .any(|(header, format)| !updated.headers.contains(header) || format.is_empty())
        {
            return Err(PyValueError::new_err(
                "ExcelTable.apply_spec: column_formats must name columns with non-empty formats",
            ));
        }
        if updated
            .style
            .as_deref()
            .is_some_and(|style| !is_builtin_table_style(style))
        {
            return Err(PyValueError::new_err(
                "ExcelTable.apply_spec: style must be a built-in Excel Table style",
            ));
        }
        let pivot_source = state.pivot_sources.contains(&current.name);
        if pivot_source
            && (current.headers != updated.headers
                || current.first_row != updated.first_row
                || current.first_column != updated.first_column
                || current.last_row != updated.last_row
                || current.last_column != updated.last_column
                || current.column_formats != updated.column_formats)
        {
            return Err(PyValueError::new_err(
                "ExcelTable.apply_spec: cannot change a Pivot source schema",
            ));
        }
        if updated.name.is_empty()
            || !updated
                .name
                .bytes()
                .all(|byte| byte.is_ascii_alphanumeric() || byte == b'_')
            || updated
                .name
                .bytes()
                .next()
                .is_some_and(|byte| byte.is_ascii_digit())
            || state.tables.iter().enumerate().any(|(index, table)| {
                index != self.index && table.name.eq_ignore_ascii_case(&updated.name)
            })
        {
            return Err(PyValueError::new_err(
                "ExcelTable.apply_spec: invalid or duplicate table name",
            ));
        }
        if state.merges.iter().any(|merge| {
            merge.sheet == updated.sheet
                && merge.first_row <= updated.last_row
                && updated.first_row <= merge.last_row
                && merge.first_column <= updated.last_column
                && updated.first_column <= merge.last_column
        }) || state.tables.iter().enumerate().any(|(index, table)| {
            index != self.index
                && table.sheet == updated.sheet
                && table.first_row <= updated.last_row
                && updated.first_row <= table.last_row
                && table.first_column <= updated.last_column
                && updated.first_column <= table.last_column
        }) {
            return Err(PyValueError::new_err(
                "ExcelTable.apply_spec: range intersects a merge or table",
            ));
        }
        materialize_intersecting_write_blocks(
            &mut state,
            updated.sheet,
            updated.first_row,
            updated.first_column,
            updated.last_row,
            updated.last_column,
        );
        sort_table_rows(&mut state, &updated)?;
        apply_table_column_formats(&mut state, &current, &updated);
        if pivot_source && current.name != updated.name {
            state.pivot_sources.remove(&current.name);
            state.pivot_sources.insert(updated.name.clone());
            state
                .ooxml
                .pivot_renames
                .push((current.name.clone(), updated.name.clone()));
        }
        if current.headers != updated.headers {
            for (column, header) in updated.headers.iter().enumerate() {
                write_cell_value(
                    &mut state,
                    (
                        updated.sheet,
                        updated.first_row,
                        updated.first_column + column,
                    ),
                    CellValue::Text(header.clone()),
                );
            }
        }
        let mut metadata = state
            .ooxml
            .tables
            .remove(&table_key(&current))
            .unwrap_or_default();
        metadata.dirty = true;
        state.ooxml.tables.insert(table_key(&updated), metadata);
        state.tables[self.index] = updated;
        Ok(())
    }

    fn delete(&self) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        let mut state = self.state.borrow_mut();
        let table =
            state.tables.get(self.index).cloned().ok_or_else(|| {
                PyValueError::new_err("ExcelTable.delete: table no longer exists")
            })?;
        if state.pivot_sources.contains(&table.name) {
            return Err(PyValueError::new_err(
                "ExcelTable.delete: cannot delete a Pivot source Table",
            ));
        }
        materialize_intersecting_write_blocks(
            &mut state,
            table.sheet,
            table.first_row,
            table.first_column,
            table.last_row,
            table.last_column,
        );
        for row in table.first_row..=table.last_row {
            for column in table.first_column..=table.last_column {
                let position = (table.sheet, row, column);
                state.values.remove(&position);
                state.ooxml.patches.remove(&position);
                state.styles.remove(&position);
                state.source_styles.remove(&position);
                state.ooxml.source_style_ids.remove(&position);
                state.formula_caches.remove(&position);
                state.formula_cache_absent.remove(&position);
                state.ooxml.clears.insert(position);
            }
        }
        state.tables.remove(self.index);
        if let Some(part) = state
            .ooxml
            .tables
            .remove(&table_key(&table))
            .and_then(|metadata| metadata.part)
        {
            state.ooxml.deleted_tables.push(DeletedTable {
                sheet: table.sheet,
                part,
            });
        }
        Ok(())
    }
}

#[pymethods]
impl Template {
    #[classmethod]
    #[pyo3(signature = (workbook, *, render_formulas=false))]
    fn compile(
        _: &Bound<'_, PyType>,
        workbook: PyRef<'_, Workbook>,
        render_formulas: bool,
    ) -> Self {
        Self {
            state: workbook.state.borrow().clone(),
            origin: workbook.state.borrow().ooxml.origin.clone(),
            render_formulas,
        }
    }

    fn render(&self, context: &Bound<'_, PyDict>) -> PyResult<Workbook> {
        let mut state = self.state.clone();
        let mut blocks = template_blocks(&state)?;
        let template_sheets = blocks
            .iter()
            .map(|block| block.sheet)
            .collect::<HashSet<_>>();
        if self.origin.is_some() {
            state.ooxml.template_clears = state
                .values
                .keys()
                .chain(state.source_styles.keys())
                .filter(|(sheet, ..)| template_sheets.contains(sheet))
                .copied()
                .collect();
            let source_styles = state
                .source_styles
                .iter()
                .filter(|((sheet, ..), _)| template_sheets.contains(sheet))
                .map(|(position, style)| (*position, style.clone()))
                .collect::<Vec<_>>();
            state.styles.extend(source_styles);
        }
        blocks.sort_by_key(|block| (block.sheet, std::cmp::Reverse(block.first_row)));
        for block in blocks {
            render_template_block(&mut state, context, &block)?;
        }
        let mut patches = HashMap::new();
        let mut formula_caches = HashMap::new();
        for (position, value) in &mut state.values {
            let CellValue::Text(text) = value else {
                continue;
            };
            let rendered = render_template_text(text, context)?;
            if let Some(cache) = template_formula_cache(text, context)? {
                formula_caches.insert(*position, cache);
            }
            if self.origin.is_some() && text.contains("{{") {
                patches.insert(*position, rendered.clone());
            }
            *value = rendered;
        }
        for (position, cache) in formula_caches {
            match cache {
                Some(cache) => {
                    state.formula_caches.insert(position, cache);
                }
                None => {
                    state.formula_cache_absent.insert(position);
                }
            }
        }
        if self.origin.is_some() {
            state.ooxml.patches.extend(patches);
        }
        if self.render_formulas {
            let formulas = state
                .values
                .iter()
                .filter_map(|(position, value)| match value {
                    CellValue::Formula(formula)
                        if formula.contains("{{") || formula.contains("}}") =>
                    {
                        Some((*position, render_template_formula(formula, context)))
                    }
                    _ => None,
                })
                .collect::<Vec<_>>();
            for (position, formula) in formulas {
                let value = CellValue::Formula(formula?);
                state.values.insert(position, value.clone());
                if self.origin.is_some() {
                    state.ooxml.patches.insert(position, value);
                }
            }
        }
        if self.origin.is_some() {
            let patches = state
                .values
                .iter()
                .filter(|((sheet, ..), _)| template_sheets.contains(sheet))
                .map(|(position, value)| (*position, value.clone()))
                .collect::<Vec<_>>();
            state.ooxml.patches.extend(patches);
        }
        Ok(Workbook {
            state: Rc::new(RefCell::new(state)),
        })
    }
}

fn template_blocks(state: &WorkbookSession) -> PyResult<Vec<TemplateBlock>> {
    domain::template::find_blocks(&state.state).map_err(PyValueError::new_err)
}

fn render_template_block(
    state: &mut WorkbookSession,
    context: &Bound<'_, PyDict>,
    block: &TemplateBlock,
) -> PyResult<()> {
    if state.merges.iter().any(|merge| {
        merge.sheet == block.sheet
            && merge.first_row <= block.last_row
            && block.first_row <= merge.last_row
    }) || state.tables.iter().any(|table| {
        table.sheet == block.sheet
            && table.first_row <= block.last_row
            && block.first_row <= table.last_row
    }) || state
        .formula_groups
        .iter()
        .any(|group| group.sheet == block.sheet && group.last_row >= block.first_row)
        || state.values.iter().any(|(&(sheet, row, _), value)| {
            let CellValue::Formula(formula) = value else {
                return false;
            };
            (sheet == block.sheet && row >= block.first_row)
                || formula_references_block(formula, sheet, block, &state.worksheets)
        })
        || state.ooxml.patches.iter().any(|(&(sheet, row, _), value)| {
            let CellValue::Formula(formula) = value else {
                return false;
            };
            (sheet == block.sheet && row >= block.first_row)
                || formula_references_block(formula, sheet, block, &state.worksheets)
        })
    {
        return Err(PyValueError::new_err(
            "Template: repeating rows cannot intersect merge, table, or formula",
        ));
    }

    let collection = context
        .get_item(&block.name)?
        .ok_or_else(|| PyValueError::new_err("Template: missing path"))?;
    if collection.is_instance_of::<PyDict>() || collection.extract::<String>().is_ok() {
        return Err(PyValueError::new_err(
            "Template: repeating rows require a collection",
        ));
    }
    let items = collection
        .try_iter()
        .map_err(|_| PyValueError::new_err("Template: repeating rows require a collection"))?
        .map(|item| item.map(|item| item.unbind()))
        .collect::<PyResult<Vec<_>>>()?;
    let body_rows = block.last_row - block.first_row - 1;
    if block.first_row + items.len() * body_rows > 1_048_576
        || template_repeat_exceeds_bounds(state, block, items.len())?
    {
        return Err(PyValueError::new_err(
            "Template: repeating rows exceed worksheet bounds",
        ));
    }

    let values = std::mem::take(&mut state.values);
    for ((sheet, row, column), value) in values {
        for (target_row, item_index) in template_target_rows(block, sheet, row, items.len())? {
            let value = match (&value, item_index) {
                (CellValue::Text(text), Some(index)) => render_template_text_with_item(
                    text,
                    context,
                    Some(items[index].bind(context.py())),
                )?,
                _ => value.clone(),
            };
            state.values.insert((sheet, target_row, column), value);
        }
    }
    state.styles = template_repeat_entries(std::mem::take(&mut state.styles), block, items.len())?;
    state.ooxml.patches =
        template_repeat_entries(std::mem::take(&mut state.ooxml.patches), block, items.len())?;
    state.formula_caches = template_repeat_entries(
        std::mem::take(&mut state.formula_caches),
        block,
        items.len(),
    )?;
    state.formula_cache_absent = template_repeat_set(
        std::mem::take(&mut state.formula_cache_absent),
        block,
        items.len(),
    )?;
    state.row_heights =
        template_repeat_row_entries(std::mem::take(&mut state.row_heights), block, items.len())?;
    state.ooxml.clears =
        template_repeat_set(std::mem::take(&mut state.ooxml.clears), block, items.len())?;
    for merge in &mut state.merges {
        if merge.sheet == block.sheet && merge.first_row > block.last_row {
            merge.first_row = template_shifted_row(block, merge.first_row, items.len())?;
            merge.last_row = template_shifted_row(block, merge.last_row, items.len())?;
        }
    }
    for table in &mut state.tables {
        if table.sheet == block.sheet && table.first_row > block.last_row {
            table.first_row = template_shifted_row(block, table.first_row, items.len())?;
            table.last_row = template_shifted_row(block, table.last_row, items.len())?;
        }
    }
    Ok(())
}

fn formula_references_block(
    formula: &str,
    formula_sheet: usize,
    block: &TemplateBlock,
    worksheets: &[String],
) -> bool {
    let bytes = formula.as_bytes();
    let mut index = 0;
    while index < bytes.len() {
        if bytes[index] == b'"' {
            index += 1;
            while index < bytes.len() {
                if bytes[index] == b'"' {
                    index += 1;
                    if bytes.get(index) != Some(&b'"') {
                        break;
                    }
                }
                index += 1;
            }
            continue;
        }
        let (prefix_length, reference_sheet) = worksheet_prefix(&formula[index..], worksheets)
            .map(|(prefix, worksheet)| {
                (
                    prefix.len(),
                    worksheets
                        .iter()
                        .position(|name| name.eq_ignore_ascii_case(worksheet)),
                )
            })
            .unwrap_or((0, Some(formula_sheet)));
        if let Some((end, row_start, row_end)) = a1_reference(bytes, index + prefix_length) {
            if reference_sheet == Some(block.sheet)
                && formula[row_start..row_end]
                    .parse::<usize>()
                    .is_ok_and(|row| (block.first_row + 1..=block.last_row + 1).contains(&row))
            {
                return true;
            }
            index = end;
        } else {
            index += 1;
        }
    }
    false
}

fn template_repeat_exceeds_bounds(
    state: &WorkbookSession,
    block: &TemplateBlock,
    count: usize,
) -> PyResult<bool> {
    let exceeds = |row| {
        row > block.last_row
            && template_shifted_row(block, row, count).is_ok_and(|row| row >= 1_048_576)
    };
    Ok(state
        .values
        .keys()
        .any(|(sheet, row, _)| *sheet == block.sheet && exceeds(*row))
        || state
            .ooxml
            .patches
            .keys()
            .any(|(sheet, row, _)| *sheet == block.sheet && exceeds(*row))
        || state
            .styles
            .keys()
            .any(|(sheet, row, _)| *sheet == block.sheet && exceeds(*row))
        || state
            .row_heights
            .keys()
            .any(|(sheet, row)| *sheet == block.sheet && exceeds(*row))
        || state
            .ooxml
            .clears
            .iter()
            .any(|(sheet, row, _)| *sheet == block.sheet && exceeds(*row))
        || state
            .merges
            .iter()
            .any(|merge| merge.sheet == block.sheet && exceeds(merge.last_row))
        || state
            .tables
            .iter()
            .any(|table| table.sheet == block.sheet && exceeds(table.last_row)))
}

fn template_shifted_row(block: &TemplateBlock, row: usize, count: usize) -> PyResult<usize> {
    template_target_rows(block, block.sheet, row, count)?
        .first()
        .map(|(row, _)| *row)
        .ok_or_else(|| PyValueError::new_err("Template: invalid repeating rows"))
}

fn template_target_rows(
    block: &TemplateBlock,
    sheet: usize,
    row: usize,
    count: usize,
) -> PyResult<Vec<(usize, Option<usize>)>> {
    if sheet != block.sheet || row < block.first_row {
        return Ok(vec![(row, None)]);
    }
    if row <= block.last_row {
        if row == block.first_row || row == block.last_row {
            return Ok(Vec::new());
        }
        let body_rows = block.last_row - block.first_row - 1;
        return Ok((0..count)
            .map(|index| {
                (
                    block.first_row + index * body_rows + row - block.first_row - 1,
                    Some(index),
                )
            })
            .collect());
    }
    let body_rows = block.last_row - block.first_row - 1;
    let removed = block.last_row - block.first_row + 1;
    let added = count * body_rows;
    let target = if added >= removed {
        row + added - removed
    } else {
        row.checked_sub(removed - added)
            .ok_or_else(|| PyValueError::new_err("Template: invalid repeating rows"))?
    };
    Ok(vec![(target, None)])
}

fn template_repeat_entries<T: Clone>(
    entries: HashMap<(usize, usize, usize), T>,
    block: &TemplateBlock,
    count: usize,
) -> PyResult<HashMap<(usize, usize, usize), T>> {
    domain::template::repeat_entries(entries, block, count).map_err(PyValueError::new_err)
}

fn template_repeat_row_entries(
    entries: HashMap<(usize, usize), f64>,
    block: &TemplateBlock,
    count: usize,
) -> PyResult<HashMap<(usize, usize), f64>> {
    domain::template::repeat_row_entries(entries, block, count).map_err(PyValueError::new_err)
}

fn template_repeat_set(
    entries: HashSet<(usize, usize, usize)>,
    block: &TemplateBlock,
    count: usize,
) -> PyResult<HashSet<(usize, usize, usize)>> {
    domain::template::repeat_set(entries, block, count).map_err(PyValueError::new_err)
}

fn render_template_text(text: &str, context: &Bound<'_, PyDict>) -> PyResult<CellValue> {
    render_template_text_with_item(text, context, None)
}

fn render_template_text_with_item(
    text: &str,
    context: &Bound<'_, PyDict>,
    item: Option<&Bound<'_, PyAny>>,
) -> PyResult<CellValue> {
    let text = text.replace("{{{{", "\u{1}").replace("}}}}", "\u{2}");
    let Some(_) = text.find("{{") else {
        if text.contains("}}") {
            return Err(PyValueError::new_err("Template: malformed placeholder"));
        }
        return Ok(CellValue::Text(
            text.replace('\u{1}', "{{").replace('\u{2}', "}}"),
        ));
    };
    let mut output = String::new();
    let mut remaining = text.as_str();
    let mut only = None;
    while let Some(start) = remaining.find("{{") {
        output.push_str(&remaining[..start]);
        let after = &remaining[start + 2..];
        let end = after
            .find("}}")
            .ok_or_else(|| PyValueError::new_err("Template: malformed placeholder"))?;
        let path = after[..end].trim();
        let value = if let Some(path) = path.strip_prefix("root.") {
            template_path(context, path)?
        } else if let Some(path) = path.strip_prefix("item.") {
            let item =
                item.ok_or_else(|| PyValueError::new_err("Template: malformed placeholder"))?;
            template_object_path(item, path)?
        } else {
            return Err(PyValueError::new_err("Template: malformed placeholder"));
        };
        if start == 0 && end + 2 == after.len() && output.is_empty() && only.is_none() {
            only = Some(value);
        } else {
            output.push_str(&template_interpolation(&value)?);
        }
        remaining = &after[end + 2..];
    }
    if remaining.contains("}}") {
        return Err(PyValueError::new_err("Template: malformed placeholder"));
    }
    output.push_str(remaining);
    match only {
        Some(value) if output.is_empty() => template_cell_value(&value),
        _ => Ok(CellValue::Text(
            output.replace('\u{1}', "{{").replace('\u{2}', "}}"),
        )),
    }
}

fn template_cell_value(value: &Bound<'_, PyAny>) -> PyResult<CellValue> {
    if let Ok(value) = value.extract::<PyRef<'_, FormulaValue>>() {
        return Ok(CellValue::Formula(value.expression.clone()));
    }
    let datetime = PyModule::import(value.py(), "datetime")?;
    if value.is_instance(&datetime.getattr("datetime")?)? {
        return Ok(CellValue::DateTime(datetime_from_python(value)?));
    }
    if value.is_instance(&datetime.getattr("date")?)? {
        return Ok(CellValue::Date(date_from_python(value)?));
    }
    cell_value_from_python(value, "UTC")
}

fn template_formula_cache(text: &str, context: &Bound<'_, PyDict>) -> PyResult<FormulaCache> {
    let Some(path) = text
        .strip_prefix("{{")
        .and_then(|text| text.strip_suffix("}}"))
    else {
        return Ok(None);
    };
    let Some(path) = path.trim().strip_prefix("root.") else {
        return Ok(None);
    };
    Ok(template_path(context, path)?
        .extract::<PyRef<'_, FormulaValue>>()
        .ok()
        .map(|value| value.cached_value.clone()))
}

fn render_template_formula(expression: &str, context: &Bound<'_, PyDict>) -> PyResult<String> {
    let mut output = String::new();
    let mut remaining = expression;
    while !remaining.is_empty() {
        if let Some(quoted) = remaining.strip_prefix('"') {
            let mut index = 0;
            loop {
                let Some(end) = quoted[index..].find('"') else {
                    return Err(PyValueError::new_err("Template: malformed formula string"));
                };
                index += end + 1;
                if quoted.as_bytes().get(index) == Some(&b'"') {
                    index += 1;
                    continue;
                }
                break;
            }
            let literal = &remaining[..index + 1];
            if literal.contains("{{") {
                return Err(PyValueError::new_err(
                    "Template: formula placeholder inside an Excel string literal",
                ));
            }
            output.push_str(literal);
            remaining = &remaining[index + 1..];
        } else if let Some(after) = remaining.strip_prefix("{{") {
            let end = after
                .find("}}")
                .ok_or_else(|| PyValueError::new_err("Template: malformed placeholder"))?;
            let path = after[..end].trim();
            let path = path
                .strip_prefix("root.")
                .ok_or_else(|| PyValueError::new_err("Template: malformed placeholder"))?;
            output.push_str(&template_formula_literal(&template_path(context, path)?)?);
            remaining = &after[end + 2..];
        } else if remaining.starts_with("}}") {
            return Err(PyValueError::new_err("Template: malformed placeholder"));
        } else {
            let length = remaining.chars().next().unwrap().len_utf8();
            output.push_str(&remaining[..length]);
            remaining = &remaining[length..];
        }
    }
    Ok(output)
}

fn template_formula_literal(value: &Bound<'_, PyAny>) -> PyResult<String> {
    if let Ok(value) = value.extract::<PyRef<'_, FormulaValue>>() {
        return Ok(value.expression.clone());
    }
    match template_cell_value(value)? {
        CellValue::Blank => Ok("\"\"".to_owned()),
        CellValue::Boolean(value) => Ok(if value { "TRUE" } else { "FALSE" }.to_owned()),
        CellValue::Number(value) if value.is_finite() => Ok(value.to_string()),
        CellValue::Number(_) => Err(PyValueError::new_err(
            "Template: formula placeholder must be a finite scalar",
        )),
        CellValue::Error(value) => Ok(value.to_owned()),
        CellValue::Formula(value) => Ok(value),
        CellValue::Link(_) => Err(PyValueError::new_err(
            "Template: formula placeholder cannot be a Link",
        )),
        CellValue::Text(value) => Ok(format!("\"{}\"", value.replace('"', "\"\""))),
        CellValue::Date(value) => Ok(format!(
            "\"{:04}-{:02}-{:02}\"",
            value.year, value.month, value.day
        )),
        CellValue::DateTime(value) => Ok(format!(
            "\"{:04}-{:02}-{:02}T{:02}:{:02}:{:02}.{:06}\"",
            value.date.year,
            value.date.month,
            value.date.day,
            value.hour,
            value.minute,
            value.second,
            value.microsecond
        )),
    }
}

fn template_path<'py>(context: &Bound<'py, PyDict>, path: &str) -> PyResult<Bound<'py, PyAny>> {
    let mut value: Bound<'py, PyAny> = context
        .get_item(path.split('.').next().unwrap())?
        .ok_or_else(|| PyValueError::new_err("Template: missing path"))?;
    for part in path.split('.').skip(1) {
        value = value
            .cast::<PyDict>()?
            .get_item(part)?
            .ok_or_else(|| PyValueError::new_err("Template: missing path"))?;
    }
    Ok(value)
}

fn template_object_path<'py>(value: &Bound<'py, PyAny>, path: &str) -> PyResult<Bound<'py, PyAny>> {
    let mut value = value.clone();
    for part in path.split('.') {
        value = value
            .cast::<PyDict>()?
            .get_item(part)?
            .ok_or_else(|| PyValueError::new_err("Template: missing path"))?;
    }
    Ok(value)
}

fn template_interpolation(value: &Bound<'_, PyAny>) -> PyResult<String> {
    if value.is_none() {
        return Ok(String::new());
    }
    if value.is_instance_of::<PyBool>() {
        return Ok(if value.extract::<bool>()? {
            "TRUE"
        } else {
            "FALSE"
        }
        .to_owned());
    }
    if value.is_instance(&PyModule::import(value.py(), "datetime")?.getattr("datetime")?)? {
        return value.call_method0("isoformat")?.extract();
    }
    Ok(value.str()?.to_str()?.to_owned())
}

#[pymethods]
impl BatchConfig {
    #[new]
    #[pyo3(signature = (start_row=1, start_column=None, *, end_column, batch_size=1000, metadata=false))]
    fn new(
        start_row: usize,
        start_column: Option<String>,
        end_column: String,
        batch_size: usize,
        metadata: bool,
    ) -> PyResult<Self> {
        if start_row == 0 || batch_size == 0 {
            return Err(PyValueError::new_err(
                "BatchConfig: start_row and batch_size must be positive",
            ));
        }
        let start_column = start_column.unwrap_or_else(|| "A".to_owned());
        let (_, start_column) = cell_position(&format!("{start_column}1"))?;
        let (_, end_column) = cell_position(&format!("{end_column}1"))?;
        if start_column > end_column {
            return Err(PyValueError::new_err(
                "BatchConfig: start_column must not exceed end_column",
            ));
        }
        Ok(Self {
            start_row,
            start_column,
            end_column,
            batch_size,
            metadata,
        })
    }
}

#[pymethods]
impl BatchCell {
    #[getter]
    fn value(&self) -> String {
        self.value.clone()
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
            .ok_or_else(|| PyTypeError::new_err("cell is not NUMBER"))
    }
    #[getter]
    fn boolean(&self) -> PyResult<bool> {
        self.boolean
            .ok_or_else(|| PyTypeError::new_err("cell is not BOOLEAN"))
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
            .ok_or_else(|| PyTypeError::new_err("cell is not FORMULA"))
    }
    #[getter]
    fn cached_value(&self) -> PyResult<String> {
        self.cached_value
            .clone()
            .ok_or_else(|| PyTypeError::new_err("cell.cached_value: formula has no cached value"))
    }
    #[getter]
    fn has_cached_value(&self) -> bool {
        self.cached_value.is_some()
    }
    #[getter]
    fn link(&self) -> PyResult<LinkValue> {
        self.link
            .clone()
            .ok_or_else(|| PyTypeError::new_err("cell is not LINK"))
    }
    #[getter]
    fn error(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        let error = self
            .error
            .ok_or_else(|| PyTypeError::new_err("cell is not ERROR"))?;
        Ok(PyModule::import(py, "ruxcel")?
            .getattr("ExcelError")?
            .getattr(excel_error_name(error))?
            .unbind())
    }

    fn __setattr__(&self, _name: &str, _value: &Bound<'_, PyAny>) -> PyResult<()> {
        Err(PyTypeError::new_err("BatchCell is immutable"))
    }
}

#[pymethods]
impl RowBatch {
    #[getter]
    fn start_row(&self) -> usize {
        self.start_row
    }

    #[getter]
    fn rows(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        let rows = self
            .rows
            .iter()
            .map(|row| {
                let cells = row
                    .iter()
                    .cloned()
                    .map(|cell| Py::new(py, cell))
                    .collect::<PyResult<Vec<_>>>()?;
                pyo3::types::PyTuple::new(py, cells)
            })
            .collect::<PyResult<Vec<_>>>()?;
        Ok(pyo3::types::PyTuple::new(py, rows)?.unbind().into())
    }
}

#[pymethods]
impl BatchScanner {
    fn __enter__(slf: PyRef<'_, Self>) -> PyRef<'_, Self> {
        slf
    }
    fn __exit__(
        &mut self,
        exc_type: &Bound<'_, PyAny>,
        exc_value: &Bound<'_, PyAny>,
        traceback: &Bound<'_, PyAny>,
    ) {
        let _ = (exc_type, exc_value, traceback);
        self.close();
    }
    fn __iter__(slf: PyRef<'_, Self>) -> PyRef<'_, Self> {
        slf
    }
    fn __next__(&self) -> PyResult<RowBatch> {
        match self.scan.recv() {
            Ok(Ok(batch)) => {
                let batch: BatchRows = batch.into();
                Ok(RowBatch {
                    start_row: batch.start_row,
                    rows: batch.rows,
                })
            }
            Ok(Err(error)) => Err(PyValueError::new_err(error)),
            Err(_) => Err(pyo3::exceptions::PyStopIteration::new_err("")),
        }
    }
    fn close(&mut self) {
        self.scan.close();
    }
}

#[pyfunction]
#[pyo3(signature = (source, *, sheet, config))]
fn scan_batches(
    source: &Bound<'_, PyAny>,
    sheet: String,
    config: &BatchConfig,
) -> PyResult<BatchScanner> {
    let source = if let Ok(bytes) = source.extract::<Vec<u8>>() {
        BatchScanSource::Bytes(bytes)
    } else {
        BatchScanSource::Path(source.extract::<PathBuf>()?)
    };
    let config = BatchScanConfig {
        start_row: config.start_row,
        start_column: config.start_column,
        end_column: config.end_column,
        batch_size: config.batch_size,
        metadata: config.metadata,
    };
    Ok(BatchScanner {
        scan: WorkbookService::new((), FileSystemStorage).start_batch_scan(
            OoxmlBatchReader,
            source,
            sheet,
            config,
        ),
    })
}

fn validate_kwargs(kwargs: Option<&Bound<'_, PyDict>>, allowed: &[&str]) -> PyResult<()> {
    let Some(kwargs) = kwargs else { return Ok(()) };
    for (name, _) in kwargs.iter() {
        let name = name.extract::<String>()?;
        if !allowed.contains(&name.as_str()) {
            return Err(PyTypeError::new_err(format!(
                "unexpected keyword argument: {name}"
            )));
        }
    }
    Ok(())
}

fn style_value(value: Option<Bound<'_, PyAny>>) -> Option<Bound<'_, PyAny>> {
    value.filter(|value| !value.is_instance_of::<Unset>())
}

#[pymethods]
impl Style {
    #[new]
    #[pyo3(signature = (**kwargs))]
    fn new(kwargs: Option<&Bound<'_, PyDict>>) -> PyResult<Self> {
        validate_kwargs(
            kwargs,
            &["number_format", "font", "fill", "border", "alignment"],
        )?;
        let patch = match style_value(
            kwargs.and_then(|kwargs| kwargs.get_item("number_format").ok().flatten()),
        ) {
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
        let font =
            match style_value(kwargs.and_then(|kwargs| kwargs.get_item("font").ok().flatten())) {
                None => FontStylePatch::Unset,
                Some(value) if value.is_none() => FontStylePatch::Reset,
                Some(value) => {
                    FontStylePatch::Set(value.extract::<PyRef<'_, Font>>()?.patch.clone())
                }
            };
        let fill =
            match style_value(kwargs.and_then(|kwargs| kwargs.get_item("fill").ok().flatten())) {
                None => FillStylePatch::Unset,
                Some(value) if value.is_none() => FillStylePatch::Reset,
                Some(value) => {
                    FillStylePatch::Set(value.extract::<PyRef<'_, Fill>>()?.patch.clone())
                }
            };
        let border =
            match style_value(kwargs.and_then(|kwargs| kwargs.get_item("border").ok().flatten())) {
                None => BorderStylePatch::Unset,
                Some(value) if value.is_none() => BorderStylePatch::Reset,
                Some(value) => BorderStylePatch::Set(Box::new(
                    value.extract::<PyRef<'_, Border>>()?.patch.clone(),
                )),
            };
        let alignment = match style_value(
            kwargs.and_then(|kwargs| kwargs.get_item("alignment").ok().flatten()),
        ) {
            None => AlignmentStylePatch::Unset,
            Some(value) if value.is_none() => AlignmentStylePatch::Reset,
            Some(value) => {
                AlignmentStylePatch::Set(value.extract::<PyRef<'_, Alignment>>()?.patch.clone())
            }
        };
        Ok(Self {
            patch,
            font,
            fill,
            border,
            alignment,
        })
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

    #[getter]
    fn fill(&self) -> Option<Fill> {
        match &self.fill {
            FillStylePatch::Unset => None,
            FillStylePatch::Reset => Some(Fill {
                patch: full_fill_patch(&default_fill()),
            }),
            FillStylePatch::Set(patch) => Some(Fill {
                patch: patch.clone(),
            }),
        }
    }

    #[getter]
    fn border(&self) -> Option<Border> {
        match &self.border {
            BorderStylePatch::Unset => None,
            BorderStylePatch::Reset => Some(Border {
                patch: full_border_patch(&default_border()),
            }),
            BorderStylePatch::Set(patch) => Some(Border {
                patch: (**patch).clone(),
            }),
        }
    }

    #[getter]
    fn alignment(&self) -> Option<Alignment> {
        match &self.alignment {
            AlignmentStylePatch::Unset => None,
            AlignmentStylePatch::Reset => Some(Alignment {
                patch: full_alignment_patch(&default_alignment()),
            }),
            AlignmentStylePatch::Set(patch) => Some(Alignment {
                patch: patch.clone(),
            }),
        }
    }

    #[staticmethod]
    fn default() -> Self {
        let data = default_style();
        Self::from_full(&data)
    }

    fn apply(&self, patch: &Style) -> Self {
        let data = patch.apply_to(self.resolve_full());
        Self {
            ..Self::from_full(&data)
        }
    }
}

#[pymethods]
impl Font {
    #[new]
    #[pyo3(signature = (**kwargs))]
    fn new(kwargs: Option<&Bound<'_, PyDict>>) -> PyResult<Self> {
        validate_kwargs(
            kwargs,
            &[
                "name",
                "size",
                "bold",
                "italic",
                "underline",
                "strike",
                "color",
            ],
        )?;
        let value =
            |name| style_value(kwargs.and_then(|kwargs| kwargs.get_item(name).ok().flatten()));
        let name = optional_string(value("name"), "Font: name", true)?;
        let size = optional_number(value("size"), "Font: size", true)?;
        let bold = value("bold")
            .map(|item| {
                if item.is_none() {
                    Ok(None)
                } else {
                    item.extract::<bool>().map(Some)
                }
            })
            .transpose()?;
        let italic = optional_bool(value("italic"))?;
        let underline = optional_enum(
            value("underline"),
            "Font: underline",
            &["single", "double", "singleAccounting", "doubleAccounting"],
        )?;
        let strike = optional_bool(value("strike"))?;
        let color = value("color")
            .map(|item| {
                if item.is_none() {
                    Ok(None)
                } else {
                    color_from_python(&item).map(Some)
                }
            })
            .transpose()?;
        Ok(Self {
            patch: FontPatch {
                name,
                size,
                bold,
                italic,
                underline,
                strike,
                color,
            },
        })
    }

    #[getter]
    fn name(&self) -> Option<String> {
        self.patch.name.clone().flatten()
    }

    #[getter]
    fn size(&self) -> Option<f64> {
        self.patch.size.flatten()
    }

    #[getter]
    fn bold(&self) -> Option<bool> {
        self.patch.bold.flatten()
    }

    #[getter]
    fn italic(&self) -> Option<bool> {
        self.patch.italic.flatten()
    }

    #[getter]
    fn underline(&self) -> Option<String> {
        self.patch.underline.clone().flatten()
    }

    #[getter]
    fn strike(&self) -> Option<bool> {
        self.patch.strike.flatten()
    }

    #[getter]
    fn color(&self) -> Option<ColorValue> {
        self.patch
            .color
            .clone()
            .flatten()
            .map(|value| ColorValue { value })
    }
}

#[pymethods]
impl ColorValue {
    #[classmethod]
    fn hex(_class: &Bound<'_, PyType>, value: String) -> PyResult<Self> {
        Ok(Self {
            value: normalize_color(&value)?,
        })
    }

    #[classmethod]
    fn rgb(_class: &Bound<'_, PyType>, red: i32, green: i32, blue: i32) -> PyResult<Self> {
        Ok(Self {
            value: rgb_color(red, green, blue)?,
        })
    }

    #[classmethod]
    fn rgba(
        _class: &Bound<'_, PyType>,
        red: i32,
        green: i32,
        blue: i32,
        alpha: &Bound<'_, PyAny>,
    ) -> PyResult<Self> {
        let alpha = alpha.extract::<f64>()?;
        if alpha != 255.0 && alpha != 1.0 {
            return Err(PyValueError::new_err("Color: alpha must be opaque"));
        }
        Ok(Self {
            value: rgb_color(red, green, blue)?,
        })
    }

    fn __str__(&self) -> String {
        self.value.clone()
    }

    fn __repr__(&self) -> String {
        format!("Color.hex('{}')", self.value)
    }
}

#[pymethods]
impl Fill {
    #[new]
    #[pyo3(signature = (**kwargs))]
    fn new(kwargs: Option<&Bound<'_, PyDict>>) -> PyResult<Self> {
        validate_kwargs(kwargs, &["pattern", "color"])?;
        let value =
            |name| style_value(kwargs.and_then(|kwargs| kwargs.get_item(name).ok().flatten()));
        let mut pattern = optional_enum(value("pattern"), "Fill: pattern", &["solid"])?;
        let color = optional_color(value("color"))?;
        if pattern.is_none() && matches!(color, Some(Some(_))) {
            pattern = Some(Some("solid".to_owned()));
        }
        Ok(Self {
            patch: FillPatch { pattern, color },
        })
    }

    #[getter]
    fn pattern(&self) -> Option<String> {
        self.patch.pattern.clone().flatten()
    }

    #[getter]
    fn color(&self) -> Option<ColorValue> {
        self.patch
            .color
            .clone()
            .flatten()
            .map(|value| ColorValue { value })
    }
}

#[pymethods]
impl BorderSide {
    #[new]
    #[pyo3(signature = (**kwargs))]
    fn new(kwargs: Option<&Bound<'_, PyDict>>) -> PyResult<Self> {
        validate_kwargs(kwargs, &["style", "color"])?;
        let value =
            |name| style_value(kwargs.and_then(|kwargs| kwargs.get_item(name).ok().flatten()));
        Ok(Self {
            patch: BorderSidePatch {
                style: optional_enum(value("style"), "BorderSide: style", BORDER_STYLES)?,
                color: optional_color(value("color"))?,
            },
        })
    }

    #[getter]
    fn style(&self) -> Option<String> {
        self.patch.style.clone().flatten()
    }

    #[getter]
    fn color(&self) -> Option<ColorValue> {
        self.patch
            .color
            .clone()
            .flatten()
            .map(|value| ColorValue { value })
    }
}

#[pymethods]
impl Border {
    #[new]
    #[pyo3(signature = (**kwargs))]
    fn new(kwargs: Option<&Bound<'_, PyDict>>) -> PyResult<Self> {
        validate_kwargs(kwargs, &["left", "right", "top", "bottom", "diagonal"])?;
        let value =
            |name| style_value(kwargs.and_then(|kwargs| kwargs.get_item(name).ok().flatten()));
        Ok(Self {
            patch: BorderPatch {
                left: border_side_part(value("left"))?,
                right: border_side_part(value("right"))?,
                top: border_side_part(value("top"))?,
                bottom: border_side_part(value("bottom"))?,
                diagonal: border_side_part(value("diagonal"))?,
            },
        })
    }

    #[getter]
    fn left(&self) -> Option<BorderSide> {
        border_side_getter(&self.patch.left)
    }
    #[getter]
    fn right(&self) -> Option<BorderSide> {
        border_side_getter(&self.patch.right)
    }
    #[getter]
    fn top(&self) -> Option<BorderSide> {
        border_side_getter(&self.patch.top)
    }
    #[getter]
    fn bottom(&self) -> Option<BorderSide> {
        border_side_getter(&self.patch.bottom)
    }
    #[getter]
    fn diagonal(&self) -> Option<BorderSide> {
        border_side_getter(&self.patch.diagonal)
    }
}

#[pymethods]
impl Alignment {
    #[new]
    #[pyo3(signature = (**kwargs))]
    fn new(kwargs: Option<&Bound<'_, PyDict>>) -> PyResult<Self> {
        validate_kwargs(
            kwargs,
            &[
                "horizontal",
                "vertical",
                "wrap",
                "shrink",
                "indent",
                "rotation",
            ],
        )?;
        let value =
            |name| style_value(kwargs.and_then(|kwargs| kwargs.get_item(name).ok().flatten()));
        Ok(Self {
            patch: AlignmentPatch {
                horizontal: optional_enum(
                    value("horizontal"),
                    "Alignment: horizontal",
                    HORIZONTAL_ALIGNMENTS,
                )?,
                vertical: optional_enum(
                    value("vertical"),
                    "Alignment: vertical",
                    VERTICAL_ALIGNMENTS,
                )?,
                wrap: optional_bool(value("wrap"))?,
                shrink: optional_bool(value("shrink"))?,
                indent: optional_unsigned(value("indent"), "Alignment: indent")?,
                rotation: optional_rotation(value("rotation"))?,
            },
        })
    }

    #[getter]
    fn horizontal(&self) -> Option<String> {
        self.patch.horizontal.clone().flatten()
    }
    #[getter]
    fn vertical(&self) -> Option<String> {
        self.patch.vertical.clone().flatten()
    }
    #[getter]
    fn wrap(&self) -> Option<bool> {
        self.patch.wrap.flatten()
    }
    #[getter]
    fn shrink(&self) -> Option<bool> {
        self.patch.shrink.flatten()
    }
    #[getter]
    fn indent(&self) -> Option<u32> {
        self.patch.indent.flatten()
    }
    #[getter]
    fn rotation(&self) -> Option<i16> {
        self.patch.rotation.flatten()
    }
}

impl Style {
    fn is_empty(&self) -> bool {
        matches!(self.patch, NumberFormatPatch::Unset)
            && matches!(self.font, FontStylePatch::Unset)
            && matches!(self.fill, FillStylePatch::Unset)
            && matches!(self.border, BorderStylePatch::Unset)
            && matches!(self.alignment, AlignmentStylePatch::Unset)
    }

    fn resolve_full(&self) -> StyleData {
        self.apply_to(default_style())
    }

    fn apply_to(&self, mut style: StyleData) -> StyleData {
        match &self.patch {
            NumberFormatPatch::Unset => {}
            NumberFormatPatch::Reset => style.number_format = default_style().number_format,
            NumberFormatPatch::Set(number_format) => style.number_format = number_format.clone(),
        }
        match &self.font {
            FontStylePatch::Unset => {}
            FontStylePatch::Reset => style.font = default_font(),
            FontStylePatch::Set(patch) => apply_font_patch(&mut style.font, patch),
        }
        match &self.fill {
            FillStylePatch::Unset => {}
            FillStylePatch::Reset => style.fill = default_fill(),
            FillStylePatch::Set(patch) => apply_fill_patch(&mut style.fill, patch),
        }
        match &self.border {
            BorderStylePatch::Unset => {}
            BorderStylePatch::Reset => style.border = default_border(),
            BorderStylePatch::Set(patch) => apply_border_patch(&mut style.border, patch),
        }
        match &self.alignment {
            AlignmentStylePatch::Unset => {}
            AlignmentStylePatch::Reset => style.alignment = default_alignment(),
            AlignmentStylePatch::Set(patch) => apply_alignment_patch(&mut style.alignment, patch),
        }
        style
    }

    fn from_full(data: &StyleData) -> Self {
        Self {
            patch: NumberFormatPatch::Set(data.number_format.clone()),
            font: FontStylePatch::Set(full_font_patch(&data.font)),
            fill: FillStylePatch::Set(full_fill_patch(&data.fill)),
            border: BorderStylePatch::Set(Box::new(full_border_patch(&data.border))),
            alignment: AlignmentStylePatch::Set(full_alignment_patch(&data.alignment)),
        }
    }
}

fn default_style() -> StyleData {
    StyleData {
        number_format: "General".to_owned(),
        font: default_font(),
        fill: default_fill(),
        border: default_border(),
        alignment: default_alignment(),
    }
}

fn default_font() -> FontData {
    FontData {
        name: "Calibri".to_owned(),
        size: 11.0,
        bold: false,
        italic: false,
        underline: None,
        strike: false,
        color: None,
        source_color: None,
    }
}

fn default_fill() -> FillData {
    FillData {
        pattern: None,
        color: None,
        source_color: None,
    }
}

fn default_border_side() -> BorderSideData {
    BorderSideData {
        style: None,
        color: None,
        source_color: None,
    }
}

fn default_border() -> BorderData {
    BorderData {
        left: default_border_side(),
        right: default_border_side(),
        top: default_border_side(),
        bottom: default_border_side(),
        diagonal: default_border_side(),
    }
}

fn default_alignment() -> AlignmentData {
    AlignmentData {
        horizontal: None,
        vertical: None,
        wrap: false,
        shrink: false,
        indent: 0,
        rotation: 0,
    }
}

fn style_with_number_format(style: StyleData, number_format: String) -> StyleData {
    StyleData {
        number_format,
        ..style
    }
}

const BORDER_STYLES: &[&str] = &[
    "hair",
    "dotted",
    "dashDotDot",
    "dashDot",
    "dashed",
    "thin",
    "mediumDashDotDot",
    "slantDashDot",
    "mediumDashDot",
    "mediumDashed",
    "medium",
    "thick",
    "double",
];
const HORIZONTAL_ALIGNMENTS: &[&str] = &[
    "general",
    "left",
    "center",
    "right",
    "fill",
    "justify",
    "centerContinuous",
    "distributed",
];
const VERTICAL_ALIGNMENTS: &[&str] = &["top", "center", "bottom", "justify", "distributed"];

fn optional_string(
    value: Option<Bound<'_, PyAny>>,
    name: &str,
    nonempty: bool,
) -> PyResult<Option<Option<String>>> {
    value
        .map(|value| {
            if value.is_none() {
                return Ok(None);
            }
            let value = value.extract::<String>()?;
            if nonempty && value.is_empty() {
                return Err(PyValueError::new_err(format!("{name} must not be empty")));
            }
            Ok(Some(value))
        })
        .transpose()
}

fn optional_number(
    value: Option<Bound<'_, PyAny>>,
    name: &str,
    positive: bool,
) -> PyResult<Option<Option<f64>>> {
    value
        .map(|value| {
            if value.is_none() {
                return Ok(None);
            }
            let value = value.extract::<f64>()?;
            if !value.is_finite() || (positive && value <= 0.0) {
                return Err(PyValueError::new_err(format!(
                    "{name} must be finite and positive"
                )));
            }
            Ok(Some(value))
        })
        .transpose()
}

fn optional_bool(value: Option<Bound<'_, PyAny>>) -> PyResult<Option<Option<bool>>> {
    value
        .map(|value| {
            if value.is_none() {
                Ok(None)
            } else {
                value.extract::<bool>().map(Some)
            }
        })
        .transpose()
}

fn optional_color(value: Option<Bound<'_, PyAny>>) -> PyResult<Option<Option<String>>> {
    value
        .map(|value| {
            if value.is_none() {
                Ok(None)
            } else {
                color_from_python(&value).map(Some)
            }
        })
        .transpose()
}

fn optional_enum(
    value: Option<Bound<'_, PyAny>>,
    name: &str,
    allowed: &[&str],
) -> PyResult<Option<Option<String>>> {
    let value = optional_string(value, name, false)?;
    if let Some(Some(value)) = &value {
        if !allowed.contains(&value.as_str()) {
            return Err(PyValueError::new_err(format!("{name} is invalid")));
        }
    }
    Ok(value)
}

fn optional_unsigned(value: Option<Bound<'_, PyAny>>, name: &str) -> PyResult<Option<Option<u32>>> {
    value
        .map(|value| {
            if value.is_none() {
                return Ok(None);
            }
            value
                .extract::<u32>()
                .map(Some)
                .map_err(|_| PyValueError::new_err(format!("{name} must be nonnegative")))
        })
        .transpose()
}

fn optional_rotation(value: Option<Bound<'_, PyAny>>) -> PyResult<Option<Option<i16>>> {
    value
        .map(|value| {
            if value.is_none() {
                return Ok(None);
            }
            let value = value.extract::<i16>()?;
            if !(-90..=90).contains(&value) && value != 255 {
                return Err(PyValueError::new_err("Alignment: rotation is invalid"));
            }
            Ok(Some(value))
        })
        .transpose()
}

fn normalize_color(value: &str) -> PyResult<String> {
    ooxml::normalize_color(value).map_err(PyValueError::new_err)
}

fn rgb_color(red: i32, green: i32, blue: i32) -> PyResult<String> {
    if !(0..=255).contains(&red) || !(0..=255).contains(&green) || !(0..=255).contains(&blue) {
        return Err(PyValueError::new_err(
            "Color: RGB channels must be in 0..255",
        ));
    }
    Ok(format!("#{red:02X}{green:02X}{blue:02X}"))
}

fn color_from_python(value: &Bound<'_, PyAny>) -> PyResult<String> {
    Ok(value.extract::<PyRef<'_, ColorValue>>()?.value.clone())
}

fn border_side_part(value: Option<Bound<'_, PyAny>>) -> PyResult<BorderSideStylePatch> {
    match value {
        None => Ok(BorderSideStylePatch::Unset),
        Some(value) if value.is_none() => Ok(BorderSideStylePatch::Reset),
        Some(value) => Ok(BorderSideStylePatch::Set(
            value.extract::<PyRef<'_, BorderSide>>()?.patch.clone(),
        )),
    }
}

fn border_side_getter(patch: &BorderSideStylePatch) -> Option<BorderSide> {
    match patch {
        BorderSideStylePatch::Unset => None,
        BorderSideStylePatch::Reset => Some(BorderSide {
            patch: full_border_side_patch(&default_border_side()),
        }),
        BorderSideStylePatch::Set(patch) => Some(BorderSide {
            patch: patch.clone(),
        }),
    }
}

fn full_font_patch(font: &FontData) -> FontPatch {
    FontPatch {
        name: Some(Some(font.name.clone())),
        size: Some(Some(font.size)),
        bold: Some(Some(font.bold)),
        italic: Some(Some(font.italic)),
        underline: Some(font.underline.clone()),
        strike: Some(Some(font.strike)),
        color: Some(font.color.clone()),
    }
}

fn apply_font_patch(font: &mut FontData, patch: &FontPatch) {
    if let Some(name) = &patch.name {
        font.name = name.clone().unwrap_or_else(|| default_font().name);
    }
    if let Some(size) = patch.size {
        font.size = size.unwrap_or_else(|| default_font().size);
    }
    if let Some(bold) = patch.bold {
        font.bold = bold.unwrap_or(false);
    }
    if let Some(italic) = patch.italic {
        font.italic = italic.unwrap_or(false);
    }
    if let Some(underline) = &patch.underline {
        font.underline = underline.clone();
    }
    if let Some(strike) = patch.strike {
        font.strike = strike.unwrap_or(false);
    }
    if let Some(color) = &patch.color {
        font.color = color.clone();
        font.source_color = None;
    }
}

fn full_fill_patch(fill: &FillData) -> FillPatch {
    FillPatch {
        pattern: Some(fill.pattern.clone()),
        color: Some(fill.color.clone()),
    }
}

fn apply_fill_patch(fill: &mut FillData, patch: &FillPatch) {
    if let Some(pattern) = &patch.pattern {
        fill.pattern = pattern.clone();
    }
    if let Some(color) = &patch.color {
        fill.color = color.clone();
        fill.source_color = None;
    }
}

fn full_border_side_patch(side: &BorderSideData) -> BorderSidePatch {
    BorderSidePatch {
        style: Some(side.style.clone()),
        color: Some(side.color.clone()),
    }
}

fn full_border_patch(border: &BorderData) -> BorderPatch {
    BorderPatch {
        left: BorderSideStylePatch::Set(full_border_side_patch(&border.left)),
        right: BorderSideStylePatch::Set(full_border_side_patch(&border.right)),
        top: BorderSideStylePatch::Set(full_border_side_patch(&border.top)),
        bottom: BorderSideStylePatch::Set(full_border_side_patch(&border.bottom)),
        diagonal: BorderSideStylePatch::Set(full_border_side_patch(&border.diagonal)),
    }
}

fn apply_border_side_patch(side: &mut BorderSideData, patch: &BorderSideStylePatch) {
    match patch {
        BorderSideStylePatch::Unset => {}
        BorderSideStylePatch::Reset => *side = default_border_side(),
        BorderSideStylePatch::Set(patch) => {
            if let Some(style) = &patch.style {
                side.style = style.clone();
            }
            if let Some(color) = &patch.color {
                side.color = color.clone();
                side.source_color = None;
            }
        }
    }
}

fn apply_border_patch(border: &mut BorderData, patch: &BorderPatch) {
    apply_border_side_patch(&mut border.left, &patch.left);
    apply_border_side_patch(&mut border.right, &patch.right);
    apply_border_side_patch(&mut border.top, &patch.top);
    apply_border_side_patch(&mut border.bottom, &patch.bottom);
    apply_border_side_patch(&mut border.diagonal, &patch.diagonal);
}

fn full_alignment_patch(alignment: &AlignmentData) -> AlignmentPatch {
    AlignmentPatch {
        horizontal: Some(alignment.horizontal.clone()),
        vertical: Some(alignment.vertical.clone()),
        wrap: Some(Some(alignment.wrap)),
        shrink: Some(Some(alignment.shrink)),
        indent: Some(Some(alignment.indent)),
        rotation: Some(Some(alignment.rotation)),
    }
}

fn apply_alignment_patch(alignment: &mut AlignmentData, patch: &AlignmentPatch) {
    if let Some(value) = &patch.horizontal {
        alignment.horizontal = value.clone();
    }
    if let Some(value) = &patch.vertical {
        alignment.vertical = value.clone();
    }
    if let Some(value) = patch.wrap {
        alignment.wrap = value.unwrap_or(false);
    }
    if let Some(value) = patch.shrink {
        alignment.shrink = value.unwrap_or(false);
    }
    if let Some(value) = patch.indent {
        alignment.indent = value.unwrap_or(0);
    }
    if let Some(value) = patch.rotation {
        alignment.rotation = value.unwrap_or(0);
    }
}

impl Workbook {
    fn to_xlsx_bytes(&self) -> Result<Vec<u8>, String> {
        let state = self.state.borrow();
        let opened = OpenedWorkbook {
            state: state.state.clone(),
            metadata: state.ooxml.clone(),
        };
        WorkbookService::new(OoxmlCodec, FileSystemStorage)
            .to_bytes(&opened)
            .map_err(|error| error.to_string())
    }

    fn save_to_path(&self, path: &Path) -> Result<(), String> {
        let state = self.state.borrow();
        let opened = OpenedWorkbook {
            state: state.state.clone(),
            metadata: state.ooxml.clone(),
        };
        WorkbookService::new(OoxmlCodec, FileSystemStorage)
            .save_path(path, &opened)
            .map_err(|error| error.to_string())
    }
}

impl WorkbookSession {
    fn ensure_writable(&self) -> PyResult<()> {
        domain::operations::ensure_writable(self.read_only)
            .map_err(|error| PyTypeError::new_err(error.to_string()))
    }

    fn validate_formula_group_change(
        &self,
        sheet: usize,
        first_row: usize,
        first_column: usize,
        last_row: usize,
        last_column: usize,
        clear: bool,
    ) -> PyResult<()> {
        domain::operations::validate_formula_group_change(
            &self.formula_groups,
            sheet,
            first_row,
            first_column,
            last_row,
            last_column,
            clear,
        )
        .map_err(|error| PyValueError::new_err(error.to_string()))
    }

    fn ensure_formula_groups(&mut self) -> PyResult<()> {
        let mut workbook = OpenedWorkbook {
            state: self.state.clone(),
            metadata: self.ooxml.clone(),
        };
        WorkbookService::new(OoxmlCodec, FileSystemStorage)
            .hydrate_formula_groups(&mut workbook)
            .map_err(|error| PyValueError::new_err(error.to_string()))?;
        self.state = workbook.state;
        self.ooxml = workbook.metadata;
        Ok(())
    }
}

fn warn_unsupported_artifacts(
    py: Python<'_>,
    has_unsupported_artifacts: bool,
    enabled: bool,
) -> PyResult<()> {
    if !enabled || !has_unsupported_artifacts {
        return Ok(());
    }
    PyModule::import(py, "warnings")?.getattr("warn")?.call1((
        "open_edit: unsupported OOXML artifacts may not round-trip",
        PyUserWarning::type_object(py),
    ))?;
    Ok(())
}

#[pymethods]
impl ReadWorkbook {
    fn worksheet(&self, name: String) -> PyResult<Worksheet> {
        let index = WorkbookService::<(), ()>::worksheet(&self.state.borrow().state, &name)
            .map_err(|error| PyValueError::new_err(error.to_string()))?;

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
        self.state.borrow().ensure_writable()?;
        let (row, column) = cell_position(&address)?;
        let mut state = self.state.borrow_mut();
        state.ensure_formula_groups()?;
        state.validate_formula_group_change(self.index, row, column, row, column, false)?;
        let style = state
            .named_styles
            .get(&name)
            .cloned()
            .ok_or_else(|| PyErr::new::<pyo3::exceptions::PyKeyError, _>(name))?;
        state.styles.insert((self.index, row, column), style);
        Ok(())
    }

    fn set_column_width(&self, column: String, width: f64) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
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
        self.state.borrow().ensure_writable()?;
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
        self.state.borrow().ensure_writable()?;
        if rows > 1_048_576 || columns > 16_384 {
            return Err(PyValueError::new_err(
                "freeze_panes: rows or columns exceed worksheet bounds",
            ));
        }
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

    #[pyo3(signature = (row, count=1, format_from="above".to_owned()))]
    fn insert_rows(&self, row: usize, count: usize, format_from: String) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        if row == 0 || count == 0 || row > 1_048_576 || count > 1_048_576 - row + 1 {
            return Err(PyValueError::new_err("insert_rows: invalid row or count"));
        }
        if format_from != "above" && format_from != "below" {
            return Err(PyValueError::new_err(
                "insert_rows: format_from must be above or below",
            ));
        }
        let mut state = self.state.borrow_mut();
        state.ensure_formula_groups()?;
        if state.requires_commit {
            return Err(PyValueError::new_err(
                "insert_rows: call workbook.commit() before a structural edit",
            ));
        }
        insert_rows(&mut state, self.index, row - 1, count, &format_from)
    }

    fn add_table(&self, range: String, spec: PyRef<'_, TableSpec>) -> PyResult<ExcelTable> {
        self.state.borrow().ensure_writable()?;
        let (first_row, first_column, last_row, last_column) = cell_range(&range)?;
        let spec = spec.clone();
        let mut state = self.state.borrow_mut();
        materialize_intersecting_write_blocks(
            &mut state,
            self.index,
            first_row,
            first_column,
            last_row,
            last_column,
        );
        let (first_row, last_row, headers) = if let Some(headers) = &spec.headers {
            if headers.len() != last_column - first_column + 1 {
                return Err(PyValueError::new_err(
                    "add_table: headers length must match range width",
                ));
            }
            (first_row, last_row + 1, headers.clone())
        } else if spec.header_first_row {
            let headers = (first_column..=last_column)
                .map(
                    |column| match state.values.get(&(self.index, first_row, column)) {
                        Some(CellValue::Text(value)) if !value.is_empty() => Ok(value.clone()),
                        _ => Err(PyValueError::new_err(
                            "add_table: header row must contain non-empty text",
                        )),
                    },
                )
                .collect::<PyResult<Vec<_>>>()?;
            (first_row, last_row, headers)
        } else {
            return Err(PyValueError::new_err(
                "add_table: specify headers or header_first_row=True",
            ));
        };
        let last_row = last_row + usize::from(spec.totals.is_some());
        let table = prepare_table(
            &state,
            TableData {
                sheet: self.index,
                first_row,
                first_column,
                last_row,
                last_column,
                headers,
                name: spec.name.clone().unwrap_or_default(),
                style: spec.style.clone(),
                totals: spec.totals.clone(),
                column_formats: spec.column_formats.clone(),
                sort_by: spec.sort_by.clone(),
            },
        )?;
        if let Some(headers) = &spec.headers {
            materialize_intersecting_write_blocks(
                &mut state, self.index, first_row, 0, 1_048_575, 16_383,
            );
            insert_rows(&mut state, self.index, first_row, 1, "above")?;
            for (column, header) in headers.iter().enumerate() {
                let position = (self.index, first_row, first_column + column);
                let value = CellValue::Text(header.clone());
                write_cell_value(&mut state, position, value);
            }
        }
        sort_table_rows(&mut state, &table)?;
        apply_table_column_formats(&mut state, &table, &table);
        let index = state.tables.len();
        state.tables.push(table);
        Ok(ExcelTable {
            index,
            state: Rc::clone(&self.state),
        })
    }

    fn tables(&self) -> Vec<ExcelTable> {
        self.state
            .borrow()
            .tables
            .iter()
            .enumerate()
            .filter(|(_, table)| table.sheet == self.index)
            .map(|(index, _)| ExcelTable {
                index,
                state: Rc::clone(&self.state),
            })
            .collect()
    }

    fn table(&self, name: String) -> PyResult<ExcelTable> {
        let index = self
            .state
            .borrow()
            .tables
            .iter()
            .position(|table| table.sheet == self.index && table.name.eq_ignore_ascii_case(&name))
            .ok_or_else(|| PyValueError::new_err(format!("table: table not found: {name}")))?;
        Ok(ExcelTable {
            index,
            state: Rc::clone(&self.state),
        })
    }

    fn merge(&self, range: String) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        let (first_row, first_column, last_row, last_column) = cell_range(&range)?;
        let merge = Merge {
            sheet: self.index,
            first_row,
            first_column,
            last_row,
            last_column,
        };
        let mut state = self.state.borrow_mut();
        materialize_intersecting_write_blocks(
            &mut state,
            self.index,
            first_row,
            first_column,
            last_row,
            last_column,
        );
        let removed = domain::operations::merge(&mut state.state, merge)
            .map_err(|error| PyValueError::new_err(error.to_string()))?;
        for position in removed {
            state.ooxml.source_style_ids.remove(&position);
        }
        Ok(())
    }

    fn unmerge(&self, range: String) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        let (first_row, first_column, last_row, last_column) = cell_range(&range)?;
        let mut state = self.state.borrow_mut();
        materialize_intersecting_write_blocks(
            &mut state,
            self.index,
            first_row,
            first_column,
            last_row,
            last_column,
        );
        domain::operations::unmerge(
            &mut state.state,
            self.index,
            first_row,
            first_column,
            last_row,
            last_column,
        )
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
        Ok(())
    }

    fn clear(&self) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        let mut state = self.state.borrow_mut();
        materialize_intersecting_write_blocks(&mut state, self.index, 0, 0, 1_048_575, 16_383);
        state.ensure_formula_groups()?;
        let cleared_tables = state
            .tables
            .iter()
            .filter(|table| table.sheet == self.index)
            .map(|table| table.name.clone())
            .collect::<HashSet<_>>();
        if state.ooxml.pivots.iter().any(|pivot| {
            pivot.output_sheet != self.index
                && pivot
                    .source_table
                    .as_deref()
                    .is_some_and(|table| cleared_tables.contains(table))
        }) {
            return Err(PyValueError::new_err(
                "Worksheet.clear: cannot clear a Pivot source Table on another sheet",
            ));
        }
        domain::operations::clear_worksheet(&mut state.state, self.index)
            .map_err(|error| PyValueError::new_err(error.to_string()))?;
        state
            .ooxml
            .patches
            .retain(|(sheet, _, _), _| *sheet != self.index);
        state
            .ooxml
            .source_style_ids
            .retain(|(sheet, _, _), _| *sheet != self.index);
        state
            .ooxml
            .clears
            .retain(|(sheet, _, _)| *sheet != self.index);
        state
            .ooxml
            .pivots
            .retain(|pivot| pivot.output_sheet != self.index);
        state.pivot_sources = state
            .ooxml
            .pivots
            .iter()
            .filter_map(|pivot| pivot.source_table.clone())
            .collect();
        state
            .formula_groups
            .retain(|group| group.sheet != self.index);
        state.ooxml.clear_sheets.insert(self.index);
        Ok(())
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
        self.state.borrow().ensure_writable()?;
        self.range(address)?.fill(value)
    }

    fn cell(&self, address: String) -> PyResult<Cell> {
        let (row, column) = cell_position(&address)?;
        let mut state = self.state.borrow_mut();
        materialize_intersecting_write_blocks(&mut state, self.index, row, column, row, column);
        let value = state.values.get(&(self.index, row, column)).cloned();
        let style = state
            .styles
            .get(&(self.index, row, column))
            .cloned()
            .or_else(|| state.source_styles.get(&(self.index, row, column)).cloned())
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
                value: link.url.clone(),
                number: None,
                boolean: None,
                date: None,
                datetime: None,
                formula: None,
                link: Some(LinkValue { data: link }),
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
        self.state.borrow().ensure_writable()?;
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
        let defaults = self.state.borrow().defaults.clone();
        let formula = if alias == "formula" {
            value
                .extract::<PyRef<'_, FormulaValue>>()
                .ok()
                .map(|formula| formula.clone())
        } else {
            None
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
            "datetime" => CellValue::DateTime(datetime_from_python_in_timezone(
                &value,
                &defaults.timezone,
            )?),
            "time" if value.is_none() => CellValue::Blank,
            "time" => CellValue::Number(time_from_python(&value)?),
            "formula" if value.is_none() => CellValue::Blank,
            "formula" => {
                if let Some(formula) = &formula {
                    CellValue::Formula(formula.expression.clone())
                } else {
                    CellValue::Formula(value.extract::<String>()?)
                }
            }
            "link" if value.is_none() => CellValue::Blank,
            "link" => CellValue::Link(link_from_python(&value)?),
            "error" if value.is_none() => CellValue::Blank,
            "error" => CellValue::Error(error_from_python(&value)?),
            _ => return Err(PyTypeError::new_err("write: unknown semantic alias")),
        };
        let mut state = self.state.borrow_mut();
        materialize_intersecting_write_blocks(&mut state, self.index, row, column, row, column);
        let position = (self.index, row, column);
        prepare_write_range(&mut state, self.index, row, column, row, column)?;
        let existing_style = state
            .styles
            .get(&position)
            .cloned()
            .or_else(|| state.source_styles.get(&position).cloned())
            .unwrap_or_else(default_style);
        let format = style.or_else(|| match alias.as_str() {
            "number"
                if !state.styles.contains_key(&position)
                    && !state.source_styles.contains_key(&position) =>
            {
                Some(style_with_number_format(
                    existing_style.clone(),
                    defaults.number,
                ))
            }
            "number" => None,
            "money" => Some(style_with_number_format(
                existing_style.clone(),
                defaults.money,
            )),
            "percent" => Some(style_with_number_format(
                existing_style.clone(),
                defaults.percent,
            )),
            "date" => Some(style_with_number_format(
                existing_style.clone(),
                defaults.date,
            )),
            "datetime" => Some(style_with_number_format(
                existing_style.clone(),
                defaults.datetime,
            )),
            "time" => Some(style_with_number_format(existing_style, defaults.time)),
            _ => None,
        });
        if let Some(style) = format {
            state.styles.insert(position, style);
        }
        write_cell_value(&mut state, position, value);
        if let Some(formula) = formula {
            match formula.cached_value {
                Some(cache) => {
                    state.formula_caches.insert(position, cache);
                }
                None => {
                    state.formula_cache_absent.insert(position);
                }
            }
        }
        state.requires_commit = true;
        Ok(())
    }

    fn write_row(&self, address: String, values: &Bound<'_, PyAny>) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        let (row, column) = cell_position(&address)?;
        let timezone = self.state.borrow().defaults.timezone.clone();
        let (values, formula_caches) = batch_cell_values(values, &timezone)?;
        write_batch(
            self.index,
            &self.state,
            row,
            column,
            vec![values],
            vec![formula_caches],
        )
    }

    fn write_column(&self, address: String, values: &Bound<'_, PyAny>) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        let (row, column) = cell_position(&address)?;
        let timezone = self.state.borrow().defaults.timezone.clone();
        let (values, formula_caches) = batch_cell_values(values, &timezone)?;
        write_batch(
            self.index,
            &self.state,
            row,
            column,
            values.into_iter().map(|value| vec![value]).collect(),
            formula_caches
                .into_iter()
                .map(|cache| vec![cache])
                .collect(),
        )
    }

    #[pyo3(signature = (address, values, table=None))]
    fn write_matrix(
        &self,
        address: String,
        values: &Bound<'_, PyAny>,
        table: Option<PyRef<'_, TableSpec>>,
    ) -> PyResult<Option<ExcelTable>> {
        self.state.borrow().ensure_writable()?;
        let (row, column) = cell_position(&address)?;
        let timezone = self.state.borrow().defaults.timezone.clone();
        let (rows, formula_caches) = if let Some(rows) = buffer_matrix(values)? {
            let formula_caches = empty_formula_caches(&rows);
            (rows, formula_caches)
        } else {
            values
                .try_iter()?
                .map(|value| batch_cell_values(&value?, &timezone))
                .collect::<PyResult<Vec<_>>>()?
                .into_iter()
                .unzip()
        };
        if rows.windows(2).any(|pair| pair[0].len() != pair[1].len()) {
            return Err(PyValueError::new_err(
                "write_matrix: matrix must be rectangular",
            ));
        }
        let Some(spec) = table else {
            write_batch(self.index, &self.state, row, column, rows, formula_caches)?;
            return Ok(None);
        };
        let spec = spec.clone();
        if rows.is_empty() || rows[0].is_empty() {
            return Err(PyValueError::new_err(
                "write_matrix: table data must not be empty",
            ));
        }
        let width = rows[0].len();
        let (headers, data_row, table_last_row) = if let Some(headers) = &spec.headers {
            if headers.len() != width {
                return Err(PyValueError::new_err(
                    "write_matrix: headers length must match data width",
                ));
            }
            (headers.clone(), row + 1, row + rows.len())
        } else if spec.header_first_row {
            let headers = rows[0]
                .iter()
                .map(|value| match value {
                    CellValue::Text(value) if !value.is_empty() => Ok(value.clone()),
                    _ => Err(PyValueError::new_err(
                        "write_matrix: header row must contain non-empty text",
                    )),
                })
                .collect::<PyResult<Vec<_>>>()?;
            (headers, row, row + rows.len() - 1)
        } else {
            return Err(PyValueError::new_err(
                "write_matrix: table requires headers or header_first_row=True",
            ));
        };
        let mut state = self.state.borrow_mut();
        let table = prepare_table(
            &state,
            TableData {
                sheet: self.index,
                first_row: row,
                first_column: column,
                last_row: table_last_row + usize::from(spec.totals.is_some()),
                last_column: column + width - 1,
                headers: headers.clone(),
                name: spec.name.clone().unwrap_or_default(),
                style: spec.style.clone(),
                totals: spec.totals.clone(),
                column_formats: spec.column_formats.clone(),
                sort_by: spec.sort_by.clone(),
            },
        )?;
        if spec.headers.is_some() {
            for (offset, header) in headers.iter().enumerate() {
                let position = (self.index, row, column + offset);
                let value = CellValue::Text(header.clone());
                write_cell_value(&mut state, position, value);
            }
        }
        drop(state);
        write_batch(
            self.index,
            &self.state,
            data_row,
            column,
            rows,
            formula_caches,
        )?;
        let mut state = self.state.borrow_mut();
        materialize_intersecting_write_blocks(
            &mut state,
            self.index,
            row,
            column,
            table_last_row,
            column + width - 1,
        );
        sort_table_rows(&mut state, &table)?;
        apply_table_column_formats(&mut state, &table, &table);
        let index = state.tables.len();
        state.tables.push(table);
        Ok(Some(ExcelTable {
            index,
            state: Rc::clone(&self.state),
        }))
    }

    #[pyo3(signature = (address, values, table=None))]
    fn write_dataframe(
        &self,
        address: String,
        values: &Bound<'_, PyAny>,
        table: Option<PyRef<'_, TableSpec>>,
    ) -> PyResult<Option<ExcelTable>> {
        self.state.borrow().ensure_writable()?;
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
        let dataframe = if module == "pandas" || module.starts_with("pandas.") {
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
        let mut rows = arrow_table_values(dataframe.extract::<PyTable>()?)?;
        let Some(spec) = table else {
            let formula_caches = empty_formula_caches(&rows);
            write_batch(self.index, &self.state, row, column, rows, formula_caches)?;
            return Ok(None);
        };
        let spec = spec.clone();
        let width = rows[0].len();
        let headers = if let Some(headers) = &spec.headers {
            if headers.len() != width {
                return Err(PyValueError::new_err(
                    "write_dataframe: headers length must match dataframe width",
                ));
            }
            rows[0] = headers.iter().cloned().map(CellValue::Text).collect();
            headers.clone()
        } else if spec.header_first_row {
            rows[0]
                .iter()
                .map(|value| match value {
                    CellValue::Text(value) if !value.is_empty() => Ok(value.clone()),
                    _ => Err(PyValueError::new_err(
                        "write_dataframe: header row must contain non-empty text",
                    )),
                })
                .collect::<PyResult<Vec<_>>>()?
        } else {
            return Err(PyValueError::new_err(
                "write_dataframe: table requires headers or header_first_row=True",
            ));
        };
        let state = self.state.borrow_mut();
        let table = prepare_table(
            &state,
            TableData {
                sheet: self.index,
                first_row: row,
                first_column: column,
                last_row: row + rows.len() - 1 + usize::from(spec.totals.is_some()),
                last_column: column + width - 1,
                headers,
                name: spec.name.clone().unwrap_or_default(),
                style: spec.style.clone(),
                totals: spec.totals.clone(),
                column_formats: spec.column_formats.clone(),
                sort_by: spec.sort_by.clone(),
            },
        )?;
        drop(state);
        let last_row = row + rows.len() - 1;
        let formula_caches = empty_formula_caches(&rows);
        write_batch(self.index, &self.state, row, column, rows, formula_caches)?;
        let mut state = self.state.borrow_mut();
        materialize_intersecting_write_blocks(
            &mut state,
            self.index,
            row,
            column,
            last_row,
            column + width - 1,
        );
        sort_table_rows(&mut state, &table)?;
        apply_table_column_formats(&mut state, &table, &table);
        let index = state.tables.len();
        state.tables.push(table);
        Ok(Some(ExcelTable {
            index,
            state: Rc::clone(&self.state),
        }))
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
        .and_then(|rows| {
            rows.try_iter()?
                .map(|row| batch_cell_values(&row?, "UTC").map(|(values, _)| values))
                .collect()
        })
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

fn batch_cell_values(
    values: &Bound<'_, PyAny>,
    timezone: &str,
) -> PyResult<(Vec<CellValue>, Vec<FormulaCache>)> {
    Ok(values
        .try_iter()?
        .map(|value| batch_cell_value_from_python(&value?, timezone))
        .collect::<PyResult<Vec<_>>>()?
        .into_iter()
        .unzip())
}

fn batch_cell_value_from_python(
    value: &Bound<'_, PyAny>,
    timezone: &str,
) -> PyResult<(CellValue, FormulaCache)> {
    if let Ok(value) = value.extract::<PyRef<'_, FormulaValue>>() {
        return Ok((
            CellValue::Formula(value.expression.clone()),
            Some(value.cached_value.clone()),
        ));
    }
    Ok((cell_value_from_python(value, timezone)?, None))
}

fn cell_value_from_python(value: &Bound<'_, PyAny>, timezone: &str) -> PyResult<CellValue> {
    if value.is_none() {
        return Ok(CellValue::Blank);
    }
    if value.is_instance_of::<PyBool>() {
        return Ok(CellValue::Boolean(value.extract()?));
    }
    if let Ok(value) = value.extract::<PyRef<'_, LinkValue>>() {
        return Ok(CellValue::Link(value.data.clone()));
    }
    if let Ok(value) = error_from_python(value) {
        return Ok(CellValue::Error(value));
    }
    if let Ok(value) = datetime_from_python_in_timezone(value, timezone) {
        return Ok(CellValue::DateTime(value));
    }
    if let Ok(value) = date_from_python(value) {
        return Ok(CellValue::Date(value));
    }
    if let Ok(value) = value.extract::<String>() {
        return Ok(CellValue::Text(value));
    }
    if let Ok(value) = number_from_python(value) {
        return Ok(CellValue::Number(value));
    }
    Err(PyTypeError::new_err("write: unsupported batch value"))
}

fn empty_formula_caches(rows: &[Vec<CellValue>]) -> FormulaCacheRows {
    rows.iter().map(|row| vec![None; row.len()]).collect()
}

fn insert_rows(
    state: &mut WorkbookSession,
    sheet: usize,
    row: usize,
    count: usize,
    format_from: &str,
) -> PyResult<()> {
    let exceeds_bounds = |value_row: usize| value_row >= 1_048_576 - count;
    if state
        .ooxml
        .patches
        .keys()
        .any(|(patch_sheet, patch_row, _)| {
            *patch_sheet == sheet && *patch_row >= row && exceeds_bounds(*patch_row)
        })
        || state
            .ooxml
            .clears
            .iter()
            .any(|(clear_sheet, clear_row, _)| {
                *clear_sheet == sheet && *clear_row >= row && exceeds_bounds(*clear_row)
            })
    {
        return Err(PyValueError::new_err(
            "insert_rows: insertion exceeds worksheet bounds",
        ));
    }
    if state.ooxml.pivots.iter().any(|pivot| {
        pivot
            .source_range
            .is_some_and(|(source_sheet, first_row, _, last_row, _)| {
                source_sheet == sheet && first_row < row && row <= last_row
            })
            || (pivot.output_sheet == sheet
                && pivot.output_range.0 < row
                && row <= pivot.output_range.2)
    }) {
        return Err(PyValueError::new_err(
            "insert_rows: range intersects a Pivot source or output",
        ));
    }
    let target_sheet = state.worksheets[sheet].clone();
    let mut patches = HashMap::new();
    for (&position, value) in &state.ooxml.patches {
        let value = match value {
            CellValue::Formula(formula) => CellValue::Formula(
                shift_formula_rows(
                    formula,
                    &state.worksheets[position.0],
                    &target_sheet,
                    row,
                    count,
                    &state.worksheets,
                )
                .map_err(PyValueError::new_err)?,
            ),
            value => value.clone(),
        };
        let (patch_sheet, patch_row, column) = position;
        let patch_row = if patch_sheet == sheet && patch_row >= row {
            patch_row + count
        } else {
            patch_row
        };
        patches.insert((patch_sheet, patch_row, column), value);
    }
    let clears = state
        .ooxml
        .clears
        .iter()
        .map(|&(clear_sheet, clear_row, column)| {
            (
                clear_sheet,
                if clear_sheet == sheet && clear_row >= row {
                    clear_row + count
                } else {
                    clear_row
                },
                column,
            )
        })
        .collect();
    let moved_tables =
        domain::operations::insert_rows(&mut state.state, sheet, row, count, format_from)
            .map_err(|error| PyValueError::new_err(error.to_string()))?;
    for key in moved_tables {
        state.ooxml.tables.entry(key).or_default().dirty = true;
    }
    state.ooxml.patches = patches;
    state.ooxml.clears = clears;
    state.ooxml.row_insertions.push((sheet, row, count));
    state.requires_commit = true;
    Ok(())
}

fn prepare_table(state: &WorkbookSession, mut table: TableData) -> PyResult<TableData> {
    if table.headers.iter().collect::<HashSet<_>>().len() != table.headers.len() {
        return Err(PyValueError::new_err("add_table: headers must be unique"));
    }
    if table.totals.as_ref().is_some_and(|totals| {
        totals.keys().any(|header| !table.headers.contains(header))
            || totals
                .values()
                .any(|total| !matches!(total.as_str(), "sum" | "average" | "count" | "min" | "max"))
    }) {
        return Err(PyValueError::new_err(
            "add_table: totals must name columns and use a supported function",
        ));
    }
    if table
        .column_formats
        .iter()
        .any(|(header, format)| !table.headers.contains(header) || format.is_empty())
    {
        return Err(PyValueError::new_err(
            "add_table: column_formats must name columns with non-empty formats",
        ));
    }
    if table
        .style
        .as_deref()
        .is_some_and(|style| !is_builtin_table_style(style))
    {
        return Err(PyValueError::new_err(
            "add_table: style must be a built-in Excel Table style",
        ));
    }
    if table.name.is_empty() {
        table.name = format!("Table{}", state.tables.len() + 1);
    }
    if !table
        .name
        .bytes()
        .all(|byte| byte.is_ascii_alphanumeric() || byte == b'_')
        || table
            .name
            .bytes()
            .next()
            .is_some_and(|byte| byte.is_ascii_digit())
        || state
            .tables
            .iter()
            .any(|existing| existing.name.eq_ignore_ascii_case(&table.name))
    {
        return Err(PyValueError::new_err(
            "add_table: invalid or duplicate table name",
        ));
    }
    if state.merges.iter().any(|merge| {
        merge.sheet == table.sheet
            && merge.first_row <= table.last_row
            && table.first_row <= merge.last_row
            && merge.first_column <= table.last_column
            && table.first_column <= merge.last_column
    }) || state.tables.iter().any(|existing| {
        existing.sheet == table.sheet
            && existing.first_row <= table.last_row
            && table.first_row <= existing.last_row
            && existing.first_column <= table.last_column
            && table.first_column <= existing.last_column
    }) {
        return Err(PyValueError::new_err(
            "add_table: range intersects a merge or table",
        ));
    }
    Ok(table)
}

fn is_builtin_table_style(style: &str) -> bool {
    let suffix = style
        .bytes()
        .position(|byte| byte.is_ascii_digit())
        .unwrap_or(style.len());
    let (family, number) = style.split_at(suffix);
    if family.is_empty() || number.is_empty() {
        return false;
    }
    let Ok(number) = number.parse::<usize>() else {
        return false;
    };
    match family {
        "TableStyleLight" => (1..=21).contains(&number),
        "TableStyleMedium" => (1..=28).contains(&number),
        "TableStyleDark" => (1..=11).contains(&number),
        _ => false,
    }
}

fn apply_table_column_formats(
    state: &mut WorkbookSession,
    current: &TableData,
    updated: &TableData,
) {
    for (offset, header) in current.headers.iter().enumerate() {
        if current.column_formats.contains_key(header)
            && !updated.column_formats.contains_key(header)
        {
            for row in current.first_row + 1..=current.last_row {
                let position = (current.sheet, row, current.first_column + offset);
                let number_format = state.source_styles.get(&position).map_or_else(
                    || default_style().number_format,
                    |style| style.number_format.clone(),
                );
                let style = state
                    .styles
                    .get(&position)
                    .cloned()
                    .or_else(|| state.source_styles.get(&position).cloned())
                    .unwrap_or_else(default_style);
                state
                    .styles
                    .insert(position, style_with_number_format(style, number_format));
            }
        }
    }
    for (offset, header) in updated.headers.iter().enumerate() {
        let Some(format) = updated.column_formats.get(header) else {
            continue;
        };
        for row in updated.first_row + 1..=updated.last_row {
            let position = (updated.sheet, row, updated.first_column + offset);
            let style = state
                .styles
                .get(&position)
                .cloned()
                .or_else(|| state.source_styles.get(&position).cloned())
                .unwrap_or_else(default_style);
            state
                .styles
                .insert(position, style_with_number_format(style, format.clone()));
        }
    }
}

#[derive(Clone)]
enum SortValue {
    Blank,
    Text(String),
    Number(f64),
    Boolean(bool),
    Date((i32, u8, u8)),
    DateTime((i32, u8, u8, u8, u8, u8, u32)),
}

fn table_sort_value(value: Option<&CellValue>) -> PyResult<SortValue> {
    Ok(match value {
        None | Some(CellValue::Blank) => SortValue::Blank,
        Some(CellValue::Text(value)) => SortValue::Text(value.clone()),
        Some(CellValue::Number(value)) => SortValue::Number(*value),
        Some(CellValue::Boolean(value)) => SortValue::Boolean(*value),
        Some(CellValue::Date(value)) => SortValue::Date((value.year, value.month, value.day)),
        Some(CellValue::DateTime(value)) => SortValue::DateTime((
            value.date.year,
            value.date.month,
            value.date.day,
            value.hour,
            value.minute,
            value.second,
            value.microsecond,
        )),
        Some(CellValue::Formula(_) | CellValue::Error(_) | CellValue::Link(_)) => {
            return Err(PyValueError::new_err(
                "ExcelTable.apply_spec: Formula, Error, and Link cannot be sort keys",
            ));
        }
    })
}

fn compare_table_sort_values(left: &SortValue, right: &SortValue) -> PyResult<CmpOrdering> {
    Ok(match (left, right) {
        (SortValue::Blank, SortValue::Blank) => CmpOrdering::Equal,
        (SortValue::Blank, _) => CmpOrdering::Greater,
        (_, SortValue::Blank) => CmpOrdering::Less,
        (SortValue::Text(left), SortValue::Text(right)) => left.cmp(right),
        (SortValue::Number(left), SortValue::Number(right)) => left.total_cmp(right),
        (SortValue::Boolean(left), SortValue::Boolean(right)) => left.cmp(right),
        (SortValue::Date(left), SortValue::Date(right)) => left.cmp(right),
        (SortValue::DateTime(left), SortValue::DateTime(right)) => left.cmp(right),
        _ => {
            return Err(PyValueError::new_err(
                "ExcelTable.apply_spec: sort key values must have one type",
            ));
        }
    })
}

fn sort_table_rows(state: &mut WorkbookSession, table: &TableData) -> PyResult<()> {
    if table.sort_by.is_empty() {
        return Ok(());
    }
    let sort_keys = table
        .sort_by
        .iter()
        .map(|key| match &key.column {
            SortColumn::Header(header) => table
                .headers
                .iter()
                .position(|candidate| candidate == header)
                .map(|column| (table.first_column + column, key.descending))
                .ok_or_else(|| PyValueError::new_err("ExcelTable.apply_spec: unknown sort column")),
            SortColumn::Index(index) => index
                .checked_sub(1)
                .filter(|index| *index < table.headers.len())
                .map(|index| (table.first_column + index, key.descending))
                .ok_or_else(|| {
                    PyValueError::new_err("ExcelTable.apply_spec: sort index is out of bounds")
                }),
        })
        .collect::<PyResult<Vec<_>>>()?;
    let mut rows = (table.first_row + 1..=table_body_last_row(table))
        .map(|row| {
            let keys = sort_keys
                .iter()
                .map(|(column, _)| table_sort_value(state.values.get(&(table.sheet, row, *column))))
                .collect::<PyResult<Vec<_>>>()?;
            Ok((row, keys))
        })
        .collect::<PyResult<Vec<_>>>()?;
    for index in 1..rows.len() {
        let mut current = index;
        while current > 0 {
            let mut order = CmpOrdering::Equal;
            for ((left, right), (_, descending)) in rows[current]
                .1
                .iter()
                .zip(&rows[current - 1].1)
                .zip(&sort_keys)
            {
                order = compare_table_sort_values(left, right)?;
                if order != CmpOrdering::Equal {
                    if *descending
                        && !matches!(left, SortValue::Blank)
                        && !matches!(right, SortValue::Blank)
                    {
                        order = order.reverse();
                    }
                    break;
                }
            }
            if order != CmpOrdering::Less {
                break;
            }
            rows.swap(current - 1, current);
            current -= 1;
        }
    }
    for column in table.first_column..=table.last_column {
        let values = rows
            .iter()
            .map(|(row, _)| state.values.remove(&(table.sheet, *row, column)))
            .collect::<Vec<_>>();
        let styles = rows
            .iter()
            .map(|(row, _)| state.styles.remove(&(table.sheet, *row, column)))
            .collect::<Vec<_>>();
        let patches = rows
            .iter()
            .map(|(row, _)| state.ooxml.patches.remove(&(table.sheet, *row, column)))
            .collect::<Vec<_>>();
        let formula_caches = rows
            .iter()
            .map(|(row, _)| state.formula_caches.remove(&(table.sheet, *row, column)))
            .collect::<Vec<_>>();
        let formula_cache_absent = rows
            .iter()
            .map(|(row, _)| {
                state
                    .formula_cache_absent
                    .remove(&(table.sheet, *row, column))
            })
            .collect::<Vec<_>>();
        let clears = rows
            .iter()
            .map(|(row, _)| state.ooxml.clears.remove(&(table.sheet, *row, column)))
            .collect::<Vec<_>>();
        for (index, _) in rows.iter().enumerate() {
            let position = (table.sheet, table.first_row + 1 + index, column);
            if let Some(value) = values[index].clone() {
                state.values.insert(position, value);
            }
            if let Some(style) = styles[index].clone() {
                state.styles.insert(position, style);
            }
            if let Some(value) = patches[index].clone() {
                state.ooxml.patches.insert(position, value);
            }
            if let Some(value) = formula_caches[index].clone() {
                state.formula_caches.insert(position, value);
            }
            if formula_cache_absent[index] {
                state.formula_cache_absent.insert(position);
            }
            if clears[index] {
                state.ooxml.clears.insert(position);
            }
        }
    }
    Ok(())
}

fn shift_formula_rows(
    formula: &str,
    formula_sheet: &str,
    target_sheet: &str,
    inserted_row: usize,
    count: usize,
    worksheets: &[String],
) -> Result<String, String> {
    domain::formulas::shift_rows(
        formula,
        formula_sheet,
        target_sheet,
        inserted_row,
        count,
        worksheets,
    )
    .map_err(|error| error.to_string())
}

fn worksheet_prefix<'a>(formula: &'a str, worksheets: &'a [String]) -> Option<(&'a str, &'a str)> {
    worksheets.iter().find_map(|worksheet| {
        let quoted = format!("'{}'!", worksheet.replace('\'', "''"));
        let plain = format!("{worksheet}!");
        formula
            .get(..quoted.len())
            .filter(|prefix| prefix.eq_ignore_ascii_case(&quoted))
            .map(|_| (&formula[..quoted.len()], worksheet.as_str()))
            .or_else(|| {
                formula
                    .get(..plain.len())
                    .filter(|prefix| prefix.eq_ignore_ascii_case(&plain))
                    .map(|_| (&formula[..plain.len()], worksheet.as_str()))
            })
    })
}

fn a1_reference(bytes: &[u8], start: usize) -> Option<(usize, usize, usize)> {
    if start > 0 && (bytes[start - 1].is_ascii_alphanumeric() || bytes[start - 1] == b'_') {
        return None;
    }
    let mut index = start;
    if bytes.get(index) == Some(&b'$') {
        index += 1;
    }
    let column_start = index;
    while bytes.get(index).is_some_and(u8::is_ascii_alphabetic) {
        index += 1;
    }
    let column_end = index;
    if column_end == column_start || column_end - column_start > 3 {
        return None;
    }
    let column = bytes[column_start..column_end]
        .iter()
        .fold(0usize, |column, byte| {
            column * 26 + usize::from(byte.to_ascii_uppercase() - b'A' + 1)
        });
    if column > 16_384 {
        return None;
    }
    if bytes.get(index) == Some(&b'$') {
        index += 1;
    }
    let row_start = index;
    while bytes.get(index).is_some_and(u8::is_ascii_digit) {
        index += 1;
    }
    if row_start == index
        || bytes.get(index) == Some(&b'(')
        || bytes
            .get(index)
            .is_some_and(|byte| byte.is_ascii_alphanumeric() || *byte == b'_')
    {
        return None;
    }
    Some((index, row_start, index))
}

fn write_batch(
    sheet: usize,
    state: &Rc<RefCell<WorkbookSession>>,
    first_row: usize,
    first_column: usize,
    rows: Vec<Vec<CellValue>>,
    formula_caches: FormulaCacheRows,
) -> PyResult<()> {
    let last_row = first_row + rows.len().saturating_sub(1);
    let width = rows.first().map_or(0, Vec::len);
    let last_column = first_column + width.saturating_sub(1);
    let mut state = state.borrow_mut();
    state.ensure_writable()?;
    materialize_intersecting_write_blocks(
        &mut state,
        sheet,
        first_row,
        first_column,
        last_row,
        last_column,
    );
    prepare_write_range(
        &mut state,
        sheet,
        first_row,
        first_column,
        last_row,
        last_column,
    )?;
    state.operation_log.write_blocks.push(WriteBlock::Cells {
        sheet,
        first_row,
        first_column,
        rows,
        formula_caches,
    });
    state.requires_commit = true;
    Ok(())
}

fn materialize_write_blocks(state: &mut WorkbookSession) {
    for block in std::mem::take(&mut state.operation_log.write_blocks) {
        materialize_write_block(state, block);
    }
    materialize_style_blocks(state);
}

fn materialize_intersecting_write_blocks(
    state: &mut WorkbookSession,
    sheet: usize,
    first_row: usize,
    first_column: usize,
    last_row: usize,
    last_column: usize,
) {
    let blocks = std::mem::take(&mut state.operation_log.write_blocks);
    for block in blocks {
        let (block_sheet, block_first_row, block_first_column, block_last_row, block_last_column) =
            write_block_bounds(&block);
        if block_sheet == sheet
            && block_first_row <= last_row
            && first_row <= block_last_row
            && block_first_column <= last_column
            && first_column <= block_last_column
        {
            materialize_write_block(state, block);
        } else {
            state.operation_log.write_blocks.push(block);
        }
    }
    materialize_intersecting_style_blocks(
        state,
        sheet,
        first_row,
        first_column,
        last_row,
        last_column,
    );
}

fn write_block_bounds(block: &WriteBlock) -> (usize, usize, usize, usize, usize) {
    domain::operations::write_block_bounds(block)
}

fn materialize_write_block(state: &mut WorkbookSession, block: WriteBlock) {
    for (position, value, cache) in domain::operations::materialize_write_block(block) {
        write_cell_value(state, position, value);
        match cache {
            Some(Some(cache)) => {
                state.formula_caches.insert(position, cache);
            }
            Some(None) => {
                state.formula_cache_absent.insert(position);
            }
            None => {}
        }
    }
}

fn materialize_style_blocks(state: &mut WorkbookSession) {
    for block in std::mem::take(&mut state.operation_log.style_blocks) {
        materialize_style_block(state, block);
    }
}

fn materialize_intersecting_style_blocks(
    state: &mut WorkbookSession,
    sheet: usize,
    first_row: usize,
    first_column: usize,
    last_row: usize,
    last_column: usize,
) {
    let blocks = std::mem::take(&mut state.operation_log.style_blocks);
    for block in blocks {
        if block.sheet == sheet
            && block.first_row <= last_row
            && first_row <= block.last_row
            && block.first_column <= last_column
            && first_column <= block.last_column
        {
            materialize_style_block(state, block);
        } else {
            state.operation_log.style_blocks.push(block);
        }
    }
}

fn materialize_style_block(state: &mut WorkbookSession, block: StyleBlock) {
    for row in block.first_row..=block.last_row {
        for column in block.first_column..=block.last_column {
            let position = (block.sheet, row, column);
            let style = match &block.operation {
                StyleBlockOperation::Set(style) => (**style).clone(),
                StyleBlockOperation::Patch(patch) => patch.apply_to(
                    state
                        .styles
                        .get(&position)
                        .cloned()
                        .or_else(|| state.source_styles.get(&position).cloned())
                        .unwrap_or_else(default_style),
                ),
            };
            state.styles.insert(position, style);
        }
    }
}

fn prepare_write_range(
    state: &mut WorkbookSession,
    sheet: usize,
    first_row: usize,
    first_column: usize,
    last_row: usize,
    last_column: usize,
) -> PyResult<()> {
    state.ensure_formula_groups()?;
    let change = domain::operations::prepare_write_range(
        &mut state.state,
        sheet,
        first_row,
        first_column,
        last_row,
        last_column,
    )
    .map_err(|error| PyValueError::new_err(error.to_string()))?;
    record_formula_group_change(state, change);
    Ok(())
}

fn record_formula_group_change(
    state: &mut WorkbookSession,
    change: domain::operations::FormulaGroupChange,
) {
    for position in change.materialized_shared {
        if let Some(CellValue::Formula(formula)) = state.values.get(&position).cloned() {
            state
                .ooxml
                .patches
                .insert(position, CellValue::Formula(formula));
        }
    }
    for position in change.cleared_spills {
        state.ooxml.patches.remove(&position);
        state.ooxml.clears.insert(position);
    }
}

fn write_cell_value(
    state: &mut WorkbookSession,
    position: (usize, usize, usize),
    value: CellValue,
) {
    state.formula_caches.remove(&position);
    state.formula_cache_absent.remove(&position);
    state.values.insert(position, value.clone());
    state.ooxml.patches.insert(position, value);
    state.ooxml.clears.remove(&position);
}

#[pymethods]
impl Range {
    fn merge(&self) -> PyResult<()> {
        Worksheet {
            index: self.sheet,
            state: Rc::clone(&self.state),
        }
        .merge(format!(
            "{}:{}",
            cell_reference(self.first_row, self.first_column),
            cell_reference(self.last_row, self.last_column)
        ))
    }

    fn unmerge(&self) -> PyResult<()> {
        Worksheet {
            index: self.sheet,
            state: Rc::clone(&self.state),
        }
        .unmerge(format!(
            "{}:{}",
            cell_reference(self.first_row, self.first_column),
            cell_reference(self.last_row, self.last_column)
        ))
    }

    fn fill(&self, value: &Bound<'_, PyAny>) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        let height = self.last_row - self.first_row + 1;
        let width = self.last_column - self.first_column + 1;
        if height
            .checked_mul(width)
            .is_none_or(|cells| cells > 1_000_000)
        {
            return Err(PyValueError::new_err(
                "Range.fill: range exceeds 1000000-cell limit",
            ));
        }
        let timezone = self.state.borrow().defaults.timezone.clone();
        let value = cell_value_from_python(value, &timezone)?;
        let mut state = self.state.borrow_mut();
        prepare_write_range(
            &mut state,
            self.sheet,
            self.first_row,
            self.first_column,
            self.last_row,
            self.last_column,
        )?;
        state.operation_log.write_blocks.push(WriteBlock::Fill {
            sheet: self.sheet,
            first_row: self.first_row,
            first_column: self.first_column,
            last_row: self.last_row,
            last_column: self.last_column,
            value,
        });
        state.requires_commit = true;
        Ok(())
    }

    fn clear(&self) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        let mut state = self.state.borrow_mut();
        materialize_intersecting_write_blocks(
            &mut state,
            self.sheet,
            self.first_row,
            self.first_column,
            self.last_row,
            self.last_column,
        );
        if state.tables.iter().any(|table| {
            table.sheet == self.sheet
                && table.first_row <= self.last_row
                && self.first_row <= table.last_row
                && (self.first_row <= table.first_row
                    || self.last_row > table.last_row
                    || self.first_column < table.first_column
                    || self.last_column > table.last_column)
        }) {
            return Err(PyValueError::new_err(
                "Range.clear: cannot clear a Table header or boundary",
            ));
        }
        state.ensure_formula_groups()?;
        let change = domain::operations::clear_range(
            &mut state.state,
            self.sheet,
            self.first_row,
            self.first_column,
            self.last_row,
            self.last_column,
        )
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
        record_formula_group_change(&mut state, change);
        for row in self.first_row..=self.last_row {
            for column in self.first_column..=self.last_column {
                let position = (self.sheet, row, column);
                state.ooxml.patches.remove(&position);
                state.ooxml.source_style_ids.remove(&position);
                state.ooxml.clears.insert(position);
            }
        }
        Ok(())
    }

    fn set_style(&self, style: &Style) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        let style = style.resolve_full();
        let mut state = self.state.borrow_mut();
        enqueue_style_block(self, &mut state, StyleBlockOperation::Set(Box::new(style)))
    }

    fn set_named_style(&self, name: String) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        let style = self
            .state
            .borrow()
            .named_styles
            .get(&name)
            .cloned()
            .ok_or_else(|| PyErr::new::<pyo3::exceptions::PyKeyError, _>(name))?;
        let mut state = self.state.borrow_mut();
        enqueue_style_block(self, &mut state, StyleBlockOperation::Set(Box::new(style)))
    }

    fn patch_style(&self, style: &Style) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        if style.is_empty() {
            return Ok(());
        }
        let mut state = self.state.borrow_mut();
        enqueue_style_block(
            self,
            &mut state,
            StyleBlockOperation::Patch(Box::new(style.clone())),
        )
    }
}

fn enqueue_style_block(
    range: &Range,
    state: &mut WorkbookSession,
    operation: StyleBlockOperation,
) -> PyResult<()> {
    state.ensure_formula_groups()?;
    state.validate_formula_group_change(
        range.sheet,
        range.first_row,
        range.first_column,
        range.last_row,
        range.last_column,
        false,
    )?;
    state.operation_log.style_blocks.push(StyleBlock {
        sheet: range.sheet,
        first_row: range.first_row,
        first_column: range.first_column,
        last_row: range.last_row,
        last_column: range.last_column,
        operation,
    });
    state.requires_commit = true;
    Ok(())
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

fn cached_value_from_python(value: &Bound<'_, PyAny>) -> PyResult<CachedValue> {
    if let Ok(error) = error_from_python(value) {
        return Ok(CachedValue::Error(error));
    }
    if value.is_instance_of::<PyBool>() {
        return Ok(CachedValue::Boolean(value.extract()?));
    }
    if let Ok(value) = value.extract::<String>() {
        return Ok(CachedValue::Text(value));
    }
    Ok(CachedValue::Number(number_from_python(value)?))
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

fn link_from_python(value: &Bound<'_, PyAny>) -> PyResult<LinkData> {
    if let Ok(link) = value.extract::<PyRef<'_, LinkValue>>() {
        return Ok(link.data.clone());
    }
    Ok(LinkData {
        url: value.extract()?,
        display_text: None,
    })
}

fn datetime_from_python(value: &Bound<'_, PyAny>) -> PyResult<DateTimeValue> {
    datetime_from_python_in_timezone(value, "UTC")
}

fn datetime_from_python_in_timezone(
    value: &Bound<'_, PyAny>,
    timezone: &str,
) -> PyResult<DateTimeValue> {
    let datetime = PyModule::import(value.py(), "datetime")?;
    if !value.is_instance(&datetime.getattr("datetime")?)? {
        return Err(PyTypeError::new_err(
            "write: datetime must be datetime.datetime",
        ));
    }
    let utc = datetime.getattr("timezone")?.getattr("utc")?;
    let value = if value.getattr("tzinfo")?.is_none() {
        let kwargs = PyDict::new(value.py());
        kwargs.set_item("tzinfo", utc)?;
        value.call_method("replace", (), Some(&kwargs))?
    } else {
        value.clone()
    }
    .call_method1(
        "astimezone",
        (PyModule::import(value.py(), "zoneinfo")?
            .getattr("ZoneInfo")?
            .call1((timezone,))?,),
    )?;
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

fn time_from_python(value: &Bound<'_, PyAny>) -> PyResult<f64> {
    let datetime = PyModule::import(value.py(), "datetime")?;
    if !value.is_instance(&datetime.getattr("time")?)? {
        return Err(PyTypeError::new_err("write: time must be datetime.time"));
    }
    Ok(
        (f64::from(value.getattr("hour")?.extract::<u8>()?) * 3_600.0
            + f64::from(value.getattr("minute")?.extract::<u8>()?) * 60.0
            + f64::from(value.getattr("second")?.extract::<u8>()?)
            + f64::from(value.getattr("microsecond")?.extract::<u32>()?) / 1_000_000.0)
            / 86_400.0,
    )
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
impl FormulaValue {
    #[new]
    #[pyo3(signature = (expression, cached_value=None))]
    fn new(expression: String, cached_value: Option<&Bound<'_, PyAny>>) -> PyResult<Self> {
        let cached_value = cached_value
            .filter(|value| !value.is_none())
            .map(cached_value_from_python)
            .transpose()?;
        Ok(Self {
            expression,
            cached_value,
        })
    }

    #[getter]
    fn expression(&self) -> String {
        self.expression.clone()
    }

    #[getter]
    fn cached_value(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        match &self.cached_value {
            Some(CachedValue::Text(value)) => Ok(value.into_pyobject(py)?.into_any().unbind()),
            Some(CachedValue::Number(value)) => Ok(value.into_pyobject(py)?.into_any().unbind()),
            Some(CachedValue::Boolean(value)) => {
                Ok(value.into_pyobject(py)?.to_owned().into_any().unbind())
            }
            Some(CachedValue::Error(value)) => Ok(PyModule::import(py, "ruxcel")?
                .getattr("ExcelError")?
                .getattr(excel_error_name(value))?
                .unbind()),
            None => Ok(py.None()),
        }
    }

    #[getter]
    fn has_cached_value(&self) -> bool {
        self.cached_value.is_some()
    }
}

#[pymethods]
impl LinkValue {
    #[new]
    #[pyo3(signature = (url, display_text=None))]
    fn new(url: String, display_text: Option<String>) -> Self {
        Self {
            data: LinkData { url, display_text },
        }
    }

    #[getter]
    fn url(&self) -> String {
        self.url.clone()
    }

    #[getter]
    fn display_text(&self) -> Option<String> {
        self.display_text.clone()
    }
}

#[pymethods]
impl Cell {
    #[getter]
    fn value(&self) -> String {
        self.value.clone()
    }

    #[getter]
    fn style(&self) -> Style {
        Style::from_full(&self.style)
    }

    fn set_style(&self, style: &Style) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        let (sheet, row, column) = self.position;
        let mut state = self.state.borrow_mut();
        materialize_intersecting_write_blocks(&mut state, sheet, row, column, row, column);
        state.ensure_formula_groups()?;
        state.validate_formula_group_change(sheet, row, column, row, column, false)?;
        state.styles.insert(self.position, style.resolve_full());
        Ok(())
    }

    fn patch_style(&self, style: &Style) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        if style.is_empty() {
            return Ok(());
        }
        let (sheet, row, column) = self.position;
        let mut state = self.state.borrow_mut();
        materialize_intersecting_write_blocks(&mut state, sheet, row, column, row, column);
        state.ensure_formula_groups()?;
        state.validate_formula_group_change(sheet, row, column, row, column, false)?;
        let current = state
            .styles
            .get(&self.position)
            .cloned()
            .or_else(|| state.source_styles.get(&self.position).cloned())
            .unwrap_or_else(default_style);
        state.styles.insert(self.position, style.apply_to(current));
        Ok(())
    }

    fn set_named_style(&self, name: String) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        let style = self
            .state
            .borrow()
            .named_styles
            .get(&name)
            .cloned()
            .ok_or_else(|| PyErr::new::<pyo3::exceptions::PyKeyError, _>(name))?;
        let (sheet, row, column) = self.position;
        let mut state = self.state.borrow_mut();
        materialize_intersecting_write_blocks(&mut state, sheet, row, column, row, column);
        state.ensure_formula_groups()?;
        state.validate_formula_group_change(sheet, row, column, row, column, false)?;
        state.styles.insert(self.position, style);
        Ok(())
    }

    fn clear(&self) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        let (sheet, row, column) = self.position;
        let mut state = self.state.borrow_mut();
        materialize_intersecting_write_blocks(&mut state, sheet, row, column, row, column);
        state.ensure_formula_groups()?;
        let change =
            domain::operations::clear_range(&mut state.state, sheet, row, column, row, column)
                .map_err(|error| PyValueError::new_err(error.to_string()))?;
        record_formula_group_change(&mut state, change);
        state.ooxml.patches.remove(&self.position);
        state.ooxml.source_style_ids.remove(&self.position);
        state.ooxml.clears.insert(self.position);
        state.merges.retain(|merge| {
            merge.sheet != sheet
                || row < merge.first_row
                || row > merge.last_row
                || column < merge.first_column
                || column > merge.last_column
        });
        Ok(())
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
    fn formula(&self) -> PyResult<FormulaValue> {
        let mut state = self.state.borrow_mut();
        state.ensure_formula_groups()?;
        match state.values.get(&self.position) {
            Some(CellValue::Formula(expression)) => Ok(FormulaValue {
                expression: expression.clone(),
                cached_value: state.formula_caches.get(&self.position).cloned(),
            }),
            _ => self
                .formula
                .clone()
                .map(|expression| FormulaValue {
                    expression,
                    cached_value: None,
                })
                .ok_or_else(|| PyTypeError::new_err("cell.formula: cell is not FORMULA")),
        }
    }

    #[getter]
    fn link(&self) -> PyResult<LinkValue> {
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

fn cell_position(address: &str) -> PyResult<(usize, usize)> {
    domain::limits::cell_position(address).map_err(|error| PyValueError::new_err(error.to_string()))
}

fn cell_range(range: &str) -> PyResult<(usize, usize, usize, usize)> {
    domain::limits::cell_range(range).map_err(|error| PyValueError::new_err(error.to_string()))
}

fn cell_reference(row: usize, column: usize) -> String {
    ooxml::cell_reference(row, column)
}

fn cell_range_reference(table: &TableData) -> String {
    ooxml::cell_range_reference(table)
}

fn table_body_last_row(table: &TableData) -> usize {
    table.last_row - usize::from(table.totals.is_some())
}

#[cfg(test)]
mod tests {
    use std::cell::RefCell;
    use std::collections::HashMap;
    use std::io::Cursor;
    use std::rc::Rc;

    use super::{
        session_from_ooxml, CellValue, LoadLimits, Workbook, WorkbookDefaultsData, WorkbookSession,
        WorkbookState,
    };
    use calamine::{Reader, Xlsx};
    use rust_xlsxwriter::Workbook as XlsxWorkbook;
    use ruxcel_domain::formulas::translate_relative as translate_formula;

    fn state_with_worksheets(worksheets: Vec<String>) -> WorkbookSession {
        let mut state = WorkbookState::empty(HashMap::new(), WorkbookDefaultsData::default());
        state.worksheets = worksheets;
        WorkbookSession::new(state)
    }

    #[test]
    fn expands_shared_formula_references() {
        assert_eq!(
            translate_formula("=SUM(A1:$B1)", 2, 3).unwrap(),
            "=SUM(D3:$B3)"
        );
    }

    #[test]
    fn serializes_named_worksheet() {
        let workbook = Workbook {
            state: Rc::new(RefCell::new(state_with_worksheets(vec![
                "Report".to_owned()
            ]))),
        };

        let bytes = workbook.to_xlsx_bytes().unwrap();
        let reader = Xlsx::new(Cursor::new(bytes)).unwrap();

        assert_eq!(reader.sheet_names(), ["Report"]);
    }

    #[test]
    fn saves_named_worksheet() {
        let workbook = Workbook {
            state: Rc::new(RefCell::new(state_with_worksheets(vec![
                "Report".to_owned()
            ]))),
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
            state: Rc::new(RefCell::new(state_with_worksheets(vec![
                "Report".to_owned(),
                "REPORT".to_owned(),
            ]))),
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
        let (state, _) = session_from_ooxml(&bytes, &LoadLimits::default(), "test").unwrap();

        assert!(matches!(
            state.values.get(&(0, 0, 0)),
            Some(CellValue::Text(value)) if value == "Hello"
        ));
    }
}

#[pymodule]
fn ruxcel(py: Python<'_>, module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_class::<BatchConfig>()?;
    module.add_class::<BatchCell>()?;
    module.add_class::<RowBatch>()?;
    module.add_class::<BatchScanner>()?;
    module.add_function(wrap_pyfunction!(scan_batches, module)?)?;
    module.add_class::<Unset>()?;
    module.add("UNSET", Py::new(py, Unset)?)?;
    module.add("__version__", env!("CARGO_PKG_VERSION"))?;
    module.add_class::<ReadWorkbook>()?;
    module.add_class::<Workbook>()?;
    module.add_class::<OpenOptions>()?;
    module.add_class::<LoadLimits>()?;
    module.add_class::<WorkbookDefaults>()?;
    module.add_class::<TableSpec>()?;
    module.add_class::<SortKey>()?;
    module.add_class::<ExcelTable>()?;
    module.add_class::<Template>()?;
    module.add_class::<FormulaValue>()?;
    module.add_class::<LinkValue>()?;
    module.add_class::<ColorValue>()?;
    module.add_class::<Style>()?;
    module.add_class::<Font>()?;
    module.add_class::<Fill>()?;
    module.add_class::<BorderSide>()?;
    module.add_class::<Border>()?;
    module.add_class::<Alignment>()?;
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
