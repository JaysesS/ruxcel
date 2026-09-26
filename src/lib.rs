use std::cell::RefCell;
use std::cmp::Ordering as CmpOrdering;
use std::collections::{HashMap, HashSet};
use std::io::{BufReader, Cursor, Read, Write};
use std::path::{Path, PathBuf};
use std::rc::Rc;
use std::sync::{
    atomic::{AtomicBool, Ordering},
    mpsc::{sync_channel, Receiver, SyncSender, TrySendError},
    Arc,
};
use std::thread::JoinHandle;
use std::time::Duration;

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
    PyAttributeError, PyImportError, PyOSError, PyRuntimeError, PyTypeError, PyUserWarning,
    PyValueError,
};
use pyo3::prelude::*;
use pyo3::types::{PyAny, PyBool, PyBytes, PyDict, PyType};
use pyo3::PyTypeInfo;
use pyo3_arrow::PyTable;
use quick_xml::events::{BytesStart, Event};
use quick_xml::Reader as XmlReader;
use rust_xlsxwriter::{
    Color as XlsxColor, Format, Formula, Table, TableColumn, TableFunction, Url,
    Workbook as XlsxWorkbook, XlsxError,
};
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
struct WorkbookState {
    worksheets: Vec<String>,
    date_1904: bool,
    values: HashMap<(usize, usize, usize), CellValue>,
    patches: HashMap<(usize, usize, usize), CellValue>,
    styles: HashMap<(usize, usize, usize), StyleData>,
    source_styles: HashMap<(usize, usize, usize), StyleData>,
    source_style_ids: CellStyleIds,
    named_styles: HashMap<String, StyleData>,
    column_widths: HashMap<(usize, usize), f64>,
    row_heights: HashMap<(usize, usize), f64>,
    freeze_panes: HashMap<usize, (usize, usize)>,
    merges: Vec<Merge>,
    tables: Vec<TableData>,
    pivot_sources: HashSet<String>,
    pivots: Vec<PivotData>,
    pivot_renames: Vec<(String, String)>,
    formula_groups: Vec<FormulaGroup>,
    formula_group_source: Option<Vec<u8>>,
    formula_caches: HashMap<(usize, usize, usize), CachedValue>,
    formula_cache_absent: HashSet<(usize, usize, usize)>,
    row_insertions: Vec<(usize, usize, usize)>,
    write_blocks: Vec<WriteBlock>,
    style_blocks: Vec<StyleBlock>,
    read_only: bool,
    requires_commit: bool,
    clears: HashSet<(usize, usize, usize)>,
    clear_sheets: HashSet<usize>,
    deleted_tables: Vec<TableData>,
    template_clears: HashSet<(usize, usize, usize)>,
    defaults: WorkbookDefaults,
}

#[derive(Clone)]
enum WriteBlock {
    Cells {
        sheet: usize,
        first_row: usize,
        first_column: usize,
        rows: Vec<Vec<CellValue>>,
        formula_caches: FormulaCacheRows,
    },
    Fill {
        sheet: usize,
        first_row: usize,
        first_column: usize,
        last_row: usize,
        last_column: usize,
        value: CellValue,
    },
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
#[derive(Clone)]
struct WorkbookDefaults {
    timezone: String,
    number: String,
    money: String,
    percent: String,
    date: String,
    datetime: String,
    time: String,
}

#[derive(Clone)]
struct TableData {
    sheet: usize,
    first_row: usize,
    first_column: usize,
    last_row: usize,
    last_column: usize,
    headers: Vec<String>,
    name: String,
    style: Option<String>,
    totals: Option<HashMap<String, String>>,
    column_formats: HashMap<String, String>,
    sort_by: Vec<SortKeyData>,
    part: Option<String>,
    dirty: bool,
}

#[derive(Clone)]
struct TablePart {
    table: TableData,
    part: String,
    relationship_id: String,
    id: usize,
    target: String,
}

#[derive(Clone)]
struct PivotData {
    source_table: Option<String>,
    source_range: Option<(usize, usize, usize, usize, usize)>,
    output_sheet: usize,
    output_range: (usize, usize, usize, usize),
    cache_part: String,
    cache_records: Vec<String>,
    table_part: String,
}

#[derive(Clone, PartialEq)]
struct Merge {
    sheet: usize,
    first_row: usize,
    first_column: usize,
    last_row: usize,
    last_column: usize,
}

#[derive(Clone, Copy, PartialEq)]
enum FormulaGroupKind {
    Shared,
    Array,
    Spill,
}

#[derive(Clone)]
struct FormulaGroup {
    sheet: usize,
    first_row: usize,
    first_column: usize,
    last_row: usize,
    last_column: usize,
    anchor: (usize, usize),
    kind: FormulaGroupKind,
}

struct FormulaXmlCell {
    row: usize,
    column: usize,
    dynamic: bool,
}

struct FormulaXml {
    kind: String,
    range: Option<String>,
    shared_index: Option<usize>,
    expression: String,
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

#[derive(Clone)]
struct SortKeyData {
    column: SortColumn,
    descending: bool,
}

#[derive(Clone)]
enum SortColumn {
    Header(String),
    Index(usize),
}

#[pyclass(skip_from_py_object)]
#[derive(Clone)]
struct SortKey {
    data: SortKeyData,
}

#[pyclass(unsendable)]
struct ExcelTable {
    index: usize,
    state: Rc<RefCell<WorkbookState>>,
}

#[pyclass(unsendable)]
struct Template {
    state: WorkbookState,
    origin: Option<Vec<u8>>,
    render_formulas: bool,
}

struct TemplateBlock {
    sheet: usize,
    first_row: usize,
    last_row: usize,
    name: String,
}

type Layout = (Vec<(usize, f64)>, Vec<(usize, f64)>, Option<(usize, usize)>);
type DirectStyles = HashMap<(usize, usize, usize), StyleData>;
type CellStyleIds = HashMap<(usize, usize, usize), usize>;
type LinkRelationshipIds = HashMap<(usize, usize, usize), String>;
type LinkRelationshipParts = HashMap<usize, String>;

#[derive(Clone, Debug, PartialEq)]
struct StyleData {
    number_format: String,
    font: FontData,
    fill: FillData,
    border: BorderData,
    alignment: AlignmentData,
}

#[derive(Clone, Debug, PartialEq)]
struct FontData {
    name: String,
    size: f64,
    bold: bool,
    italic: bool,
    underline: Option<String>,
    strike: bool,
    color: Option<String>,
    source_color: Option<String>,
}

#[derive(Clone, Debug, PartialEq)]
struct FillData {
    pattern: Option<String>,
    color: Option<String>,
    source_color: Option<String>,
}

#[derive(Clone, Debug, PartialEq)]
struct BorderSideData {
    style: Option<String>,
    color: Option<String>,
    source_color: Option<String>,
}

#[derive(Clone, Debug, PartialEq)]
struct BorderData {
    left: BorderSideData,
    right: BorderSideData,
    top: BorderSideData,
    bottom: BorderSideData,
    diagonal: BorderSideData,
}

#[derive(Clone, Debug, PartialEq)]
struct AlignmentData {
    horizontal: Option<String>,
    vertical: Option<String>,
    wrap: bool,
    shrink: bool,
    indent: u32,
    rotation: i16,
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
enum CellValue {
    Text(String),
    Number(f64),
    Boolean(bool),
    Blank,
    Date(DateValue),
    DateTime(DateTimeValue),
    Formula(String),
    Link(LinkValue),
    Error(&'static str),
}

#[derive(Clone)]
enum CachedValue {
    Text(String),
    Number(f64),
    Boolean(bool),
    Error(&'static str),
}

type FormulaCache = Option<Option<CachedValue>>;
type FormulaCacheRows = Vec<Vec<FormulaCache>>;

#[derive(Clone)]
#[pyclass(name = "Formula", skip_from_py_object)]
struct FormulaValue {
    expression: String,
    cached_value: Option<CachedValue>,
}

#[pyclass(name = "Link", skip_from_py_object)]
#[derive(Clone)]
struct LinkValue {
    url: String,
    display_text: Option<String>,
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
    link: Option<LinkValue>,
    error: Option<&'static str>,
    style: StyleData,
    position: (usize, usize, usize),
    state: Rc<RefCell<WorkbookState>>,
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

#[pyclass(skip_from_py_object)]
struct RowBatch {
    start_row: usize,
    rows: Vec<Vec<BatchCell>>,
}

#[pyclass(unsendable)]
struct BatchScanner {
    receiver: Receiver<Result<BatchRows, String>>,
    closed: Arc<AtomicBool>,
    worker: Option<JoinHandle<()>>,
}

enum BatchSource {
    Bytes(Vec<u8>),
    Path(PathBuf),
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
            state: Rc::new(RefCell::new(WorkbookState {
                worksheets: Vec::new(),
                date_1904: false,
                values: HashMap::new(),
                patches: HashMap::new(),
                styles: HashMap::new(),
                source_styles: HashMap::new(),
                source_style_ids: HashMap::new(),
                named_styles: styles,
                column_widths: HashMap::new(),
                row_heights: HashMap::new(),
                freeze_panes: HashMap::new(),
                merges: Vec::new(),
                tables: Vec::new(),
                pivot_sources: HashSet::new(),
                pivots: Vec::new(),
                pivot_renames: Vec::new(),
                formula_groups: Vec::new(),
                formula_group_source: None,
                formula_caches: HashMap::new(),
                formula_cache_absent: HashSet::new(),
                row_insertions: Vec::new(),
                write_blocks: Vec::new(),
                style_blocks: Vec::new(),
                read_only: false,
                requires_commit: false,
                clears: HashSet::new(),
                clear_sheets: HashSet::new(),
                deleted_tables: Vec::new(),
                template_clears: HashSet::new(),
                defaults: defaults
                    .map_or_else(WorkbookDefaults::default, |defaults| defaults.clone()),
            })),
            origin: None,
        })
    }

    #[classmethod]
    #[pyo3(signature = (bytes, options=None))]
    fn open_read_bytes(
        _: &Bound<'_, PyType>,
        bytes: &[u8],
        options: Option<&OpenOptions>,
    ) -> PyResult<ReadWorkbook> {
        let bytes = bytes.to_vec();
        validate_load_limits(
            &bytes,
            options.map_or(&LoadLimits::default(), |options| &options.load_limits),
            "open_read",
        )?;
        let mut workbook = Xlsx::new(Cursor::new(&bytes))
            .map_err(|error| PyOSError::new_err(format!("open_read: {error}")))?;
        let mut state = WorkbookState::from_xlsx(&mut workbook, &bytes)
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
        let bytes = std::fs::read(path)
            .map_err(|error| PyOSError::new_err(format!("open_read: {error}")))?;
        validate_load_limits(
            &bytes,
            options.map_or(&LoadLimits::default(), |options| &options.load_limits),
            "open_read",
        )?;
        let mut workbook = Xlsx::new(Cursor::new(&bytes))
            .map_err(|error| PyOSError::new_err(format!("open_read: {error}")))?;
        let mut state = WorkbookState::from_xlsx(&mut workbook, &bytes)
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
        let origin = bytes.to_vec();
        validate_load_limits(
            &origin,
            options.map_or(&LoadLimits::default(), |options| &options.load_limits),
            "open_edit",
        )?;
        warn_unsupported_artifacts(
            py,
            &origin,
            options.is_none_or(|options| options.warn_on_unsupported_artifacts),
        )?;
        let mut workbook = Xlsx::new(Cursor::new(&origin))
            .map_err(|error| PyOSError::new_err(format!("open_edit: {error}")))?;
        let mut state = WorkbookState::from_xlsx(&mut workbook, &origin)
            .map_err(|error| PyOSError::new_err(format!("open_edit: {error}")))?;
        state.named_styles = named_styles_from_python(named_styles)?;
        Ok(Self {
            state: Rc::new(RefCell::new(state)),
            origin: Some(origin),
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
        let origin = std::fs::read(path)
            .map_err(|error| PyOSError::new_err(format!("open_edit: {error}")))?;
        validate_load_limits(
            &origin,
            options.map_or(&LoadLimits::default(), |options| &options.load_limits),
            "open_edit",
        )?;
        warn_unsupported_artifacts(
            py,
            &origin,
            options.is_none_or(|options| options.warn_on_unsupported_artifacts),
        )?;
        let mut workbook = Xlsx::new(Cursor::new(&origin))
            .map_err(|error| PyOSError::new_err(format!("open_edit: {error}")))?;
        let mut state = WorkbookState::from_xlsx(&mut workbook, &origin)
            .map_err(|error| PyOSError::new_err(format!("open_edit: {error}")))?;
        state.named_styles = named_styles_from_python(named_styles)?;
        Ok(Self {
            state: Rc::new(RefCell::new(state)),
            origin: Some(origin),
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
        let origin = bytes.to_vec();
        validate_load_limits(
            &origin,
            options.map_or(&LoadLimits::default(), |options| &options.load_limits),
            "open_template",
        )?;
        warn_unsupported_artifacts(
            py,
            &origin,
            options.is_none_or(|options| options.warn_on_unsupported_artifacts),
        )?;
        let mut workbook = Xlsx::new(Cursor::new(&origin))
            .map_err(|error| PyOSError::new_err(format!("open_template: {error}")))?;
        Ok(Template {
            state: WorkbookState::from_xlsx(&mut workbook, &origin)
                .map_err(|error| PyOSError::new_err(format!("open_template: {error}")))?,
            origin: Some(origin),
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
        let bytes = std::fs::read(path)
            .map_err(|error| PyOSError::new_err(format!("open_template: {error}")))?;
        Self::open_template_bytes(
            &PyType::new::<Workbook>(py),
            &bytes,
            options,
            render_formulas,
            py,
        )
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

impl Default for WorkbookDefaults {
    fn default() -> Self {
        Self {
            timezone: "UTC".to_owned(),
            number: "General".to_owned(),
            money: "$#,##0.00".to_owned(),
            percent: "0.00%".to_owned(),
            date: "yyyy-mm-dd".to_owned(),
            datetime: "yyyy-mm-dd hh:mm:ss".to_owned(),
            time: "hh:mm:ss".to_owned(),
        }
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
        let timezone = timezone.unwrap_or(defaults.timezone);
        let number = number.unwrap_or(defaults.number);
        let money = money.unwrap_or(defaults.money);
        let percent = percent.unwrap_or(defaults.percent);
        let date = date.unwrap_or(defaults.date);
        let datetime = datetime.unwrap_or(defaults.datetime);
        let time = time.unwrap_or(defaults.time);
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
                timezone,
                number,
                money,
                percent,
                date,
                datetime,
                time,
            })
        })
    }
}

fn validate_load_limits(bytes: &[u8], limits: &LoadLimits, operation: &str) -> PyResult<()> {
    if bytes.len() as u64 > limits.max_compressed_bytes {
        return Err(PyOSError::new_err(format!(
            "{operation}: XLSX exceeds compressed size limit"
        )));
    }
    let mut archive = ZipArchive::new(Cursor::new(bytes))
        .map_err(|error| PyOSError::new_err(format!("{operation}: invalid XLSX: {error}")))?;
    let mut uncompressed = 0_u64;
    for index in 0..archive.len() {
        let mut file = archive
            .by_index(index)
            .map_err(|error| PyOSError::new_err(format!("{operation}: invalid XLSX: {error}")))?;
        if file.size()
            > file
                .compressed_size()
                .saturating_mul(limits.max_compression_ratio)
        {
            return Err(PyOSError::new_err(format!(
                "{operation}: XLSX exceeds compression ratio limit"
            )));
        }
        let mut buffer = [0_u8; 64 * 1024];
        loop {
            let read = file.read(&mut buffer).map_err(|error| {
                PyOSError::new_err(format!("{operation}: invalid XLSX: {error}"))
            })?;
            if read == 0 {
                break;
            }
            uncompressed = uncompressed.checked_add(read as u64).ok_or_else(|| {
                PyOSError::new_err(format!("{operation}: XLSX exceeds uncompressed size limit"))
            })?;
            if uncompressed > limits.max_uncompressed_bytes {
                return Err(PyOSError::new_err(format!(
                    "{operation}: XLSX exceeds uncompressed size limit"
                )));
            }
        }
    }
    let mut archive = ZipArchive::new(Cursor::new(bytes))
        .map_err(|error| PyOSError::new_err(format!("{operation}: invalid XLSX: {error}")))?;
    for index in 0..archive.len() {
        let file = archive
            .by_index(index)
            .map_err(|error| PyOSError::new_err(format!("{operation}: invalid XLSX: {error}")))?;
        if file.name().ends_with(".xml") || file.name().ends_with(".rels") {
            validate_xml_depth(file, limits.max_xml_depth, operation)?;
        }
    }
    Ok(())
}

fn validate_xml_depth<R: Read>(source: R, limit: usize, operation: &str) -> PyResult<()> {
    let mut reader = XmlReader::from_reader(BufReader::new(source));
    let mut depth = 0_usize;
    let mut buffer = Vec::new();
    loop {
        match reader.read_event_into(&mut buffer) {
            Ok(Event::Start(_)) => {
                depth += 1;
                if depth > limit {
                    return Err(PyOSError::new_err(format!(
                        "{operation}: XML exceeds nesting depth limit"
                    )));
                }
            }
            Ok(Event::End(_)) => depth = depth.saturating_sub(1),
            Ok(Event::Eof) => return Ok(()),
            Err(error) => {
                return Err(PyOSError::new_err(format!(
                    "{operation}: invalid XML: {error}"
                )))
            }
            _ => {}
        }
        buffer.clear();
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
        updated.dirty = true;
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
                state.patches.remove(&position);
                state.styles.remove(&position);
                state.source_styles.remove(&position);
                state.source_style_ids.remove(&position);
                state.formula_caches.remove(&position);
                state.formula_cache_absent.remove(&position);
                state.clears.insert(position);
            }
        }
        state.tables.remove(self.index);
        state.deleted_tables.push(table);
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
            origin: workbook.origin.clone(),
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
            state.template_clears = state
                .values
                .keys()
                .chain(state.source_styles.keys())
                .filter(|(sheet, ..)| template_sheets.contains(sheet))
                .copied()
                .collect();
            state.styles.extend(
                state
                    .source_styles
                    .iter()
                    .filter(|((sheet, ..), _)| template_sheets.contains(sheet))
                    .map(|(position, style)| (*position, style.clone())),
            );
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
            state.patches.extend(patches);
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
                    state.patches.insert(position, value);
                }
            }
        }
        if self.origin.is_some() {
            state.patches.extend(
                state
                    .values
                    .iter()
                    .filter(|((sheet, ..), _)| template_sheets.contains(sheet))
                    .map(|(position, value)| (*position, value.clone())),
            );
        }
        Ok(Workbook {
            state: Rc::new(RefCell::new(state)),
            origin: self.origin.clone(),
        })
    }
}

fn template_blocks(state: &WorkbookState) -> PyResult<Vec<TemplateBlock>> {
    let mut markers = state
        .values
        .iter()
        .filter_map(|(&(sheet, row, _), value)| match value {
            CellValue::Text(text) => template_marker(text).map(|marker| (sheet, row, marker)),
            _ => None,
        })
        .collect::<Vec<_>>();
    markers.sort_by_key(|(sheet, row, _)| (*sheet, *row));

    let mut open = None;
    let mut blocks = Vec::new();
    for (sheet, row, (opening, name)) in markers {
        if state
            .values
            .keys()
            .filter(|(value_sheet, value_row, column)| {
                *value_sheet == sheet
                    && *value_row == row
                    && !matches!(
                        state.values.get(&(sheet, row, *column)),
                        Some(CellValue::Blank)
                    )
            })
            .count()
            != 1
        {
            return Err(PyValueError::new_err(
                "Template: marker must occupy its own row",
            ));
        }
        if opening {
            if open.is_some() {
                return Err(PyValueError::new_err("Template: nested repeating rows"));
            }
            open = Some((sheet, row, name));
        } else {
            let Some((open_sheet, first_row, open_name)) = open.take() else {
                return Err(PyValueError::new_err(
                    "Template: unmatched repeating row marker",
                ));
            };
            if sheet != open_sheet || name != open_name || first_row + 1 == row {
                return Err(PyValueError::new_err("Template: invalid repeating rows"));
            }
            blocks.push(TemplateBlock {
                sheet,
                first_row,
                last_row: row,
                name,
            });
        }
    }
    if open.is_some() {
        return Err(PyValueError::new_err(
            "Template: unmatched repeating row marker",
        ));
    }
    Ok(blocks)
}

fn template_marker(text: &str) -> Option<(bool, String)> {
    let (opening, name) = if let Some(name) = text.strip_prefix("{{#") {
        (true, name.strip_suffix("}}")?)
    } else if let Some(name) = text.strip_prefix("{{/") {
        (false, name.strip_suffix("}}")?)
    } else {
        return None;
    };
    (!name.is_empty()
        && name
            .bytes()
            .all(|byte| byte.is_ascii_alphanumeric() || byte == b'_'))
    .then(|| (opening, name.to_owned()))
}

fn render_template_block(
    state: &mut WorkbookState,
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
        || state.patches.iter().any(|(&(sheet, row, _), value)| {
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
    state.patches =
        template_repeat_entries(std::mem::take(&mut state.patches), block, items.len())?;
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
    state.clears = template_repeat_set(std::mem::take(&mut state.clears), block, items.len())?;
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
    state: &WorkbookState,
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
    let mut repeated = HashMap::new();
    for ((sheet, row, column), value) in entries {
        for (target_row, _) in template_target_rows(block, sheet, row, count)? {
            repeated.insert((sheet, target_row, column), value.clone());
        }
    }
    Ok(repeated)
}

fn template_repeat_row_entries(
    entries: HashMap<(usize, usize), f64>,
    block: &TemplateBlock,
    count: usize,
) -> PyResult<HashMap<(usize, usize), f64>> {
    let mut repeated = HashMap::new();
    for ((sheet, row), value) in entries {
        for (target_row, _) in template_target_rows(block, sheet, row, count)? {
            repeated.insert((sheet, target_row), value);
        }
    }
    Ok(repeated)
}

fn template_repeat_set(
    entries: HashSet<(usize, usize, usize)>,
    block: &TemplateBlock,
    count: usize,
) -> PyResult<HashSet<(usize, usize, usize)>> {
    let mut repeated = HashSet::new();
    for (sheet, row, column) in entries {
        for (target_row, _) in template_target_rows(block, sheet, row, count)? {
            repeated.insert((sheet, target_row, column));
        }
    }
    Ok(repeated)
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
        match self.receiver.recv() {
            Ok(Ok(batch)) => Ok(RowBatch {
                start_row: batch.start_row,
                rows: batch.rows,
            }),
            Ok(Err(error)) => Err(PyValueError::new_err(error)),
            Err(_) => Err(pyo3::exceptions::PyStopIteration::new_err("")),
        }
    }
    fn close(&mut self) {
        self.closed.store(true, Ordering::Relaxed);
        if let Some(worker) = self.worker.take() {
            let _ = worker.join();
        }
    }
}

impl Drop for BatchScanner {
    fn drop(&mut self) {
        self.close();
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
        BatchSource::Bytes(bytes)
    } else {
        BatchSource::Path(source.extract::<PathBuf>()?)
    };
    let config = (
        config.start_row,
        config.start_column,
        config.end_column,
        config.batch_size,
        config.metadata,
    );
    let closed = Arc::new(AtomicBool::new(false));
    let worker_closed = Arc::clone(&closed);
    let (sender, receiver) = sync_channel(1);
    let worker = std::thread::spawn(move || {
        let result = match source {
            BatchSource::Bytes(bytes) => {
                scan_batch_rows(Cursor::new(bytes), &sheet, config, &worker_closed, &sender)
            }
            BatchSource::Path(path) => std::fs::File::open(path)
                .map_err(|error| error.to_string())
                .and_then(|file| scan_batch_rows(file, &sheet, config, &worker_closed, &sender)),
        };
        if let Err(error) = result {
            send_batch(&sender, &worker_closed, Err(error));
        }
    });
    Ok(BatchScanner {
        receiver,
        closed,
        worker: Some(worker),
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
    if value.len() != 7
        || !value.starts_with('#')
        || !value[1..]
            .chars()
            .all(|character| character.is_ascii_hexdigit())
    {
        return Err(PyValueError::new_err("Color: expected #RRGGBB"));
    }
    Ok(value.to_ascii_uppercase())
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

fn xlsx_format(style: &StyleData) -> Format {
    let mut format = Format::new().set_num_format(&style.number_format);
    if style.font.bold {
        format = format.set_bold();
    }
    if let Some(color) = &style.font.color {
        let color = u32::from_str_radix(&color[1..], 16).expect("validated font color");
        format = format.set_font_color(XlsxColor::RGB(color));
    }
    format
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
                    let style = state.styles.get(&(worksheet_index, row, column));
                    match value {
                        CellValue::Text(value) => {
                            if let Some(style) = style {
                                worksheet.write_with_format(
                                    row as u32,
                                    column as u16,
                                    value,
                                    &xlsx_format(style),
                                )?;
                            } else {
                                worksheet.write_string(row as u32, column as u16, value)?;
                            }
                        }
                        CellValue::Number(value) => {
                            if let Some(style) = style {
                                worksheet.write_with_format(
                                    row as u32,
                                    column as u16,
                                    *value,
                                    &xlsx_format(style),
                                )?;
                            } else {
                                worksheet.write_number(row as u32, column as u16, *value)?;
                            }
                        }
                        CellValue::Boolean(value) => {
                            if let Some(style) = style {
                                worksheet.write_boolean_with_format(
                                    row as u32,
                                    column as u16,
                                    *value,
                                    &xlsx_format(style),
                                )?;
                            } else {
                                worksheet.write_boolean(row as u32, column as u16, *value)?;
                            }
                        }
                        CellValue::Blank => {
                            if let Some(style) = style {
                                worksheet.write_blank(
                                    row as u32,
                                    column as u16,
                                    &xlsx_format(style),
                                )?;
                            }
                        }
                        CellValue::Date(value) => {
                            let format = style
                                .map(xlsx_format)
                                .unwrap_or_else(|| Format::new().set_num_format("yyyy-mm-dd"));
                            worksheet.write_with_format(
                                row as u32,
                                column as u16,
                                date_to_serial(value, state.date_1904),
                                &format,
                            )?;
                        }
                        CellValue::DateTime(value) => {
                            let format = style.map(xlsx_format).unwrap_or_else(|| {
                                Format::new().set_num_format("yyyy-mm-dd hh:mm:ss")
                            });
                            worksheet.write_with_format(
                                row as u32,
                                column as u16,
                                datetime_to_serial(value, state.date_1904),
                                &format,
                            )?;
                        }
                        CellValue::Formula(value) => {
                            if let Some(style) = style {
                                worksheet.write_formula_with_format(
                                    row as u32,
                                    column as u16,
                                    Formula::new(value),
                                    &xlsx_format(style),
                                )?;
                            } else {
                                worksheet.write_formula(
                                    row as u32,
                                    column as u16,
                                    Formula::new(value),
                                )?;
                            }
                        }
                        CellValue::Link(value) => {
                            let url = Url::new(value.url.as_str())
                                .set_text(value.display_text.as_deref().unwrap_or(&value.url));
                            if let Some(style) = style {
                                worksheet.write_url_with_format(
                                    row as u32,
                                    column as u16,
                                    url,
                                    &xlsx_format(style),
                                )?;
                            } else {
                                worksheet.write_url(row as u32, column as u16, url)?;
                            }
                        }
                        CellValue::Error(value) => {
                            if let Some(style) = style {
                                worksheet.write_string_with_format(
                                    row as u32,
                                    column as u16,
                                    *value,
                                    &xlsx_format(style),
                                )?;
                            } else {
                                worksheet.write_string(row as u32, column as u16, *value)?;
                            }
                        }
                    }
                }
            }
            for table_data in state.tables.iter().filter(|table| table.sheet == index) {
                let columns = table_data
                    .headers
                    .iter()
                    .map(|header| {
                        let column = TableColumn::new().set_header(header);
                        match table_data
                            .totals
                            .as_ref()
                            .and_then(|totals| totals.get(header))
                        {
                            Some(total) => column.set_total_function(match total.as_str() {
                                "sum" => TableFunction::Sum,
                                "average" => TableFunction::Average,
                                "count" => TableFunction::Count,
                                "min" => TableFunction::Min,
                                "max" => TableFunction::Max,
                                _ => unreachable!("validated table total"),
                            }),
                            None => column,
                        }
                    })
                    .collect::<Vec<_>>();
                let table = Table::new()
                    .set_name(&table_data.name)
                    .set_total_row(table_data.totals.is_some())
                    .set_columns(&columns);
                worksheet.add_table(
                    table_data.first_row as u32,
                    table_data.first_column as u16,
                    table_data.last_row as u32,
                    table_data.last_column as u16,
                    &table,
                )?;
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
        let bytes = patch_new_styles(bytes, &self.state.borrow())?;
        let bytes = patch_new_formula_caches(bytes, &self.state.borrow())?;
        let bytes = patch_new_table_parts(bytes, &self.state.borrow())?;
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
        let date_1904 = workbook_date_1904(bytes)?;
        let mut values = HashMap::new();
        let mut column_widths = HashMap::new();
        let mut row_heights = HashMap::new();
        let mut freeze_panes = HashMap::new();
        let mut merges = Vec::new();

        let parts = worksheet_part_paths(bytes, &worksheets)?;
        let (source_styles, source_style_ids) = read_direct_styles(bytes, &parts)?;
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
                                match serial_to_datetime(serial, date_1904) {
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

            for (row, column, url) in read_links(bytes, &parts[worksheet])? {
                let display_text =
                    values
                        .get(&(worksheet, row, column))
                        .and_then(|value| match value {
                            CellValue::Text(text) if text != &url => Some(text.clone()),
                            _ => None,
                        });
                values.insert(
                    (worksheet, row, column),
                    CellValue::Link(LinkValue { url, display_text }),
                );
            }
            let (columns, rows, panes) = read_layout(bytes, &parts[worksheet])?;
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
            merges.extend(read_merges(bytes, worksheet, &parts[worksheet])?);
        }

        let formula_caches = read_formula_caches(bytes, &parts)?;

        let tables = read_tables(bytes, &parts, &source_styles)?;
        let pivots = read_pivots(bytes, &worksheets, &parts)?;
        let pivot_sources = pivots
            .iter()
            .filter_map(|pivot| pivot.source_table.clone())
            .collect();
        Ok(Self {
            worksheets,
            date_1904,
            values,
            patches: HashMap::new(),
            styles: HashMap::new(),
            source_styles,
            source_style_ids,
            named_styles: HashMap::new(),
            column_widths,
            row_heights,
            freeze_panes,
            merges,
            tables,
            pivot_sources,
            pivots,
            pivot_renames: Vec::new(),
            formula_groups: Vec::new(),
            formula_group_source: Some(bytes.to_vec()),
            formula_caches,
            formula_cache_absent: HashSet::new(),
            row_insertions: Vec::new(),
            write_blocks: Vec::new(),
            style_blocks: Vec::new(),
            read_only: false,
            requires_commit: false,
            clears: HashSet::new(),
            clear_sheets: HashSet::new(),
            deleted_tables: Vec::new(),
            template_clears: HashSet::new(),
            defaults: WorkbookDefaults::default(),
        })
    }
}

impl WorkbookState {
    fn ensure_writable(&self) -> PyResult<()> {
        if self.read_only {
            return Err(PyTypeError::new_err(
                "read-only workbook: mutation is unavailable",
            ));
        }
        Ok(())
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
        for group in self
            .formula_groups
            .iter()
            .filter(|group| group.sheet == sheet)
        {
            if !formula_group_intersects(group, first_row, first_column, last_row, last_column) {
                continue;
            }
            match group.kind {
                FormulaGroupKind::Shared => {}
                FormulaGroupKind::Array
                    if clear
                        && formula_group_matches(
                            group,
                            first_row,
                            first_column,
                            last_row,
                            last_column,
                        ) => {}
                FormulaGroupKind::Array => {
                    return Err(PyValueError::new_err(
                        "formula group: array formula can only be cleared as its full range",
                    ));
                }
                FormulaGroupKind::Spill
                    if first_row == last_row
                        && first_column == last_column
                        && (first_row, first_column) == group.anchor => {}
                FormulaGroupKind::Spill => {
                    return Err(PyValueError::new_err(
                        "formula group: spill formula can only be changed through its anchor",
                    ));
                }
            }
        }
        Ok(())
    }

    fn ensure_formula_groups(&mut self) -> PyResult<()> {
        if let Some(bytes) = self.formula_group_source.clone() {
            let mut values = self.values.clone();
            let parts = worksheet_part_paths(&bytes, &self.worksheets)?;
            let groups = read_formula_groups(&bytes, &parts, &mut values)?;
            self.values = values;
            self.formula_groups = groups;
            self.formula_group_source = None;
        }
        Ok(())
    }

    fn apply_formula_group_change(
        &mut self,
        sheet: usize,
        first_row: usize,
        first_column: usize,
        last_row: usize,
        last_column: usize,
    ) {
        let groups = self
            .formula_groups
            .iter()
            .filter(|group| {
                group.sheet == sheet
                    && formula_group_intersects(
                        group,
                        first_row,
                        first_column,
                        last_row,
                        last_column,
                    )
            })
            .cloned()
            .collect::<Vec<_>>();
        for group in &groups {
            if group.kind == FormulaGroupKind::Shared {
                self.materialize_shared_formula_group(group);
            } else if group.kind == FormulaGroupKind::Spill {
                for row in group.first_row..=group.last_row {
                    for column in group.first_column..=group.last_column {
                        if (row, column) != group.anchor {
                            let position = (sheet, row, column);
                            self.values.remove(&position);
                            self.patches.remove(&position);
                            self.formula_caches.remove(&position);
                            self.formula_cache_absent.remove(&position);
                            self.clears.insert(position);
                        }
                    }
                }
            }
        }
        self.formula_groups.retain(|group| {
            !groups.iter().any(|changed| {
                group.sheet == changed.sheet
                    && group.anchor == changed.anchor
                    && group.kind == changed.kind
            })
        });
    }

    fn materialize_shared_formula_group(&mut self, group: &FormulaGroup) {
        for row in group.first_row..=group.last_row {
            for column in group.first_column..=group.last_column {
                let position = (group.sheet, row, column);
                if let Some(CellValue::Formula(formula)) = self.values.get(&position).cloned() {
                    self.patches.insert(position, CellValue::Formula(formula));
                }
            }
        }
    }
}

fn formula_group_intersects(
    group: &FormulaGroup,
    first_row: usize,
    first_column: usize,
    last_row: usize,
    last_column: usize,
) -> bool {
    group.first_row <= last_row
        && first_row <= group.last_row
        && group.first_column <= last_column
        && first_column <= group.last_column
}

fn formula_group_matches(
    group: &FormulaGroup,
    first_row: usize,
    first_column: usize,
    last_row: usize,
    last_column: usize,
) -> bool {
    (
        group.first_row,
        group.first_column,
        group.last_row,
        group.last_column,
    ) == (first_row, first_column, last_row, last_column)
}

fn read_formula_groups(
    bytes: &[u8],
    parts: &[String],
    values: &mut HashMap<(usize, usize, usize), CellValue>,
) -> PyResult<Vec<FormulaGroup>> {
    let mut archive = ZipArchive::new(Cursor::new(bytes))
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    let mut groups = Vec::new();
    for (sheet, name) in parts.iter().enumerate() {
        let xml = zip_text(&mut archive, name)?;
        let mut shared = HashMap::new();
        let mut reader = XmlReader::from_str(&xml);
        reader.config_mut().trim_text(false);
        let mut buffer = Vec::new();
        let mut cell = None;
        let mut formula = None;
        loop {
            match reader
                .read_event_into(&mut buffer)
                .map_err(|error| PyValueError::new_err(error.to_string()))?
            {
                Event::Start(event) if xml_name(event.name().as_ref(), b"c") => {
                    let reference = xml_event_attribute(&event, b"r").ok_or_else(|| {
                        PyValueError::new_err("formula group: cell has no reference")
                    })?;
                    let (row, column) = cell_position(&reference)?;
                    cell = Some(FormulaXmlCell {
                        row,
                        column,
                        dynamic: xml_event_attribute(&event, b"cm").as_deref() == Some("1"),
                    });
                }
                Event::Start(event) if xml_name(event.name().as_ref(), b"f") => {
                    if cell.is_none() {
                        return Err(PyValueError::new_err(
                            "formula group: formula is outside a cell",
                        ));
                    }
                    formula = Some(FormulaXml {
                        kind: xml_event_attribute(&event, b"t").unwrap_or_default(),
                        range: xml_event_attribute(&event, b"ref"),
                        shared_index: xml_event_attribute(&event, b"si")
                            .map(|index| index.parse::<usize>())
                            .transpose()
                            .map_err(|_| {
                                PyValueError::new_err("formula group: invalid shared index")
                            })?,
                        expression: String::new(),
                    });
                }
                Event::Empty(event) if xml_name(event.name().as_ref(), b"f") => {
                    let cell = cell.as_ref().ok_or_else(|| {
                        PyValueError::new_err("formula group: formula is outside a cell")
                    })?;
                    append_formula_group(
                        sheet,
                        cell,
                        FormulaXml {
                            kind: xml_event_attribute(&event, b"t").unwrap_or_default(),
                            range: xml_event_attribute(&event, b"ref"),
                            shared_index: xml_event_attribute(&event, b"si")
                                .map(|index| index.parse::<usize>())
                                .transpose()
                                .map_err(|_| {
                                    PyValueError::new_err("formula group: invalid shared index")
                                })?,
                            expression: String::new(),
                        },
                        &mut groups,
                        &mut shared,
                    )?;
                }
                Event::Text(event) if formula.is_some() => {
                    formula
                        .as_mut()
                        .expect("formula is checked")
                        .expression
                        .push_str(&xml_unescape(&String::from_utf8_lossy(event.as_ref())));
                }
                Event::CData(event) if formula.is_some() => {
                    formula
                        .as_mut()
                        .expect("formula is checked")
                        .expression
                        .push_str(&String::from_utf8_lossy(event.as_ref()));
                }
                Event::End(event) if xml_name(event.name().as_ref(), b"f") => {
                    let formula = formula.take().ok_or_else(|| {
                        PyValueError::new_err("formula group: formula end without start")
                    })?;
                    let cell = cell.as_ref().ok_or_else(|| {
                        PyValueError::new_err("formula group: formula is outside a cell")
                    })?;
                    append_formula_group(sheet, cell, formula, &mut groups, &mut shared)?;
                }
                Event::End(event) if xml_name(event.name().as_ref(), b"c") => cell = None,
                Event::Eof => {
                    if cell.is_some() || formula.is_some() {
                        return Err(PyValueError::new_err("formula group: unterminated cell"));
                    }
                    break;
                }
                _ => {}
            }
            buffer.clear();
        }
        for (_, ((anchor_row, anchor_column), reference_range, expression)) in shared {
            let (first_row, first_column, last_row, last_column) =
                cell_range_or_cell(&reference_range)?;
            let expression = if expression.starts_with('=') {
                expression
            } else {
                format!("={expression}")
            };
            for row in first_row..=last_row {
                for column in first_column..=last_column {
                    let formula = translate_formula(
                        &expression,
                        row as isize - anchor_row as isize,
                        column as isize - anchor_column as isize,
                    )
                    .map_err(PyValueError::new_err)?;
                    values.insert((sheet, row, column), CellValue::Formula(formula));
                }
            }
            groups.push(FormulaGroup {
                sheet,
                first_row,
                first_column,
                last_row,
                last_column,
                anchor: (anchor_row, anchor_column),
                kind: FormulaGroupKind::Shared,
            });
        }
    }
    Ok(groups)
}

fn read_formula_caches(
    bytes: &[u8],
    parts: &[String],
) -> PyResult<HashMap<(usize, usize, usize), CachedValue>> {
    let mut archive = ZipArchive::new(Cursor::new(bytes))
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    let mut caches = HashMap::new();
    for (sheet, part) in parts.iter().enumerate() {
        let xml = zip_text(&mut archive, part)?;
        let mut reader = XmlReader::from_str(&xml);
        reader.config_mut().trim_text(false);
        let mut buffer = Vec::new();
        let mut cell = None;
        let mut formula = false;
        let mut has_value = false;
        let mut in_value = false;
        let mut text = String::new();
        loop {
            match reader
                .read_event_into(&mut buffer)
                .map_err(|error| PyValueError::new_err(error.to_string()))?
            {
                Event::Start(event) if xml_name(event.name().as_ref(), b"c") => {
                    let reference = xml_event_attribute(&event, b"r").ok_or_else(|| {
                        PyValueError::new_err("formula cache: cell has no reference")
                    })?;
                    cell = Some((
                        cell_position(&reference)?,
                        xml_event_attribute(&event, b"t"),
                    ));
                    formula = false;
                    has_value = false;
                    in_value = false;
                    text.clear();
                }
                Event::Start(event) if xml_name(event.name().as_ref(), b"f") => formula = true,
                Event::Empty(event) if xml_name(event.name().as_ref(), b"f") => formula = true,
                Event::Start(event) if formula && xml_name(event.name().as_ref(), b"v") => {
                    has_value = true;
                    in_value = true;
                }
                Event::Empty(event) if formula && xml_name(event.name().as_ref(), b"v") => {
                    has_value = true;
                }
                Event::Text(event) if in_value => {
                    text.push_str(&xml_unescape(&String::from_utf8_lossy(event.as_ref())));
                }
                Event::CData(event) if in_value => {
                    text.push_str(&String::from_utf8_lossy(event.as_ref()));
                }
                Event::End(event) if xml_name(event.name().as_ref(), b"v") => in_value = false,
                Event::End(event) if xml_name(event.name().as_ref(), b"c") => {
                    if formula && has_value {
                        let ((row, column), kind) = cell.as_ref().expect("cell is set");
                        let value = match kind.as_deref() {
                            Some("str") | Some("inlineStr") => CachedValue::Text(text.clone()),
                            Some("b") => CachedValue::Boolean(text != "0"),
                            Some("e") => excel_error_from_code(&text)
                                .map(CachedValue::Error)
                                .ok_or_else(|| {
                                    PyValueError::new_err("formula cache: invalid error")
                                })?,
                            _ if text.is_empty() => CachedValue::Text(text.clone()),
                            _ => text.parse::<f64>().map(CachedValue::Number).map_err(|_| {
                                PyValueError::new_err("formula cache: invalid number")
                            })?,
                        };
                        caches.insert((sheet, *row, *column), value);
                    }
                    cell = None;
                }
                Event::Eof => break,
                _ => {}
            }
            buffer.clear();
        }
    }
    Ok(caches)
}

fn read_direct_styles(bytes: &[u8], parts: &[String]) -> PyResult<(DirectStyles, CellStyleIds)> {
    let mut archive = ZipArchive::new(Cursor::new(bytes))
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    let xml = zip_text(&mut archive, "xl/styles.xml")?;
    let theme = read_theme_colors(&mut archive)?;
    let styles = read_style_definitions(&xml, &theme)?;
    let mut values = HashMap::new();
    let mut ids = HashMap::new();
    for (sheet, part) in parts.iter().enumerate() {
        let xml = zip_text(&mut archive, part)?;
        for tag in xml_start_tags(&xml, "c") {
            let Some(reference) = xml_attribute(tag, "r") else {
                continue;
            };
            let Some(style_id) =
                xml_attribute(tag, "s").and_then(|value| value.parse::<usize>().ok())
            else {
                continue;
            };
            let (row, column) = cell_position(&reference)?;
            let position = (sheet, row, column);
            ids.insert(position, style_id);
            if let Some(style) = styles.get(style_id) {
                values.insert(position, style.clone());
            }
        }
    }
    Ok((values, ids))
}

fn read_theme_colors(archive: &mut ZipArchive<Cursor<&[u8]>>) -> PyResult<Vec<String>> {
    let mut xml = String::new();
    if let Ok(mut part) = archive.by_name("xl/theme/theme1.xml") {
        part.read_to_string(&mut xml)
            .map_err(|error| PyValueError::new_err(error.to_string()))?;
    }
    Ok([
        "lt1", "dk1", "lt2", "dk2", "accent1", "accent2", "accent3", "accent4", "accent5",
        "accent6", "hlink", "folHlink",
    ]
    .into_iter()
    .map(|name| {
        let start = xml.find(&format!("<a:{name}"))?;
        let end = start + xml[start..].find(&format!("</a:{name}>"))?;
        let color = &xml[start..end];
        let tag = xml_start_tags(color, "a:sysClr")
            .into_iter()
            .next()
            .or_else(|| xml_start_tags(color, "a:srgbClr").into_iter().next())?;
        let value = xml_attribute(tag, "lastClr").or_else(|| xml_attribute(tag, "val"))?;
        normalize_color(&format!("#{value}")).ok()
    })
    .collect::<Option<Vec<_>>>()
    .unwrap_or_default())
}

fn read_style_definitions(xml: &str, theme: &[String]) -> PyResult<Vec<StyleData>> {
    let number_formats = xml_start_tags(xml, "numFmt")
        .into_iter()
        .filter_map(|tag| {
            Some((
                xml_attribute(tag, "numFmtId")?.parse().ok()?,
                xml_attribute(tag, "formatCode")?,
            ))
        })
        .collect::<HashMap<usize, String>>();
    let fonts = xml_section(xml, "fonts")
        .map(|section| {
            xml_elements(section, "font")
                .into_iter()
                .map(|element| read_font(element, theme))
                .collect::<Vec<_>>()
        })
        .unwrap_or_else(|| vec![default_font()]);
    let fills = xml_section(xml, "fills")
        .map(|section| {
            xml_elements(section, "fill")
                .into_iter()
                .map(|element| read_fill(element, theme))
                .collect::<Vec<_>>()
        })
        .unwrap_or_else(|| vec![default_fill()]);
    let borders = xml_section(xml, "borders")
        .map(|section| {
            xml_elements(section, "border")
                .into_iter()
                .map(|element| read_border(element, theme))
                .collect::<Vec<_>>()
        })
        .unwrap_or_else(|| vec![default_border()]);
    Ok(xml_section(xml, "cellXfs")
        .map(|section| {
            xml_elements(section, "xf")
                .into_iter()
                .map(|element| {
                    let tag = xml_start_tags(element, "xf")
                        .into_iter()
                        .next()
                        .unwrap_or("");
                    let number_format = xml_attribute(tag, "numFmtId")
                        .and_then(|value| value.parse::<usize>().ok())
                        .and_then(|id| {
                            number_formats
                                .get(&id)
                                .cloned()
                                .or_else(|| builtin_number_format(id))
                        })
                        .unwrap_or_else(|| "General".to_owned());
                    let font = xml_attribute(tag, "fontId")
                        .and_then(|value| value.parse::<usize>().ok())
                        .and_then(|id| fonts.get(id))
                        .cloned()
                        .unwrap_or_else(default_font);
                    let fill = xml_attribute(tag, "fillId")
                        .and_then(|value| value.parse::<usize>().ok())
                        .and_then(|id| fills.get(id))
                        .cloned()
                        .unwrap_or_else(default_fill);
                    let border = xml_attribute(tag, "borderId")
                        .and_then(|value| value.parse::<usize>().ok())
                        .and_then(|id| borders.get(id))
                        .cloned()
                        .unwrap_or_else(default_border);
                    let alignment = xml_start_tags(element, "alignment")
                        .into_iter()
                        .next()
                        .map(read_alignment)
                        .unwrap_or_else(default_alignment);
                    StyleData {
                        number_format,
                        font,
                        fill,
                        border,
                        alignment,
                    }
                })
                .collect()
        })
        .unwrap_or_else(|| vec![default_style()]))
}

fn builtin_number_format(id: usize) -> Option<String> {
    match id {
        0 => Some("General".to_owned()),
        1 => Some("0".to_owned()),
        2 => Some("0.00".to_owned()),
        3 => Some("#,##0".to_owned()),
        4 => Some("#,##0.00".to_owned()),
        9 => Some("0%".to_owned()),
        10 => Some("0.00%".to_owned()),
        14 => Some("m/d/yy".to_owned()),
        _ => None,
    }
}

fn read_font(element: &str, theme: &[String]) -> FontData {
    let name = xml_start_tags(element, "name")
        .into_iter()
        .next()
        .and_then(|tag| xml_attribute(tag, "val"))
        .unwrap_or_else(|| default_font().name);
    let size = xml_start_tags(element, "sz")
        .into_iter()
        .next()
        .and_then(|tag| xml_attribute(tag, "val"))
        .and_then(|value| value.parse().ok())
        .unwrap_or(11.0);
    let underline = xml_start_tags(element, "u")
        .into_iter()
        .next()
        .map(|tag| xml_attribute(tag, "val").unwrap_or_else(|| "single".to_owned()));
    let (color, source_color) = xml_color(element, theme).unzip();
    FontData {
        name,
        size,
        bold: !xml_start_tags(element, "b").is_empty(),
        italic: !xml_start_tags(element, "i").is_empty(),
        underline,
        strike: !xml_start_tags(element, "strike").is_empty(),
        color,
        source_color,
    }
}

fn read_fill(element: &str, theme: &[String]) -> FillData {
    let pattern = xml_start_tags(element, "patternFill")
        .into_iter()
        .next()
        .and_then(|tag| xml_attribute(tag, "patternType"));
    let (color, source_color) = xml_color(element, theme).unzip();
    FillData {
        color,
        pattern,
        source_color,
    }
}

fn read_border_side(element: &str, name: &str, theme: &[String]) -> BorderSideData {
    let element = xml_elements(element, name).into_iter().next().unwrap_or("");
    let tag = xml_start_tags(element, name)
        .into_iter()
        .next()
        .unwrap_or("");
    let (color, source_color) = xml_color(element, theme).unzip();
    BorderSideData {
        style: xml_attribute(tag, "style"),
        color,
        source_color,
    }
}

fn read_border(element: &str, theme: &[String]) -> BorderData {
    BorderData {
        left: read_border_side(element, "left", theme),
        right: read_border_side(element, "right", theme),
        top: read_border_side(element, "top", theme),
        bottom: read_border_side(element, "bottom", theme),
        diagonal: read_border_side(element, "diagonal", theme),
    }
}

fn read_alignment(tag: &str) -> AlignmentData {
    AlignmentData {
        horizontal: xml_attribute(tag, "horizontal"),
        vertical: xml_attribute(tag, "vertical"),
        wrap: xml_attribute(tag, "wrapText").is_some_and(|value| value != "0"),
        shrink: xml_attribute(tag, "shrinkToFit").is_some_and(|value| value != "0"),
        indent: xml_attribute(tag, "indent")
            .and_then(|value| value.parse().ok())
            .unwrap_or(0),
        rotation: xml_attribute(tag, "textRotation")
            .and_then(|value| value.parse().ok())
            .unwrap_or(0),
    }
}

fn xml_color(element: &str, theme: &[String]) -> Option<(String, String)> {
    xml_start_tags(element, "color")
        .into_iter()
        .next()
        .or_else(|| xml_start_tags(element, "fgColor").into_iter().next())
        .and_then(|tag| {
            let color = xml_attribute(tag, "rgb")
                .and_then(|value| {
                    value
                        .get(value.len().saturating_sub(6)..)
                        .map(str::to_owned)
                })
                .and_then(|value| normalize_color(&format!("#{value}")).ok())
                .or_else(|| {
                    xml_attribute(tag, "theme")
                        .and_then(|value| value.parse::<usize>().ok())
                        .and_then(|index| theme.get(index).cloned())
                })
                .or_else(|| {
                    xml_attribute(tag, "indexed")
                        .and_then(|value| value.parse::<usize>().ok())
                        .and_then(indexed_color)
                })?;
            let color = xml_attribute(tag, "tint")
                .and_then(|value| value.parse::<f64>().ok())
                .map(|tint| tint_color(&color, tint))
                .unwrap_or(color);
            Some((color, tag.to_owned()))
        })
}

fn indexed_color(index: usize) -> Option<String> {
    const COLORS: [&str; 56] = [
        "000000", "FFFFFF", "FF0000", "00FF00", "0000FF", "FFFF00", "FF00FF", "00FFFF", "800000",
        "008000", "000080", "808000", "800080", "008080", "C0C0C0", "808080", "9999FF", "993366",
        "FFFFCC", "CCFFFF", "660066", "FF8080", "0066CC", "CCCCFF", "000080", "FF00FF", "FFFF00",
        "00FFFF", "800080", "800000", "008080", "000000", "0000FF", "00CCFF", "CCFFFF", "CCFFCC",
        "FFFF99", "99CCFF", "FF99CC", "CC99FF", "FFCC99", "3366FF", "33CCCC", "99CC00", "FFCC00",
        "FF9900", "FF6600", "666699", "969696", "003366", "339966", "003300", "333300", "993300",
        "993366", "333399",
    ];
    COLORS
        .get(index.checked_sub(8)?)
        .map(|color| format!("#{color}"))
}

fn tint_color(color: &str, tint: f64) -> String {
    let tint = tint.clamp(-1.0, 1.0);
    let channels = [1, 3, 5]
        .map(|index| u8::from_str_radix(&color[index..index + 2], 16).unwrap() as f64 / 255.0);
    let max = channels.iter().copied().fold(0.0, f64::max);
    let min = channels.iter().copied().fold(1.0, f64::min);
    let mut lightness = (max + min) / 2.0;
    let delta = max - min;
    let saturation = if delta == 0.0 {
        0.0
    } else if lightness < 0.5 {
        delta / (max + min)
    } else {
        delta / (2.0 - max - min)
    };
    let hue = if delta == 0.0 {
        0.0
    } else if max == channels[0] {
        ((channels[1] - channels[2]) / delta).rem_euclid(6.0) / 6.0
    } else if max == channels[1] {
        ((channels[2] - channels[0]) / delta + 2.0) / 6.0
    } else {
        ((channels[0] - channels[1]) / delta + 4.0) / 6.0
    };
    lightness = if tint < 0.0 {
        lightness * (1.0 + tint)
    } else {
        lightness + (1.0 - lightness) * tint
    };
    let q = if lightness < 0.5 {
        lightness * (1.0 + saturation)
    } else {
        lightness + saturation - lightness * saturation
    };
    let p = 2.0 * lightness - q;
    let component = |offset: f64| {
        let value = (hue + offset).rem_euclid(1.0);
        if value < 1.0 / 6.0 {
            p + (q - p) * 6.0 * value
        } else if value < 0.5 {
            q
        } else if value < 2.0 / 3.0 {
            p + (q - p) * (2.0 / 3.0 - value) * 6.0
        } else {
            p
        }
    };
    format!(
        "#{:02X}{:02X}{:02X}",
        (component(1.0 / 3.0) * 255.0).round() as u8,
        (component(0.0) * 255.0).round() as u8,
        (component(-1.0 / 3.0) * 255.0).round() as u8,
    )
}

fn xml_section<'a>(xml: &'a str, name: &str) -> Option<&'a str> {
    let start = xml.find(&format!("<{name}"))?;
    let content = start + xml[start..].find('>')? + 1;
    let end = content + xml[content..].find(&format!("</{name}>"))?;
    Some(&xml[content..end])
}

fn xml_start_tags<'a>(xml: &'a str, name: &str) -> Vec<&'a str> {
    let mut tags = Vec::new();
    let mut cursor = 0;
    let marker = format!("<{name}");
    while let Some(offset) = xml[cursor..].find(&marker) {
        let start = cursor + offset;
        let next = xml.as_bytes().get(start + marker.len()).copied();
        if next.is_none_or(|byte| byte.is_ascii_whitespace() || byte == b'/' || byte == b'>') {
            if let Some(end) = xml[start..].find('>') {
                tags.push(&xml[start..start + end + 1]);
                cursor = start + end + 1;
                continue;
            }
        }
        cursor = start + marker.len();
    }
    tags
}

fn xml_elements<'a>(xml: &'a str, name: &str) -> Vec<&'a str> {
    let mut elements = Vec::new();
    let mut cursor = 0;
    let marker = format!("<{name}");
    while let Some(offset) = xml[cursor..].find(&marker) {
        let start = cursor + offset;
        let Some(tag_end) = xml[start..].find('>') else {
            break;
        };
        let tag_end = start + tag_end + 1;
        if xml[start..tag_end].ends_with("/>") {
            elements.push(&xml[start..tag_end]);
            cursor = tag_end;
            continue;
        }
        let Some(end) = xml[tag_end..].find(&format!("</{name}>")) else {
            cursor = tag_end;
            continue;
        };
        let end = tag_end + end + name.len() + 3;
        elements.push(&xml[start..end]);
        cursor = end;
    }
    elements
}

fn append_formula_group(
    sheet: usize,
    cell: &FormulaXmlCell,
    formula: FormulaXml,
    groups: &mut Vec<FormulaGroup>,
    shared: &mut HashMap<usize, ((usize, usize), String, String)>,
) -> PyResult<()> {
    if formula.kind == "shared" {
        if let (Some(index), Some(range)) = (formula.shared_index, formula.range) {
            if shared
                .insert(index, ((cell.row, cell.column), range, formula.expression))
                .is_some()
            {
                return Err(PyValueError::new_err(
                    "formula group: duplicate shared formula anchor",
                ));
            }
        }
        return Ok(());
    }
    if formula.kind != "array" {
        return Ok(());
    }
    let range = formula
        .range
        .ok_or_else(|| PyValueError::new_err("formula group: array formula has no range"))?;
    let (first_row, first_column, last_row, last_column) = cell_range_or_cell(&range)?;
    if (first_row, first_column) != (cell.row, cell.column) {
        return Err(PyValueError::new_err(
            "formula group: array formula anchor is not the first cell",
        ));
    }
    groups.push(FormulaGroup {
        sheet,
        first_row,
        first_column,
        last_row,
        last_column,
        anchor: (cell.row, cell.column),
        kind: if cell.dynamic {
            FormulaGroupKind::Spill
        } else {
            FormulaGroupKind::Array
        },
    });
    Ok(())
}

fn xml_name(name: &[u8], expected: &[u8]) -> bool {
    name.rsplit(|byte| *byte == b':').next() == Some(expected)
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

fn patch_new_styles(bytes: Vec<u8>, state: &WorkbookState) -> Result<Vec<u8>, String> {
    if state.styles.is_empty() {
        return Ok(bytes);
    }
    let (style_ids, styles_xml) = patch_xlsx_styles(&bytes, state)?;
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
        if name == "xl/styles.xml" {
            contents = styles_xml
                .as_ref()
                .expect("styles are changed")
                .as_bytes()
                .to_vec();
        } else if let Some(sheet) = name
            .strip_prefix("xl/worksheets/sheet")
            .and_then(|name| name.strip_suffix(".xml"))
            .and_then(|name| name.parse::<usize>().ok())
        {
            let mut xml = String::from_utf8(contents).map_err(|error| error.to_string())?;
            for (&(_, row, column), style_id) in style_ids
                .iter()
                .filter(|((index, ..), _)| *index + 1 == sheet)
            {
                set_or_insert_cell_style(
                    &mut xml,
                    &cell_reference(row, column),
                    *style_id,
                    state.date_1904,
                )?;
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

fn set_or_insert_cell_style(
    xml: &mut String,
    reference: &str,
    style_id: usize,
    date_1904: bool,
) -> Result<(), String> {
    if let Some((start, _, _)) = find_cell(xml, reference)? {
        let end = start
            + xml[start..]
                .find('>')
                .ok_or_else(|| "invalid cell".to_owned())?
            + 1;
        let tag = &xml[start..end];
        let replacement = if xml_attribute(tag, "s").is_some() {
            replace_xml_attribute(tag, "s", &style_id.to_string())
        } else {
            let mut replacement = tag.trim_end_matches('>').to_owned();
            replacement.push_str(&format!(" s=\"{style_id}\">"));
            replacement
        };
        xml.replace_range(start..end, &replacement);
    } else {
        patch_cell(
            xml,
            reference,
            &CellValue::Blank,
            Some(style_id),
            date_1904,
            None,
            false,
        )?;
    }
    Ok(())
}

fn patch_new_formula_caches(bytes: Vec<u8>, state: &WorkbookState) -> Result<Vec<u8>, String> {
    if state.formula_caches.is_empty() && state.formula_cache_absent.is_empty() {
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
            for (&(_, row, column), value) in state.values.iter().filter(|(position, value)| {
                position.0 + 1 == sheet
                    && matches!(value, CellValue::Formula(_))
                    && (state.formula_caches.contains_key(position)
                        || state.formula_cache_absent.contains(position))
            }) {
                patch_cell(
                    &mut xml,
                    &cell_reference(row, column),
                    value,
                    None,
                    state.date_1904,
                    state.formula_caches.get(&(sheet - 1, row, column)),
                    state
                        .formula_cache_absent
                        .contains(&(sheet - 1, row, column)),
                )?;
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
    let sheet_parts =
        worksheet_part_paths(origin, &state.worksheets).map_err(|error| error.to_string())?;
    let sheet_indexes = sheet_parts
        .iter()
        .enumerate()
        .map(|(index, part)| (part.as_str(), index))
        .collect::<HashMap<_, _>>();
    let relationship_indexes = sheet_parts
        .iter()
        .enumerate()
        .map(|(index, part)| {
            worksheet_relationship_part(part)
                .map(|relationship| (relationship, index))
                .map_err(|error| error.to_string())
        })
        .collect::<Result<HashMap<_, _>, _>>()?;
    let (style_ids, styles_xml) = patch_xlsx_styles(origin, state)?;
    let (link_ids, mut link_relationships) = patch_xlsx_links(origin, state, &sheet_parts)?;
    let mut cleared_table_parts = cleared_table_parts(origin, state, &sheet_parts)?;
    cleared_table_parts.extend(
        state
            .deleted_tables
            .iter()
            .filter_map(|table| table.part.clone()),
    );
    let deleted_table_relationships = deleted_table_relationships(origin, state, &sheet_parts)?;
    let cleared_pivots = cleared_pivots(origin, state, &sheet_parts)?;
    let cleared_pivot_table_parts = cleared_pivots
        .iter()
        .map(|pivot| pivot.table_part.clone())
        .collect::<HashSet<_>>();
    let cleared_pivot_cache_parts = cleared_pivots
        .iter()
        .filter(|pivot| {
            !state
                .pivots
                .iter()
                .any(|current| current.cache_part == pivot.cache_part)
        })
        .map(|pivot| pivot.cache_part.clone())
        .collect::<HashSet<_>>();
    let cleared_pivot_parts = cleared_pivot_table_parts
        .iter()
        .cloned()
        .chain(cleared_pivot_cache_parts.iter().cloned())
        .chain(
            cleared_pivot_cache_parts
                .iter()
                .filter_map(|part| part_relationship_part(part).ok()),
        )
        .chain(
            cleared_pivots
                .iter()
                .filter(|pivot| cleared_pivot_cache_parts.contains(&pivot.cache_part))
                .flat_map(|pivot| pivot.cache_records.iter().cloned()),
        )
        .collect::<HashSet<_>>();
    let cleared_pivot_cache_ids = pivot_cache_ids(origin, &cleared_pivot_cache_parts)?;
    let table_parts = new_table_parts(origin, state, &sheet_parts, &link_relationships)?;
    let mut archive = ZipArchive::new(Cursor::new(origin)).map_err(|error| error.to_string())?;
    let origin_names = (0..archive.len())
        .map(|index| {
            archive
                .by_index(index)
                .map(|file| file.name().to_owned())
                .map_err(|error| error.to_string())
        })
        .collect::<Result<HashSet<_>, _>>()?;
    let mut output = ZipWriter::new(Cursor::new(Vec::new()));
    let mut written_link_relationships = HashSet::new();
    for index in 0..archive.len() {
        let (name, mut contents) = {
            let mut file = archive.by_index(index).map_err(|error| error.to_string())?;
            let name = file.name().to_owned();
            let mut contents = Vec::new();
            file.read_to_end(&mut contents)
                .map_err(|error| error.to_string())?;
            (name, contents)
        };
        if cleared_table_parts.contains(&name) || cleared_pivot_parts.contains(&name) {
            continue;
        }
        if let Some(&worksheet) = sheet_indexes.get(name.as_str()) {
            let mut xml = String::from_utf8(contents).map_err(|error| error.to_string())?;
            for &(_, row, count) in state
                .row_insertions
                .iter()
                .filter(|(sheet, ..)| *sheet == worksheet)
            {
                insert_xml_rows(&mut xml, row, count)?;
            }
            if state.clear_sheets.contains(&worksheet) {
                clear_sheet_data(&mut xml)?;
                remove_xml_element(&mut xml, "<hyperlinks", "</hyperlinks>");
                remove_xml_element(&mut xml, "<tableParts", "</tableParts>");
                remove_xml_element(&mut xml, "<pivotTableParts", "</pivotTableParts>");
            }
            if state
                .row_insertions
                .iter()
                .any(|(sheet, ..)| *sheet == worksheet)
            {
                for (&(_, row, column), value) in
                    state.values.iter().filter(|((sheet, ..), value)| {
                        *sheet == worksheet && matches!(value, CellValue::Formula(_))
                    })
                {
                    patch_cell(
                        &mut xml,
                        &cell_reference(row, column),
                        value,
                        style_ids.get(&(worksheet, row, column)).copied(),
                        state.date_1904,
                        state.formula_caches.get(&(worksheet, row, column)),
                        state
                            .formula_cache_absent
                            .contains(&(worksheet, row, column)),
                    )?;
                }
            }
            for &(_, row, column) in state
                .template_clears
                .iter()
                .filter(|(index, ..)| *index == worksheet)
            {
                remove_cell(&mut xml, &cell_reference(row, column))?;
                remove_hyperlink(&mut xml, &cell_reference(row, column))?;
            }
            for (&(_, row, column), value) in state
                .patches
                .iter()
                .filter(|((index, ..), _)| *index == worksheet)
            {
                patch_cell(
                    &mut xml,
                    &cell_reference(row, column),
                    value,
                    style_ids.get(&(worksheet, row, column)).copied(),
                    state.date_1904,
                    state.formula_caches.get(&(worksheet, row, column)),
                    state
                        .formula_cache_absent
                        .contains(&(worksheet, row, column)),
                )?;
                match value {
                    CellValue::Link(target) => {
                        let link = if target.url.starts_with('#') {
                            format!("location=\"{}\"", xml_escape_attribute(&target.url))
                        } else {
                            let id = link_ids
                                .get(&(worksheet, row, column))
                                .ok_or_else(|| "missing hyperlink relationship".to_owned())?;
                            format!("r:id=\"{id}\"")
                        };
                        patch_hyperlink(&mut xml, &cell_reference(row, column), &link)?;
                    }
                    _ => remove_hyperlink(&mut xml, &cell_reference(row, column))?,
                }
            }
            for (&(_, row, column), _) in state
                .styles
                .iter()
                .filter(|((index, ..), _)| *index == worksheet)
            {
                set_or_insert_cell_style(
                    &mut xml,
                    &cell_reference(row, column),
                    *style_ids
                        .get(&(worksheet, row, column))
                        .expect("changed style has an id"),
                    state.date_1904,
                )?;
            }
            for &(_, row, column) in state
                .clears
                .iter()
                .filter(|(index, ..)| *index == worksheet)
            {
                remove_cell(&mut xml, &cell_reference(row, column))?;
            }
            patch_layout(
                &mut xml,
                worksheet,
                &state.column_widths,
                &state.row_heights,
                &state.freeze_panes,
                state.clear_sheets.contains(&worksheet),
            )?;
            remove_merge_interior_cells(&mut xml, worksheet, &state.merges)?;
            patch_merges(&mut xml, worksheet, &state.merges);
            if let Some(ids) = deleted_table_relationships.get(&worksheet) {
                remove_table_parts(&mut xml, ids)?;
            }
            add_table_parts(
                &mut xml,
                table_parts
                    .iter()
                    .filter(|part| part.table.sheet == worksheet),
            )?;
            contents = xml.into_bytes();
        } else if name == "[Content_Types].xml"
            && (!cleared_table_parts.is_empty()
                || !cleared_pivot_parts.is_empty()
                || !table_parts.is_empty())
        {
            let mut xml = String::from_utf8(contents).map_err(|error| error.to_string())?;
            for table in &cleared_table_parts {
                remove_xml_element(&mut xml, &format!("<Override PartName=\"/{table}\""), "/>");
            }
            for part in &cleared_pivot_parts {
                remove_xml_element(&mut xml, &format!("<Override PartName=\"/{part}\""), "/>");
            }
            add_table_content_types(&mut xml, &table_parts)?;
            contents = xml.into_bytes();
        } else if name == "xl/styles.xml" {
            if let Some(styles_xml) = &styles_xml {
                contents = styles_xml.as_bytes().to_vec();
            }
        } else if let Some(&worksheet) = relationship_indexes.get(&name) {
            if state.clear_sheets.contains(&worksheet)
                || link_relationships.contains_key(&worksheet)
                || table_parts.iter().any(|part| part.table.sheet == worksheet)
                || deleted_table_relationships.contains_key(&worksheet)
            {
                let mut relationships = match link_relationships.get(&worksheet) {
                    Some(relationships) => relationships.clone(),
                    None => String::from_utf8(contents).map_err(|error| error.to_string())?,
                };
                if state.clear_sheets.contains(&worksheet) {
                    remove_table_relationships(&mut relationships)?;
                    remove_pivot_relationships(&mut relationships)?;
                }
                if let Some(ids) = deleted_table_relationships.get(&worksheet) {
                    remove_relationship_ids(&mut relationships, ids)?;
                }
                add_table_relationships(
                    &mut relationships,
                    table_parts
                        .iter()
                        .filter(|part| part.table.sheet == worksheet),
                )?;
                contents = relationships.as_bytes().to_vec();
                if link_relationships.contains_key(&worksheet) {
                    written_link_relationships.insert(worksheet);
                }
            }
        } else if name == "xl/_rels/workbook.xml.rels" && !cleared_pivot_cache_parts.is_empty() {
            let mut xml = String::from_utf8(contents).map_err(|error| error.to_string())?;
            remove_relationship_targets(
                &mut xml,
                &cleared_pivot_cache_parts
                    .iter()
                    .map(String::as_str)
                    .collect::<HashSet<_>>(),
                "xl",
            )?;
            contents = xml.into_bytes();
        } else if name == "xl/workbook.xml" && !cleared_pivot_cache_ids.is_empty() {
            let mut xml = String::from_utf8(contents).map_err(|error| error.to_string())?;
            remove_pivot_cache_entries(&mut xml, &cleared_pivot_cache_ids)?;
            contents = xml.into_bytes();
        } else if name.starts_with("xl/pivotCache/pivotCacheDefinition") && name.ends_with(".xml") {
            let mut xml = String::from_utf8(contents).map_err(|error| error.to_string())?;
            let start = xml
                .find("<pivotCacheDefinition")
                .ok_or_else(|| "invalid pivot cache definition".to_owned())?;
            let end = xml[start..]
                .find('>')
                .map(|end| start + end + 1)
                .ok_or_else(|| "invalid pivot cache definition".to_owned())?;
            let tag = replace_xml_attribute(&xml[start..end], "refreshOnLoad", "1");
            xml.replace_range(start..end, &tag);
            for (old, new) in &state.pivot_renames {
                xml = xml.replace(
                    &format!("name=\"{}\"", xml_escape(old)),
                    &format!("name=\"{}\"", xml_escape(new)),
                );
            }
            contents = xml.into_bytes();
        } else if let Some(table) = state
            .tables
            .iter()
            .find(|table| table.part.as_deref() == Some(&name) && table.dirty)
        {
            let mut xml = String::from_utf8(contents).map_err(|error| error.to_string())?;
            patch_table_xml(&mut xml, table)?;
            contents = xml.into_bytes();
        }
        output
            .start_file(name, SimpleFileOptions::default())
            .map_err(|error| error.to_string())?;
        output
            .write_all(&contents)
            .map_err(|error| error.to_string())?;
    }
    for (sheet, sheet_part) in sheet_parts.iter().enumerate() {
        let relationship =
            worksheet_relationship_part(sheet_part).map_err(|error| error.to_string())?;
        if !origin_names.contains(&relationship)
            && (link_relationships.contains_key(&sheet)
                || table_parts.iter().any(|part| part.table.sheet == sheet))
        {
            let mut relationships = link_relationships.remove(&sheet).unwrap_or_else(|| {
                String::from(
                    "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\"></Relationships>",
                )
            });
            add_table_relationships(
                &mut relationships,
                table_parts.iter().filter(|part| part.table.sheet == sheet),
            )?;
            output
                .start_file(relationship, SimpleFileOptions::default())
                .map_err(|error| error.to_string())?;
            output
                .write_all(relationships.as_bytes())
                .map_err(|error| error.to_string())?;
        }
    }
    for (sheet, relationships) in link_relationships {
        if !written_link_relationships.contains(&sheet) {
            output
                .start_file(
                    worksheet_relationship_part(&sheet_parts[sheet])
                        .map_err(|error| error.to_string())?,
                    SimpleFileOptions::default(),
                )
                .map_err(|error| error.to_string())?;
            output
                .write_all(relationships.as_bytes())
                .map_err(|error| error.to_string())?;
        }
    }
    for part in &table_parts {
        output
            .start_file(&part.part, SimpleFileOptions::default())
            .map_err(|error| error.to_string())?;
        output
            .write_all(table_xml(&part.table, part.id).as_bytes())
            .map_err(|error| error.to_string())?;
    }
    output
        .finish()
        .map(|cursor| cursor.into_inner())
        .map_err(|error| error.to_string())
}

fn patch_new_table_parts(bytes: Vec<u8>, state: &WorkbookState) -> Result<Vec<u8>, String> {
    if state.tables.is_empty() {
        return Ok(bytes);
    }
    let mut state = state.clone();
    let mut indexes = (0..state.tables.len()).collect::<Vec<_>>();
    indexes.sort_by_key(|index| (state.tables[*index].sheet, *index));
    for (id, index) in indexes.into_iter().enumerate() {
        let table = &mut state.tables[index];
        table.part = Some(format!("xl/tables/table{}.xml", id + 1));
        table.dirty = true;
    }
    state.values.clear();
    state.patches.clear();
    state.styles.clear();
    state.column_widths.clear();
    state.row_heights.clear();
    state.freeze_panes.clear();
    state.merges.clear();
    state.row_insertions.clear();
    state.clears.clear();
    state.clear_sheets.clear();
    patch_xlsx(&bytes, &state)
}

fn cleared_table_parts(
    origin: &[u8],
    state: &WorkbookState,
    sheet_parts: &[String],
) -> Result<HashSet<String>, String> {
    let mut archive = ZipArchive::new(Cursor::new(origin)).map_err(|error| error.to_string())?;
    let mut parts = HashSet::new();
    for sheet in &state.clear_sheets {
        let sheet_part = &sheet_parts[*sheet];
        let worksheet = zip_text(&mut archive, sheet_part).map_err(|error| error.to_string())?;
        let relationships = zip_text(
            &mut archive,
            &worksheet_relationship_part(sheet_part).map_err(|error| error.to_string())?,
        )
        .unwrap_or_default();
        for table in worksheet.split("<tablePart ").skip(1) {
            let Some(id) = xml_attribute(table, "r:id") else {
                continue;
            };
            let Some(target) = relationship_target(&relationships, &id) else {
                continue;
            };
            let (directory, _) = sheet_part
                .rsplit_once('/')
                .ok_or_else(|| "invalid worksheet part".to_owned())?;
            parts.insert(normalize_part(directory, &target));
        }
    }
    Ok(parts)
}

fn deleted_table_relationships(
    origin: &[u8],
    state: &WorkbookState,
    sheet_parts: &[String],
) -> Result<HashMap<usize, HashSet<String>>, String> {
    let mut archive = ZipArchive::new(Cursor::new(origin)).map_err(|error| error.to_string())?;
    let mut deleted = HashMap::<usize, HashSet<String>>::new();
    for table in &state.deleted_tables {
        let Some(part) = &table.part else {
            continue;
        };
        let sheet_part = &sheet_parts[table.sheet];
        let relationships = zip_text(
            &mut archive,
            &worksheet_relationship_part(sheet_part).map_err(|error| error.to_string())?,
        )
        .unwrap_or_default();
        let (directory, _) = sheet_part
            .rsplit_once('/')
            .ok_or_else(|| "invalid worksheet part".to_owned())?;
        let ids = relationships
            .split("<Relationship ")
            .filter_map(|relationship| {
                let target = xml_attribute(relationship, "Target")?;
                (normalize_part(directory, &target) == *part)
                    .then(|| xml_attribute(relationship, "Id"))
                    .flatten()
            })
            .collect::<HashSet<_>>();
        if !ids.is_empty() {
            deleted.entry(table.sheet).or_default().extend(ids);
        }
    }
    Ok(deleted)
}

fn cleared_pivots(
    origin: &[u8],
    state: &WorkbookState,
    sheet_parts: &[String],
) -> Result<Vec<PivotData>, String> {
    read_pivots(origin, &state.worksheets, sheet_parts)
        .map_err(|error| error.to_string())
        .map(|pivots| {
            pivots
                .into_iter()
                .filter(|pivot| {
                    !state
                        .pivots
                        .iter()
                        .any(|current| current.table_part == pivot.table_part)
                })
                .collect()
        })
}

fn pivot_cache_ids(
    origin: &[u8],
    cache_parts: &HashSet<String>,
) -> Result<HashSet<String>, String> {
    if cache_parts.is_empty() {
        return Ok(HashSet::new());
    }
    let mut archive = ZipArchive::new(Cursor::new(origin)).map_err(|error| error.to_string())?;
    let relationships =
        zip_text(&mut archive, "xl/_rels/workbook.xml.rels").map_err(|error| error.to_string())?;
    Ok(relationships
        .split("<Relationship ")
        .filter_map(|relationship| {
            let target = xml_attribute(relationship, "Target")?;
            cache_parts
                .contains(&normalize_part("xl", &target))
                .then(|| xml_attribute(relationship, "Id"))
                .flatten()
        })
        .collect())
}

fn new_table_parts(
    origin: &[u8],
    state: &WorkbookState,
    sheet_parts: &[String],
    link_relationships: &LinkRelationshipParts,
) -> Result<Vec<TablePart>, String> {
    let mut archive = ZipArchive::new(Cursor::new(origin)).map_err(|error| error.to_string())?;
    let mut names = HashSet::new();
    for index in 0..archive.len() {
        names.insert(
            archive
                .by_index(index)
                .map_err(|error| error.to_string())?
                .name()
                .to_owned(),
        );
    }
    let mut relationship_ids = HashMap::new();
    for (sheet, sheet_part) in sheet_parts.iter().enumerate() {
        let relationships = match link_relationships.get(&sheet) {
            Some(relationships) => relationships.clone(),
            None => zip_text(
                &mut archive,
                &worksheet_relationship_part(sheet_part).map_err(|error| error.to_string())?,
            )
            .unwrap_or_default(),
        };
        let next = relationships
            .split("<Relationship ")
            .filter_map(|relationship| xml_attribute(relationship, "Id"))
            .filter_map(|id| id.strip_prefix("rId")?.parse::<usize>().ok())
            .max()
            .unwrap_or(0);
        relationship_ids.insert(sheet, next);
    }
    let mut table_ids = names
        .iter()
        .filter(|name| name.starts_with("xl/tables/") && name.ends_with(".xml"))
        .filter_map(|name| zip_text(&mut archive, name).ok())
        .filter_map(|xml| {
            xml.split("<table ")
                .nth(1)
                .and_then(|tag| xml_attribute(tag, "id"))
                .and_then(|id| id.parse::<usize>().ok())
        })
        .collect::<HashSet<_>>();
    let mut number = 1;
    let mut id = 1;
    let mut parts = Vec::new();
    for table in state.tables.iter().filter(|table| table.part.is_none()) {
        while names.contains(&format!("xl/tables/table{number}.xml")) {
            number += 1;
        }
        let part = format!("xl/tables/table{number}.xml");
        names.insert(part.clone());
        while table_ids.contains(&id) {
            id += 1;
        }
        table_ids.insert(id);
        let relationship_id = relationship_ids
            .get_mut(&table.sheet)
            .ok_or_else(|| "invalid table worksheet".to_owned())?;
        *relationship_id += 1;
        parts.push(TablePart {
            table: table.clone(),
            target: relative_part(&sheet_parts[table.sheet], &part)?,
            part,
            relationship_id: format!("rId{relationship_id}"),
            id,
        });
        number += 1;
        id += 1;
    }
    Ok(parts)
}

fn add_table_parts<'a>(
    xml: &mut String,
    parts: impl Iterator<Item = &'a TablePart>,
) -> Result<(), String> {
    let parts = parts.collect::<Vec<_>>();
    if parts.is_empty() {
        return Ok(());
    }
    let references = parts
        .iter()
        .map(|part| format!("<tablePart r:id=\"{}\"/>", part.relationship_id))
        .collect::<String>();
    if let Some(start) = xml.find("<tableParts") {
        let tag_end = xml[start..]
            .find('>')
            .map(|end| start + end + 1)
            .ok_or_else(|| "invalid worksheet table parts".to_owned())?;
        let tag = replace_xml_attribute(
            &xml[start..tag_end],
            "count",
            &(xml_attribute(&xml[start..tag_end], "count")
                .and_then(|count| count.parse::<usize>().ok())
                .unwrap_or(0)
                + parts.len())
            .to_string(),
        );
        xml.replace_range(start..tag_end, &tag);
        let end = xml[start + tag.len()..]
            .find("</tableParts>")
            .map(|end| start + tag.len() + end)
            .ok_or_else(|| "invalid worksheet table parts".to_owned())?;
        xml.insert_str(end, &references);
    } else {
        let end = xml
            .rfind("</worksheet>")
            .ok_or_else(|| "invalid worksheet".to_owned())?;
        xml.insert_str(
            end,
            &format!(
                "<tableParts count=\"{}\">{references}</tableParts>",
                parts.len()
            ),
        );
    }
    Ok(())
}

fn add_table_content_types(xml: &mut String, parts: &[TablePart]) -> Result<(), String> {
    if parts.is_empty() {
        return Ok(());
    }
    let end = xml
        .rfind("</Types>")
        .ok_or_else(|| "invalid content types".to_owned())?;
    for part in parts {
        xml.insert_str(
            end,
            &format!(
                "<Override PartName=\"/{}\" ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.table+xml\"/>",
                part.part
            ),
        );
    }
    Ok(())
}

fn add_table_relationships<'a>(
    xml: &mut String,
    parts: impl Iterator<Item = &'a TablePart>,
) -> Result<(), String> {
    let end = xml
        .rfind("</Relationships>")
        .ok_or_else(|| "invalid worksheet relationships".to_owned())?;
    for part in parts {
        xml.insert_str(
            end,
            &format!(
                "<Relationship Id=\"{}\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/table\" Target=\"{}\"/>",
                part.relationship_id, part.target
            ),
        );
    }
    Ok(())
}

fn table_xml(table: &TableData, id: usize) -> String {
    let reference = cell_range_reference(table);
    let columns = table_columns_xml(table);
    let totals = if table.totals.is_some() {
        " totalsRowShown=\"1\""
    } else {
        ""
    };
    let style = table.style.as_ref().map_or_else(String::new, |style| {
        format!(
            "<tableStyleInfo name=\"{}\" showFirstColumn=\"0\" showLastColumn=\"0\" showRowStripes=\"1\" showColumnStripes=\"0\"/>",
            xml_escape_attribute(style)
        )
    });
    format!(
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><table xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\" id=\"{id}\" name=\"{}\" displayName=\"{}\" ref=\"{reference}\"{totals}><autoFilter ref=\"{reference}\"/>{columns}{style}</table>",
        xml_escape_attribute(&table.name),
        xml_escape_attribute(&table.name),
    )
}

fn table_columns_xml(table: &TableData) -> String {
    let columns = table
        .headers
        .iter()
        .enumerate()
        .map(|(index, header)| {
            let total = table
                .totals
                .as_ref()
                .and_then(|totals| totals.get(header))
                .map(|total| format!(" totalsRowFunction=\"{}\"", xml_escape_attribute(total)))
                .unwrap_or_default();
            format!(
                "<tableColumn id=\"{}\" name=\"{}\"{total}/>",
                index + 1,
                xml_escape_attribute(header)
            )
        })
        .collect::<String>();
    format!(
        "<tableColumns count=\"{}\">{columns}</tableColumns>",
        table.headers.len()
    )
}

fn patch_table_xml(xml: &mut String, table: &TableData) -> Result<(), String> {
    let start = xml
        .find("<table ")
        .ok_or_else(|| "invalid table definition".to_owned())?;
    let end = xml[start..]
        .find('>')
        .map(|end| start + end + 1)
        .ok_or_else(|| "invalid table definition".to_owned())?;
    let reference = cell_range_reference(table);
    let mut tag =
        replace_xml_attribute(&xml[start..end], "name", &xml_escape_attribute(&table.name));
    tag = replace_xml_attribute(&tag, "displayName", &xml_escape_attribute(&table.name));
    tag = replace_xml_attribute(&tag, "ref", &reference);
    tag = replace_xml_attribute(
        &tag,
        "totalsRowShown",
        if table.totals.is_some() { "1" } else { "0" },
    );
    xml.replace_range(start..end, &tag);
    if let Some(auto_filter) = xml.find("<autoFilter ") {
        let end = xml[auto_filter..]
            .find('>')
            .map(|end| auto_filter + end + 1)
            .ok_or_else(|| "invalid table auto filter".to_owned())?;
        let tag = replace_xml_attribute(&xml[auto_filter..end], "ref", &reference);
        xml.replace_range(auto_filter..end, &tag);
    } else {
        xml.insert_str(
            start + tag.len(),
            &format!("<autoFilter ref=\"{reference}\"/>"),
        );
    }
    let columns_start = xml
        .find("<tableColumns")
        .ok_or_else(|| "invalid table columns".to_owned())?;
    let columns_end = xml[columns_start..]
        .find("</tableColumns>")
        .map(|end| columns_start + end + "</tableColumns>".len())
        .ok_or_else(|| "invalid table columns".to_owned())?;
    xml.replace_range(columns_start..columns_end, &table_columns_xml(table));
    if let Some(style) = &table.style {
        if let Some(style_start) = xml.find("<tableStyleInfo ") {
            let style_end = xml[style_start..]
                .find('>')
                .map(|end| style_start + end + 1)
                .ok_or_else(|| "invalid table style".to_owned())?;
            let tag = replace_xml_attribute(
                &xml[style_start..style_end],
                "name",
                &xml_escape_attribute(style),
            );
            xml.replace_range(style_start..style_end, &tag);
        } else {
            let end = xml
                .rfind("</table>")
                .ok_or_else(|| "invalid table definition".to_owned())?;
            xml.insert_str(
                end,
                &format!(
                    "<tableStyleInfo name=\"{}\" showFirstColumn=\"0\" showLastColumn=\"0\" showRowStripes=\"1\" showColumnStripes=\"0\"/>",
                    xml_escape_attribute(style)
                ),
            );
        }
    } else {
        remove_xml_element(xml, "<tableStyleInfo ", "/>");
    }
    Ok(())
}

fn remove_table_relationships(xml: &mut String) -> Result<(), String> {
    let mut cursor = 0;
    while let Some(offset) = xml[cursor..].find("<Relationship ") {
        let start = cursor + offset;
        let end = xml[start..]
            .find('>')
            .map(|end| start + end + 1)
            .ok_or_else(|| "invalid worksheet relationships".to_owned())?;
        if xml_attribute(&xml[start..end], "Type").is_some_and(|kind| kind.ends_with("/table")) {
            xml.replace_range(start..end, "");
        } else {
            cursor = end;
        }
    }
    Ok(())
}

fn remove_relationship_ids(xml: &mut String, ids: &HashSet<String>) -> Result<(), String> {
    let mut cursor = 0;
    while let Some(offset) = xml[cursor..].find("<Relationship ") {
        let start = cursor + offset;
        let end = xml[start..]
            .find('>')
            .map(|end| start + end + 1)
            .ok_or_else(|| "invalid worksheet relationships".to_owned())?;
        if xml_attribute(&xml[start..end], "Id").is_some_and(|id| ids.contains(&id)) {
            xml.replace_range(start..end, "");
        } else {
            cursor = end;
        }
    }
    Ok(())
}

fn remove_table_parts(xml: &mut String, ids: &HashSet<String>) -> Result<(), String> {
    let mut cursor = 0;
    while let Some(offset) = xml[cursor..].find("<tablePart ") {
        let start = cursor + offset;
        let end = xml[start..]
            .find('>')
            .map(|end| start + end + 1)
            .ok_or_else(|| "invalid worksheet table parts".to_owned())?;
        if xml_attribute(&xml[start..end], "r:id").is_some_and(|id| ids.contains(&id)) {
            xml.replace_range(start..end, "");
        } else {
            cursor = end;
        }
    }
    let Some(start) = xml.find("<tableParts") else {
        return Ok(());
    };
    let tag_end = xml[start..]
        .find('>')
        .map(|end| start + end + 1)
        .ok_or_else(|| "invalid worksheet table parts".to_owned())?;
    let end = xml[tag_end..]
        .find("</tableParts>")
        .map(|end| tag_end + end + "</tableParts>".len())
        .ok_or_else(|| "invalid worksheet table parts".to_owned())?;
    let count = xml[tag_end..end].matches("<tablePart ").count();
    if count == 0 {
        xml.replace_range(start..end, "");
    } else {
        let tag = replace_xml_attribute(&xml[start..tag_end], "count", &count.to_string());
        xml.replace_range(start..tag_end, &tag);
    }
    Ok(())
}

fn remove_pivot_relationships(xml: &mut String) -> Result<(), String> {
    let mut cursor = 0;
    while let Some(offset) = xml[cursor..].find("<Relationship ") {
        let start = cursor + offset;
        let end = xml[start..]
            .find('>')
            .map(|end| start + end + 1)
            .ok_or_else(|| "invalid worksheet relationships".to_owned())?;
        if xml_attribute(&xml[start..end], "Type").is_some_and(|kind| kind.ends_with("/pivotTable"))
        {
            xml.replace_range(start..end, "");
        } else {
            cursor = end;
        }
    }
    Ok(())
}

fn remove_pivot_cache_entries(xml: &mut String, ids: &HashSet<String>) -> Result<(), String> {
    let mut cursor = 0;
    while let Some(offset) = xml[cursor..].find("<pivotCache ") {
        let start = cursor + offset;
        let end = xml[start..]
            .find('>')
            .map(|end| start + end + 1)
            .ok_or_else(|| "invalid pivot cache definition".to_owned())?;
        if xml_attribute(&xml[start..end], "r:id").is_some_and(|id| ids.contains(&id)) {
            xml.replace_range(start..end, "");
        } else {
            cursor = end;
        }
    }
    if !xml.contains("<pivotCache ") {
        remove_xml_element(xml, "<pivotCaches", "</pivotCaches>");
    }
    Ok(())
}

fn remove_relationship_targets(
    xml: &mut String,
    targets: &HashSet<&str>,
    base: &str,
) -> Result<(), String> {
    let mut cursor = 0;
    while let Some(offset) = xml[cursor..].find("<Relationship ") {
        let start = cursor + offset;
        let end = xml[start..]
            .find('>')
            .map(|end| start + end + 1)
            .ok_or_else(|| "invalid package relationships".to_owned())?;
        if xml_attribute(&xml[start..end], "Target")
            .is_some_and(|target| targets.contains(normalize_part(base, &target).as_str()))
        {
            xml.replace_range(start..end, "");
        } else {
            cursor = end;
        }
    }
    Ok(())
}

fn patch_xlsx_links(
    origin: &[u8],
    state: &WorkbookState,
    sheet_parts: &[String],
) -> Result<(LinkRelationshipIds, LinkRelationshipParts), String> {
    let mut links = state
        .patches
        .iter()
        .filter_map(|(position, value)| match value {
            CellValue::Link(target) if !target.url.starts_with('#') => Some((*position, target)),
            _ => None,
        })
        .collect::<Vec<_>>();
    links.sort_by_key(|(position, _)| *position);
    let mut archive = ZipArchive::new(Cursor::new(origin)).map_err(|error| error.to_string())?;
    let mut ids = HashMap::new();
    let mut parts = HashMap::new();
    for (sheet, group) in &links.into_iter().fold(
        HashMap::<usize, Vec<((usize, usize, usize), &LinkValue)>>::new(),
        |mut groups, (position, target)| {
            groups
                .entry(position.0)
                .or_default()
                .push((position, target));
            groups
        },
    ) {
        let path =
            worksheet_relationship_part(&sheet_parts[*sheet]).map_err(|error| error.to_string())?;
        let mut relationships = String::new();
        if let Ok(mut part) = archive.by_name(&path) {
            part.read_to_string(&mut relationships)
                .map_err(|error| error.to_string())?;
        } else {
            relationships = "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\"></Relationships>".to_owned();
        }
        let mut next_id = relationships
            .split("<Relationship ")
            .filter_map(|relationship| xml_attribute(relationship, "Id"))
            .filter_map(|id| id.strip_prefix("rId")?.parse::<usize>().ok())
            .max()
            .unwrap_or(0)
            + 1;
        for (position, target) in group {
            let id = format!("rId{next_id}");
            next_id += 1;
            append_relationship(
                &mut relationships,
                &format!(
                    "<Relationship Id=\"{id}\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink\" Target=\"{}\" TargetMode=\"External\"/>",
                    xml_escape_attribute(&target.url)
                ),
            )?;
            ids.insert(*position, id);
        }
        parts.insert(*sheet, relationships);
    }
    Ok((ids, parts))
}

fn append_relationship(xml: &mut String, relationship: &str) -> Result<(), String> {
    let end = xml
        .find("</Relationships>")
        .ok_or_else(|| "invalid worksheet relationships".to_owned())?;
    xml.insert_str(end, relationship);
    Ok(())
}

fn patch_xlsx_styles(
    origin: &[u8],
    state: &WorkbookState,
) -> Result<(CellStyleIds, Option<String>), String> {
    if state.styles.is_empty() {
        return Ok((state.source_style_ids.clone(), None));
    }
    let mut archive = ZipArchive::new(Cursor::new(origin)).map_err(|error| error.to_string())?;
    let mut xml = String::new();
    archive
        .by_name("xl/styles.xml")
        .map_err(|error| error.to_string())?
        .read_to_string(&mut xml)
        .map_err(|error| error.to_string())?;
    let mut formats = HashMap::new();
    let mut next_format = 164;
    for tag in xml.split("<numFmt ").skip(1) {
        let tag = tag.split_once('>').map(|(tag, _)| tag).unwrap_or(tag);
        if let Some(id) = xml_attribute(tag, "numFmtId").and_then(|id| id.parse::<usize>().ok()) {
            next_format = next_format.max(id + 1);
        }
    }
    let mut next_font = xml_section_count(&xml, "fonts")?;
    let mut next_fill = xml_section_count(&xml, "fills")?;
    let mut next_border = xml_section_count(&xml, "borders")?;
    let mut next_style = xml_section_count(&xml, "cellXfs")?;
    let mut fonts = HashMap::new();
    let mut fills = HashMap::new();
    let mut borders = HashMap::new();
    let mut styles = HashMap::new();
    let mut style_ids = state.source_style_ids.clone();
    let mut positions = state.styles.iter().collect::<Vec<_>>();
    positions.sort_by_key(|(position, _)| **position);
    for (position, style) in positions {
        let format = if style.number_format == "General" {
            0
        } else if let Some(id) = formats.get(&style.number_format) {
            *id
        } else {
            let id = next_format;
            next_format += 1;
            formats.insert(style.number_format.clone(), id);
            xml_append_to_section(
                &mut xml,
                "numFmts",
                &format!(
                    "<numFmt numFmtId=\"{id}\" formatCode=\"{}\"/>",
                    xml_escape_attribute(&style.number_format)
                ),
            )?;
            id
        };
        let font = if style.font == default_font() {
            0
        } else {
            let key = format!("{:?}", style.font);
            if let Some(id) = fonts.get(&key) {
                *id
            } else {
                let id = next_font;
                next_font += 1;
                fonts.insert(key, id);
                xml_append_to_section(&mut xml, "fonts", &style_font_xml(&style.font))?;
                id
            }
        };
        let fill = style_part_id(
            &mut xml,
            "fills",
            &mut fills,
            &mut next_fill,
            &style.fill,
            &default_fill(),
            style_fill_xml,
        )?;
        let border = style_part_id(
            &mut xml,
            "borders",
            &mut borders,
            &mut next_border,
            &style.border,
            &default_border(),
            style_border_xml,
        )?;
        let key = format!("{format}:{font}:{fill}:{border}:{:?}", style.alignment);
        let style = if let Some(id) = styles.get(&key) {
            *id
        } else {
            let id = next_style;
            next_style += 1;
            styles.insert(key, id);
            xml_append_to_section(
                &mut xml,
                    "cellXfs",
                &format!(
                    "<xf numFmtId=\"{format}\" fontId=\"{font}\" fillId=\"{fill}\" borderId=\"{border}\" xfId=\"0\" applyNumberFormat=\"1\" applyFont=\"1\"{}",
                    style_alignment_xml(&style.alignment)
                ),
            )?;
            id
        };
        style_ids.insert(*position, style);
    }
    Ok((style_ids, Some(xml)))
}

fn style_part_id<T: std::fmt::Debug + PartialEq>(
    xml: &mut String,
    section: &str,
    values: &mut HashMap<String, usize>,
    next_id: &mut usize,
    value: &T,
    default: &T,
    serialize: fn(&T) -> String,
) -> Result<usize, String> {
    if value == default {
        return Ok(0);
    }
    let key = format!("{value:?}");
    if let Some(id) = values.get(&key) {
        return Ok(*id);
    }
    let id = *next_id;
    *next_id += 1;
    values.insert(key, id);
    xml_append_to_section(xml, section, &serialize(value))?;
    Ok(id)
}

fn style_color_xml(color: &Option<String>, source_color: &Option<String>) -> String {
    source_color.clone().unwrap_or_else(|| {
        color
            .as_ref()
            .map(|color| format!("<color rgb=\"FF{}\"/>", &color[1..]))
            .unwrap_or_default()
    })
}

fn style_font_xml(font: &FontData) -> String {
    let bold = if font.bold { "<b/>" } else { "" };
    let italic = if font.italic { "<i/>" } else { "" };
    let underline = font
        .underline
        .as_ref()
        .map(|value| format!("<u val=\"{value}\"/>"))
        .unwrap_or_default();
    let strike = if font.strike { "<strike/>" } else { "" };
    format!(
        "<font><name val=\"{}\"/><sz val=\"{}\"/>{bold}{italic}{underline}{strike}{}</font>",
        xml_escape_attribute(&font.name),
        font.size,
        style_color_xml(&font.color, &font.source_color)
    )
}

fn style_fill_xml(fill: &FillData) -> String {
    match &fill.pattern {
        Some(pattern) => format!("<fill><patternFill patternType=\"{pattern}\">{}<bgColor indexed=\"64\"/></patternFill></fill>", fill.source_color.clone().unwrap_or_else(|| format!("<fgColor rgb=\"FF{}\"/>", &fill.color.as_deref().unwrap_or("#000000")[1..]))),
        None => "<fill><patternFill patternType=\"none\"/></fill>".to_owned(),
    }
}

fn style_border_side_xml(name: &str, side: &BorderSideData) -> String {
    let style = side
        .style
        .as_ref()
        .map(|style| format!(" style=\"{style}\""))
        .unwrap_or_default();
    format!(
        "<{name}{style}>{}</{name}>",
        style_color_xml(&side.color, &side.source_color)
    )
}

fn style_border_xml(border: &BorderData) -> String {
    format!(
        "<border>{}{}{}{}{}{}</border>",
        style_border_side_xml("left", &border.left),
        style_border_side_xml("right", &border.right),
        style_border_side_xml("top", &border.top),
        style_border_side_xml("bottom", &border.bottom),
        style_border_side_xml("diagonal", &border.diagonal),
        ""
    )
}

fn style_alignment_xml(alignment: &AlignmentData) -> String {
    if alignment == &default_alignment() {
        return "/>".to_owned();
    }
    let horizontal = alignment
        .horizontal
        .as_ref()
        .map(|value| format!(" horizontal=\"{value}\""))
        .unwrap_or_default();
    let vertical = alignment
        .vertical
        .as_ref()
        .map(|value| format!(" vertical=\"{value}\""))
        .unwrap_or_default();
    let wrap = if alignment.wrap {
        " wrapText=\"1\""
    } else {
        ""
    };
    let shrink = if alignment.shrink {
        " shrinkToFit=\"1\""
    } else {
        ""
    };
    let indent = if alignment.indent != 0 {
        format!(" indent=\"{}\"", alignment.indent)
    } else {
        String::new()
    };
    let rotation = if alignment.rotation != 0 {
        format!(" textRotation=\"{}\"", alignment.rotation)
    } else {
        String::new()
    };
    format!(" applyAlignment=\"1\"><alignment{horizontal}{vertical}{wrap}{shrink}{indent}{rotation}/></xf>")
}

fn xml_section_count(xml: &str, section: &str) -> Result<usize, String> {
    let marker = format!("<{section}");
    let start = xml
        .find(&marker)
        .ok_or_else(|| format!("invalid styles.xml: missing {section}"))?;
    let end = xml[start..]
        .find('>')
        .map(|end| start + end + 1)
        .ok_or_else(|| format!("invalid styles.xml: invalid {section}"))?;
    xml_attribute(&xml[start..end], "count")
        .and_then(|count| count.parse().ok())
        .ok_or_else(|| format!("invalid styles.xml: missing {section} count"))
}

fn xml_append_to_section(xml: &mut String, section: &str, child: &str) -> Result<(), String> {
    let marker = format!("<{section}");
    if section == "numFmts" && !xml.contains(&marker) {
        let fonts = xml
            .find("<fonts")
            .ok_or_else(|| "invalid styles.xml: missing fonts".to_owned())?;
        xml.insert_str(fonts, &format!("<numFmts count=\"1\">{child}</numFmts>"));
        return Ok(());
    }
    let start = xml
        .find(&marker)
        .ok_or_else(|| format!("invalid styles.xml: missing {section}"))?;
    let tag_end = xml[start..]
        .find('>')
        .map(|end| start + end + 1)
        .ok_or_else(|| format!("invalid styles.xml: invalid {section}"))?;
    let count = xml_attribute(&xml[start..tag_end], "count")
        .and_then(|count| count.parse::<usize>().ok())
        .ok_or_else(|| format!("invalid styles.xml: missing {section} count"))?;
    let tag = replace_xml_attribute(&xml[start..tag_end], "count", &(count + 1).to_string());
    xml.replace_range(start..tag_end, &tag);
    let end_marker = format!("</{section}>");
    let end = xml
        .find(&end_marker)
        .ok_or_else(|| format!("invalid styles.xml: missing {section} end"))?;
    xml.insert_str(end, child);
    Ok(())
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

fn patch_cell(
    xml: &mut String,
    reference: &str,
    value: &CellValue,
    style_id: Option<usize>,
    date_1904: bool,
    formula_cache: Option<&CachedValue>,
    formula_cache_absent: bool,
) -> Result<(), String> {
    let existing = find_cell(xml, reference)?;
    let style = style_id
        .map(|style| format!(" s=\"{style}\""))
        .or_else(|| {
            existing
                .as_ref()
                .and_then(|(_, _, style)| style.as_ref())
                .map(|style| format!(" s=\"{style}\""))
        })
        .unwrap_or_default();
    let replacement = match value {
        CellValue::Text(value) => format!(
            "<c r=\"{reference}\"{style} t=\"inlineStr\"><is>{}</is></c>",
            inline_text(value)
        ),
        CellValue::Number(value) => format!("<c r=\"{reference}\"{style}><v>{value}</v></c>"),
        CellValue::Boolean(value) => format!(
            "<c r=\"{reference}\"{style} t=\"b\"><v>{}</v></c>",
            usize::from(*value)
        ),
        CellValue::Blank => format!("<c r=\"{reference}\"{style}/>"),
        CellValue::Date(value) => format!(
            "<c r=\"{reference}\"{style}><v>{}</v></c>",
            date_to_serial(value, date_1904)
        ),
        CellValue::DateTime(value) => format!(
            "<c r=\"{reference}\"{style}><v>{}</v></c>",
            datetime_to_serial(value, date_1904)
        ),
        CellValue::Formula(value) => {
            let (kind, cache) = match formula_cache {
                Some(CachedValue::Text(value)) => {
                    (" t=\"str\"", format!("<v>{}</v>", xml_escape(value)))
                }
                Some(CachedValue::Number(value)) => ("", format!("<v>{value}</v>")),
                Some(CachedValue::Boolean(value)) => {
                    (" t=\"b\"", format!("<v>{}</v>", usize::from(*value)))
                }
                Some(CachedValue::Error(value)) => (" t=\"e\"", format!("<v>{value}</v>")),
                None if formula_cache_absent => ("", String::new()),
                None => ("", "<v>0</v>".to_owned()),
            };
            format!(
                "<c r=\"{reference}\"{style}{kind}><f>{}</f>{cache}</c>",
                xml_escape(value.trim_start_matches('='))
            )
        }
        CellValue::Link(value) => format!(
            "<c r=\"{reference}\"{style} t=\"inlineStr\"><is>{}</is></c>",
            inline_text(value.display_text.as_deref().unwrap_or(&value.url))
        ),
        CellValue::Error(value) => {
            format!("<c r=\"{reference}\"{style} t=\"e\"><v>{value}</v></c>")
        }
    };
    if let Some((start, end, _)) = existing {
        xml.replace_range(start..end, &replacement);
    } else if !matches!(value, CellValue::Blank) || !style.is_empty() {
        insert_cell(xml, reference, &replacement)?;
    }
    Ok(())
}

fn find_cell(xml: &str, reference: &str) -> Result<Option<(usize, usize, Option<String>)>, String> {
    let mut cursor = 0;
    while let Some(offset) = xml[cursor..].find("<c") {
        let start = cursor + offset;
        if !xml
            .as_bytes()
            .get(start + 2)
            .is_some_and(u8::is_ascii_whitespace)
        {
            cursor = start + 2;
            continue;
        }
        let tag_end = xml[start..]
            .find('>')
            .map(|end| start + end)
            .ok_or_else(|| format!("invalid cell: {reference}"))?;
        let tag = &xml[start..=tag_end];
        if xml_attribute(tag, "r").as_deref() == Some(reference) {
            let end = if tag.ends_with("/>") {
                tag_end + 1
            } else {
                xml[tag_end..]
                    .find("</c>")
                    .map(|end| tag_end + end + 4)
                    .ok_or_else(|| format!("invalid cell: {reference}"))?
            };
            return Ok(Some((start, end, xml_attribute(tag, "s"))));
        }
        cursor = tag_end + 1;
    }
    Ok(None)
}

fn insert_cell(xml: &mut String, reference: &str, cell: &str) -> Result<(), String> {
    let (row, column) = cell_position(reference).map_err(|error| error.to_string())?;
    let row_marker = format!("<row r=\"{}\"", row + 1);
    if let Some(start) = xml.find(&row_marker) {
        let tag_end = xml[start..]
            .find('>')
            .map(|end| start + end)
            .ok_or_else(|| "invalid row".to_owned())?;
        if xml[start..=tag_end].ends_with("/>") {
            let tag = &xml[start..tag_end - 1];
            xml.replace_range(start..=tag_end, &format!("{tag}>{cell}</row>"));
            return Ok(());
        }
        let row_end = xml[tag_end..]
            .find("</row>")
            .map(|end| tag_end + end)
            .ok_or_else(|| "invalid row".to_owned())?;
        let mut cursor = tag_end + 1;
        while let Some(offset) = xml[cursor..row_end].find("<c ") {
            let cell_start = cursor + offset;
            let cell_end = xml[cell_start..row_end]
                .find('>')
                .map(|end| cell_start + end)
                .ok_or_else(|| "invalid cell".to_owned())?;
            if xml_attribute(&xml[cell_start..=cell_end], "r")
                .and_then(|existing| cell_position(&existing).ok())
                .is_some_and(|(_, existing_column)| existing_column > column)
            {
                xml.insert_str(cell_start, cell);
                return Ok(());
            }
            cursor = cell_end + 1;
        }
        xml.insert_str(row_end, cell);
        return Ok(());
    }
    let end = xml
        .find("</sheetData>")
        .ok_or_else(|| "missing sheet data".to_owned())?;
    let mut cursor = xml
        .find("<sheetData")
        .and_then(|start| xml[start..].find('>').map(|offset| start + offset + 1))
        .ok_or_else(|| "missing sheet data".to_owned())?;
    while let Some(offset) = xml[cursor..end].find("<row ") {
        let row_start = cursor + offset;
        let row_end = xml[row_start..end]
            .find('>')
            .map(|offset| row_start + offset)
            .ok_or_else(|| "invalid row".to_owned())?;
        if xml_attribute(&xml[row_start..=row_end], "r")
            .and_then(|existing| existing.parse::<usize>().ok())
            .is_some_and(|existing| existing > row + 1)
        {
            xml.insert_str(row_start, &format!("<row r=\"{}\">{cell}</row>", row + 1));
            return Ok(());
        }
        cursor = row_end + 1;
    }
    xml.insert_str(end, &format!("<row r=\"{}\">{cell}</row>", row + 1));
    Ok(())
}

fn insert_xml_rows(xml: &mut String, row: usize, count: usize) -> Result<(), String> {
    let mut replacements = Vec::new();
    for marker in ["<row", "<c", "<hyperlink"] {
        let mut cursor = 0;
        while let Some(offset) = xml[cursor..].find(marker) {
            let start = cursor + offset;
            if !xml
                .as_bytes()
                .get(start + marker.len())
                .is_some_and(u8::is_ascii_whitespace)
            {
                cursor = start + marker.len();
                continue;
            }
            let end = xml[start..]
                .find('>')
                .map(|offset| start + offset + 1)
                .ok_or_else(|| "invalid worksheet row".to_owned())?;
            let tag = &xml[start..end];
            let reference = xml_attribute(tag, if marker == "<hyperlink" { "ref" } else { "r" });
            let replacement = if marker == "<row" {
                reference
                    .and_then(|value| value.parse::<usize>().ok())
                    .filter(|value| *value > row)
                    .map(|value| replace_xml_attribute(tag, "r", &(value + count).to_string()))
            } else if marker == "<c" {
                reference
                    .and_then(|value| cell_position(&value).ok())
                    .filter(|(value_row, _)| *value_row >= row)
                    .map(|(value_row, column)| {
                        replace_xml_attribute(tag, "r", &cell_reference(value_row + count, column))
                    })
            } else {
                reference.and_then(|value| {
                    cell_position(&value)
                        .map(|(row, column)| (row, column, row, column))
                        .or_else(|_| cell_range(&value))
                        .ok()
                        .map(|(first_row, first_column, last_row, last_column)| {
                            let shift = |value_row| {
                                if value_row >= row {
                                    value_row + count
                                } else {
                                    value_row
                                }
                            };
                            let first = cell_reference(shift(first_row), first_column);
                            let last = cell_reference(shift(last_row), last_column);
                            let reference = if first == last {
                                first
                            } else {
                                format!("{first}:{last}")
                            };
                            replace_xml_attribute(tag, "ref", &reference)
                        })
                })
            };
            if let Some(replacement) = replacement {
                replacements.push((start, end, replacement));
            }
            cursor = end;
        }
    }
    replacements.sort_unstable_by_key(|(start, _, _)| std::cmp::Reverse(*start));
    for (start, end, replacement) in replacements {
        xml.replace_range(start..end, &replacement);
    }
    Ok(())
}

fn patch_hyperlink(xml: &mut String, reference: &str, link: &str) -> Result<(), String> {
    let marker = format!("<hyperlink ref=\"{reference}\"");
    let replacement = format!("<hyperlink ref=\"{reference}\" {link}/>");
    if let Some(start) = xml.find(&marker) {
        let end = xml[start..]
            .find('>')
            .map(|end| start + end + 1)
            .ok_or_else(|| "invalid hyperlink".to_owned())?;
        xml.replace_range(start..end, &replacement);
    } else if let Some(end) = xml.find("</hyperlinks>") {
        xml.insert_str(end, &replacement);
    } else if let Some(end) = xml.find("</worksheet>") {
        xml.insert_str(end, &format!("<hyperlinks>{replacement}</hyperlinks>"));
    } else {
        return Err("invalid worksheet".to_owned());
    }
    Ok(())
}

fn remove_hyperlink(xml: &mut String, reference: &str) -> Result<(), String> {
    let marker = format!("<hyperlink ref=\"{reference}\"");
    let Some(start) = xml.find(&marker) else {
        return Ok(());
    };
    let end = xml[start..]
        .find('>')
        .map(|end| start + end + 1)
        .ok_or_else(|| "invalid hyperlink".to_owned())?;
    xml.replace_range(start..end, "");
    Ok(())
}

fn xml_escape(value: &str) -> String {
    value
        .replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
}

fn xml_escape_attribute(value: &str) -> String {
    xml_escape(value).replace('"', "&quot;")
}

fn inline_text(value: &str) -> String {
    let preserve = (value.trim() != value).then_some(" xml:space=\"preserve\"");
    format!(
        "<t{}>{}</t>",
        preserve.unwrap_or_default(),
        xml_escape(value)
    )
}

fn replace_error_cell(xml: &mut String, reference: &str, error: &str) -> Result<(), String> {
    let (start, end, style) =
        find_cell(xml, reference)?.ok_or_else(|| format!("missing error cell: {reference}"))?;
    let style = style
        .map(|style| format!(" s=\"{style}\""))
        .unwrap_or_default();
    xml.replace_range(
        start..end,
        &format!("<c r=\"{reference}\"{style} t=\"e\"><v>{error}</v></c>"),
    );
    Ok(())
}

fn read_links(bytes: &[u8], sheet_part: &str) -> PyResult<Vec<(usize, usize, String)>> {
    let mut archive = ZipArchive::new(Cursor::new(bytes))
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    let xml = zip_text(&mut archive, sheet_part)?;
    let relationships =
        zip_text(&mut archive, &worksheet_relationship_part(sheet_part)?).unwrap_or_default();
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

fn read_tables(
    bytes: &[u8],
    sheet_parts: &[String],
    source_styles: &DirectStyles,
) -> PyResult<Vec<TableData>> {
    let mut archive = ZipArchive::new(Cursor::new(bytes))
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    let mut tables = Vec::new();
    for (sheet, sheet_part) in sheet_parts.iter().enumerate() {
        let worksheet = zip_text(&mut archive, sheet_part)?;
        let relationships =
            zip_text(&mut archive, &worksheet_relationship_part(sheet_part)?).unwrap_or_default();
        for part in worksheet.split("<tablePart ").skip(1) {
            let Some(id) = xml_attribute(part, "r:id") else {
                continue;
            };
            let Some(target) = relationship_target(&relationships, &id) else {
                continue;
            };
            let (directory, _) = sheet_part
                .rsplit_once('/')
                .ok_or_else(|| PyValueError::new_err("invalid worksheet part"))?;
            let table_xml = zip_text(&mut archive, &normalize_part(directory, &target))?;
            let Some(table_tag) = table_xml.split("<table ").nth(1) else {
                continue;
            };
            let (name, range) = match (
                xml_attribute(table_tag, "displayName"),
                xml_attribute(table_tag, "ref"),
            ) {
                (Some(name), Some(range)) => (name, range),
                _ => continue,
            };
            let (first_row, first_column, last_row, last_column) = cell_range(&range)?;
            let columns = table_xml
                .split("<tableColumn ")
                .skip(1)
                .filter_map(|column| {
                    xml_attribute(column, "name")
                        .map(|name| (name, xml_attribute(column, "totalsRowFunction")))
                })
                .collect::<Vec<_>>();
            let headers = columns
                .iter()
                .map(|(header, _)| header.clone())
                .collect::<Vec<_>>();
            let totals = xml_attribute(table_tag, "totalsRowShown")
                .is_some_and(|shown| shown == "1" || shown.eq_ignore_ascii_case("true"))
                .then(|| {
                    columns
                        .iter()
                        .filter_map(|(header, total)| {
                            total.clone().map(|total| (header.clone(), total))
                        })
                        .collect()
                });
            let column_formats = headers
                .iter()
                .enumerate()
                .filter_map(|(offset, header)| {
                    let formats = (first_row + 1..=last_row - usize::from(totals.is_some()))
                        .filter_map(|row| source_styles.get(&(sheet, row, first_column + offset)))
                        .map(|style| style.number_format.as_str())
                        .collect::<HashSet<_>>();
                    (formats.len() == 1)
                        .then(|| formats.into_iter().next().unwrap().to_owned())
                        .filter(|format| format != "General")
                        .map(|format| (header.clone(), format))
                })
                .collect();
            tables.push(TableData {
                sheet,
                first_row,
                first_column,
                last_row,
                last_column,
                headers,
                name,
                style: table_xml
                    .split("<tableStyleInfo ")
                    .nth(1)
                    .and_then(|style| xml_attribute(style, "name")),
                totals,
                column_formats,
                sort_by: Vec::new(),
                part: Some(normalize_part(directory, &target)),
                dirty: false,
            });
        }
    }
    Ok(tables)
}

fn read_pivots(
    bytes: &[u8],
    worksheets: &[String],
    sheet_parts: &[String],
) -> PyResult<Vec<PivotData>> {
    let mut archive = ZipArchive::new(Cursor::new(bytes))
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    let content_types = zip_text(&mut archive, "[Content_Types].xml")?;
    let workbook_xml = zip_text(&mut archive, "xl/workbook.xml")?;
    let workbook_relationships = zip_text(&mut archive, "xl/_rels/workbook.xml.rels")?;
    let cache_parts = workbook_relationships
        .split("<Relationship ")
        .filter(|relationship| {
            xml_attribute(relationship, "Type")
                .is_some_and(|kind| kind.ends_with("/pivotCacheDefinition"))
        })
        .filter_map(|relationship| {
            Some((
                xml_attribute(relationship, "Id")?,
                normalize_part("xl", &xml_attribute(relationship, "Target")?),
            ))
        })
        .collect::<HashMap<_, _>>();
    let mut caches = HashMap::new();
    for pivot_cache in workbook_xml.split("<pivotCache ").skip(1) {
        let cache_id = xml_attribute(pivot_cache, "cacheId")
            .ok_or_else(|| PyValueError::new_err("invalid Pivot package: cache id"))?;
        let relationship_id = xml_attribute(pivot_cache, "r:id")
            .ok_or_else(|| PyValueError::new_err("invalid Pivot package: cache relationship"))?;
        let cache_part = cache_parts
            .get(&relationship_id)
            .ok_or_else(|| PyValueError::new_err("invalid Pivot package: cache relationship"))?;
        if !has_content_type(
            &content_types,
            cache_part,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.pivotCacheDefinition+xml",
        ) {
            return Err(PyValueError::new_err(
                "invalid Pivot package: cache content type",
            ));
        }
        let cache_xml = zip_text(&mut archive, cache_part)?;
        let source = cache_xml
            .split("<worksheetSource ")
            .nth(1)
            .ok_or_else(|| PyValueError::new_err("invalid Pivot package: worksheet source"))?;
        let source_table = xml_attribute(source, "name");
        let source_range = match (xml_attribute(source, "sheet"), xml_attribute(source, "ref")) {
            (Some(sheet), Some(range)) => {
                let sheet = worksheets
                    .iter()
                    .position(|name| name == &sheet)
                    .ok_or_else(|| PyValueError::new_err("invalid Pivot package: source sheet"))?;
                let (first_row, first_column, last_row, last_column) = cell_range(&range)?;
                Some((sheet, first_row, first_column, last_row, last_column))
            }
            _ => None,
        };
        if source_table.is_none() && source_range.is_none() {
            return Err(PyValueError::new_err(
                "invalid Pivot package: worksheet source",
            ));
        }
        let cache_relationships = zip_text(
            &mut archive,
            &part_relationship_part(cache_part).map_err(PyValueError::new_err)?,
        )
        .unwrap_or_default();
        let cache_records = cache_relationships
            .split("<Relationship ")
            .filter(|relationship| {
                xml_attribute(relationship, "Type")
                    .is_some_and(|kind| kind.ends_with("/pivotCacheRecords"))
            })
            .filter_map(|relationship| xml_attribute(relationship, "Target"))
            .map(|target| {
                let (directory, _) = cache_part.rsplit_once('/').unwrap_or(("", ""));
                normalize_part(directory, &target)
            })
            .collect::<Vec<_>>();
        for records_part in &cache_records {
            if !has_content_type(
                &content_types,
                records_part,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.pivotCacheRecords+xml",
            ) {
                return Err(PyValueError::new_err(
                    "invalid Pivot package: records content type",
                ));
            }
            zip_text(&mut archive, records_part)?;
        }
        caches.insert(
            cache_id,
            (
                source_table,
                source_range,
                cache_part.clone(),
                cache_records,
            ),
        );
    }
    if caches.len() != cache_parts.len() {
        return Err(PyValueError::new_err(
            "invalid Pivot package: cache relationship",
        ));
    }
    let mut pivots = Vec::new();
    let mut used_caches = HashSet::new();
    for (output_sheet, sheet_part) in sheet_parts.iter().enumerate() {
        let sheet_xml = zip_text(&mut archive, sheet_part)?;
        let relationships =
            zip_text(&mut archive, &worksheet_relationship_part(sheet_part)?).unwrap_or_default();
        for pivot_part in sheet_xml.split("<pivotTablePart ").skip(1) {
            let relationship_id = match xml_attribute(pivot_part, "r:id") {
                Some(id) => id,
                None => continue,
            };
            let table_part = relationships
                .split("<Relationship ")
                .find_map(|relationship| {
                    (xml_attribute(relationship, "Id").as_deref() == Some(&relationship_id)
                        && xml_attribute(relationship, "Type")
                            .is_some_and(|kind| kind.ends_with("/pivotTable")))
                    .then(|| xml_attribute(relationship, "Target"))
                    .flatten()
                })
                .map(|target| {
                    let (directory, _) = sheet_part.rsplit_once('/').unwrap_or(("", ""));
                    normalize_part(directory, &target)
                })
                .ok_or_else(|| {
                    PyValueError::new_err("invalid Pivot package: output relationship")
                })?;
            let table_xml = zip_text(&mut archive, &table_part)?;
            if !has_content_type(
                &content_types,
                &table_part,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.pivotTable+xml",
            ) {
                return Err(PyValueError::new_err(
                    "invalid Pivot package: table content type",
                ));
            }
            let location = table_xml
                .split("<location ")
                .nth(1)
                .and_then(|location| xml_attribute(location, "ref"))
                .ok_or_else(|| PyValueError::new_err("invalid Pivot package: output range"))?;
            let output_range = cell_range(&location)?;
            let cache_id = table_xml
                .split("<pivotTableDefinition")
                .nth(1)
                .and_then(|definition| xml_attribute(definition, "cacheId"))
                .ok_or_else(|| PyValueError::new_err("invalid Pivot package: table cache"))?;
            let (source_table, source_range, cache_part, cache_records) = caches
                .get(&cache_id)
                .ok_or_else(|| PyValueError::new_err("invalid Pivot package: table cache"))?;
            used_caches.insert(cache_id);
            pivots.push(PivotData {
                source_table: source_table.clone(),
                source_range: *source_range,
                output_sheet,
                output_range,
                cache_part: cache_part.clone(),
                cache_records: cache_records.clone(),
                table_part,
            });
        }
    }
    if used_caches.len() != caches.len() {
        return Err(PyValueError::new_err(
            "invalid Pivot package: missing output",
        ));
    }
    Ok(pivots)
}

fn has_content_type(xml: &str, part: &str, content_type: &str) -> bool {
    xml.split("<Override ").any(|override_part| {
        xml_attribute(override_part, "PartName").as_deref() == Some(&format!("/{part}"))
            && xml_attribute(override_part, "ContentType").as_deref() == Some(content_type)
    })
}

fn zip_text<R: Read + std::io::Seek>(archive: &mut ZipArchive<R>, name: &str) -> PyResult<String> {
    let mut file = archive
        .by_name(name)
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    let mut bytes = Vec::new();
    file.read_to_end(&mut bytes)
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    String::from_utf8(bytes).map_err(|error| PyValueError::new_err(error.to_string()))
}

fn read_layout(bytes: &[u8], sheet_part: &str) -> PyResult<Layout> {
    let mut archive = ZipArchive::new(Cursor::new(bytes))
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    let xml = zip_text(&mut archive, sheet_part)?;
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

fn read_merges(bytes: &[u8], worksheet: usize, sheet_part: &str) -> PyResult<Vec<Merge>> {
    let mut archive = ZipArchive::new(Cursor::new(bytes))
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    let xml = zip_text(&mut archive, sheet_part)?;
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

fn remove_merge_interior_cells(
    xml: &mut String,
    worksheet: usize,
    merges: &[Merge],
) -> Result<(), String> {
    let references = xml
        .split("<c ")
        .skip(1)
        .filter_map(|cell| xml_attribute(cell, "r"))
        .collect::<Vec<_>>();
    for reference in references {
        let Ok((row, column)) = cell_position(&reference) else {
            continue;
        };
        if merges
            .iter()
            .any(|merge| is_merge_interior(merge, worksheet, row, column))
        {
            remove_cell(xml, &reference)?;
            remove_hyperlink(xml, &reference)?;
        }
    }
    Ok(())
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
        if let Some(start) = xml.find(&marker) {
            let end = xml[start..]
                .find('>')
                .map(|end| start + end + 1)
                .ok_or_else(|| "invalid row".to_owned())?;
            let tag = replace_xml_attribute(&xml[start..end], "ht", &height.to_string());
            let tag = replace_xml_attribute(&tag, "customHeight", "1");
            xml.replace_range(start..end, &tag);
        } else {
            insert_layout_row(xml, row + 1, *height)?;
        }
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

fn insert_layout_row(xml: &mut String, row: usize, height: f64) -> Result<(), String> {
    let row_xml = format!("<row r=\"{row}\" ht=\"{height}\" customHeight=\"1\"></row>");
    let start = xml
        .find("<sheetData")
        .ok_or_else(|| "missing sheet data".to_owned())?;
    let tag_end = xml[start..]
        .find('>')
        .map(|end| start + end)
        .ok_or_else(|| "invalid sheet data".to_owned())?;
    if xml[start..=tag_end].ends_with("/>") {
        let tag = &xml[start..tag_end - 1];
        xml.replace_range(start..=tag_end, &format!("{tag}>{row_xml}</sheetData>"));
        return Ok(());
    }
    let end = xml[tag_end..]
        .find("</sheetData>")
        .map(|end| tag_end + end)
        .ok_or_else(|| "invalid sheet data".to_owned())?;
    let mut cursor = tag_end + 1;
    while let Some(offset) = xml[cursor..end].find("<row ") {
        let row_start = cursor + offset;
        let row_end = xml[row_start..end]
            .find('>')
            .map(|end| row_start + end)
            .ok_or_else(|| "invalid row".to_owned())?;
        if xml_attribute(&xml[row_start..=row_end], "r")
            .and_then(|existing| existing.parse::<usize>().ok())
            .is_some_and(|existing| existing > row)
        {
            xml.insert_str(row_start, &row_xml);
            return Ok(());
        }
        cursor = row_end + 1;
    }
    xml.insert_str(end, &row_xml);
    Ok(())
}

fn clear_sheet_data(xml: &mut String) -> Result<(), String> {
    let start = xml
        .find("<sheetData")
        .ok_or_else(|| "missing sheet data".to_owned())?;
    let tag_end = xml[start..]
        .find('>')
        .map(|end| start + end)
        .ok_or_else(|| "invalid sheet data".to_owned())?;
    let end = if xml[start..=tag_end].ends_with("/>") {
        tag_end + 1
    } else {
        xml[tag_end..]
            .find("</sheetData>")
            .map(|end| tag_end + end + 12)
            .ok_or_else(|| "invalid sheet data".to_owned())?
    };
    xml.replace_range(start..end, "<sheetData></sheetData>");
    Ok(())
}

fn remove_cell(xml: &mut String, reference: &str) -> Result<(), String> {
    let Some((start, end, _)) = find_cell(xml, reference)? else {
        return Ok(());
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
                part: None,
                dirty: true,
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
        materialize_intersecting_write_blocks(
            &mut state,
            self.index,
            first_row,
            first_column,
            last_row,
            last_column,
        );
        if state.tables.iter().any(|table| {
            table.sheet == self.index
                && table.first_row <= last_row
                && first_row <= table.last_row
                && table.first_column <= last_column
                && first_column <= table.last_column
        }) {
            return Err(PyValueError::new_err(
                "merge: range intersects an Excel Table",
            ));
        }
        if state
            .merges
            .iter()
            .any(|existing| merges_intersect(existing, &merge))
        {
            return Err(PyValueError::new_err(
                "merge: range intersects an existing merge",
            ));
        }
        let is_interior = |(sheet, row, column): &(usize, usize, usize)| {
            is_merge_interior(&merge, *sheet, *row, *column)
        };
        state.values.retain(|position, _| !is_interior(position));
        state
            .formula_caches
            .retain(|position, _| !is_interior(position));
        state
            .formula_cache_absent
            .retain(|position| !is_interior(position));
        state.styles.retain(|position, _| !is_interior(position));
        state
            .source_styles
            .retain(|position, _| !is_interior(position));
        state
            .source_style_ids
            .retain(|position, _| !is_interior(position));
        state.merges.push(merge);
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

    fn clear(&self) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        let mut state = self.state.borrow_mut();
        materialize_intersecting_write_blocks(&mut state, self.index, 0, 0, 1_048_575, 16_383);
        state.ensure_formula_groups()?;
        state.validate_formula_group_change(self.index, 0, 0, 1_048_575, 16_383, true)?;
        let cleared_tables = state
            .tables
            .iter()
            .filter(|table| table.sheet == self.index)
            .map(|table| table.name.as_str())
            .collect::<HashSet<_>>();
        if state.pivots.iter().any(|pivot| {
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
        state.values.retain(|(sheet, _, _), _| *sheet != self.index);
        state
            .formula_caches
            .retain(|(sheet, _, _), _| *sheet != self.index);
        state
            .formula_cache_absent
            .retain(|(sheet, _, _)| *sheet != self.index);
        state
            .patches
            .retain(|(sheet, _, _), _| *sheet != self.index);
        state.styles.retain(|(sheet, _, _), _| *sheet != self.index);
        state
            .source_styles
            .retain(|(sheet, _, _), _| *sheet != self.index);
        state
            .source_style_ids
            .retain(|(sheet, _, _), _| *sheet != self.index);
        state.clears.retain(|(sheet, _, _)| *sheet != self.index);
        state
            .column_widths
            .retain(|(sheet, _), _| *sheet != self.index);
        state
            .row_heights
            .retain(|(sheet, _), _| *sheet != self.index);
        state.freeze_panes.remove(&self.index);
        state.merges.retain(|merge| merge.sheet != self.index);
        state.tables.retain(|table| table.sheet != self.index);
        state
            .pivots
            .retain(|pivot| pivot.output_sheet != self.index);
        state.pivot_sources = state
            .pivots
            .iter()
            .filter_map(|pivot| pivot.source_table.clone())
            .collect();
        state
            .formula_groups
            .retain(|group| group.sheet != self.index);
        state.clear_sheets.insert(self.index);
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
        state.ensure_formula_groups()?;
        state.validate_formula_group_change(self.index, row, column, row, column, false)?;
        state.apply_formula_group_change(self.index, row, column, row, column);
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
                part: None,
                dirty: true,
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
                part: None,
                dirty: true,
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

fn scan_batch_rows<R: Read + std::io::Seek>(
    source: R,
    sheet: &str,
    (start_row, start_column, end_column, batch_size, metadata): (usize, usize, usize, usize, bool),
    closed: &AtomicBool,
    sender: &SyncSender<Result<BatchRows, String>>,
) -> Result<(), String> {
    let mut archive = ZipArchive::new(source).map_err(|error| error.to_string())?;
    let (sheet_part, date_1904) = sheet_part(&mut archive, sheet)?;
    let shared_strings = read_shared_strings(&mut archive)?;
    let date_styles = read_date_styles(&mut archive)?;
    let links = if metadata {
        read_links_part(&mut archive, &sheet_part)?
    } else {
        Vec::new()
    };
    let links = links
        .into_iter()
        .map(|(row, column, link)| ((row, column), link))
        .collect::<HashMap<_, _>>();
    let sheet_file = archive
        .by_name(&sheet_part)
        .map_err(|error| error.to_string())?;
    let mut reader = XmlReader::from_reader(BufReader::new(sheet_file));
    reader.config_mut().trim_text(false);
    let mut buffer = Vec::new();
    let mut row_number: usize = 0;
    let mut current_row = None;
    let mut current_cell = None;
    let mut text_target = None;
    let mut shared_formulas = HashMap::new();
    let mut rows = Vec::new();
    let mut next_row = start_row;
    let mut first_row = start_row;
    loop {
        if closed.load(Ordering::Relaxed) {
            return Ok(());
        }
        match reader
            .read_event_into(&mut buffer)
            .map_err(|error| error.to_string())?
        {
            Event::Start(event) => match event.name().as_ref() {
                b"row" => {
                    row_number = xml_event_attribute(&event, b"r")
                        .and_then(|value| value.parse().ok())
                        .unwrap_or(row_number + 1);
                    current_row = Some(HashMap::new());
                }
                b"c" => {
                    let reference = xml_event_attribute(&event, b"r")
                        .ok_or_else(|| "scan_batches: cell without reference".to_owned())?;
                    let (_row, column) =
                        cell_position(&reference).map_err(|error| error.to_string())?;
                    if (start_column..=end_column).contains(&column) {
                        current_cell = Some(XmlCell {
                            row: _row,
                            column,
                            kind: xml_event_attribute(&event, b"t"),
                            style: xml_event_attribute(&event, b"s")
                                .and_then(|value| value.parse().ok()),
                            value: String::new(),
                            formula: None,
                            shared_index: None,
                            text_target: None,
                        });
                    }
                }
                b"f" => {
                    text_target = Some(event.name().as_ref().to_vec());
                    if let Some(cell) = &mut current_cell {
                        cell.formula.get_or_insert_with(String::new);
                        cell.shared_index =
                            xml_event_attribute(&event, b"si").and_then(|value| value.parse().ok());
                        cell.text_target = text_target.clone();
                    }
                }
                b"v" | b"t" => {
                    text_target = Some(event.name().as_ref().to_vec());
                    if let Some(cell) = &mut current_cell {
                        cell.text_target = text_target.clone();
                    }
                }
                _ => {}
            },
            Event::Text(event) => {
                if let (Some(cell), Some(target)) = (&mut current_cell, &text_target) {
                    let text = String::from_utf8_lossy(event.as_ref());
                    if target.as_slice() == b"f" {
                        cell.formula.get_or_insert_with(String::new).push_str(&text);
                    } else if target.as_slice() == b"v" || target.as_slice() == b"t" {
                        cell.value.push_str(&text);
                    }
                }
            }
            Event::CData(event) => {
                if let (Some(cell), Some(target)) = (&mut current_cell, &text_target) {
                    let text = String::from_utf8_lossy(event.as_ref());
                    if target.as_slice() == b"f" {
                        cell.formula.get_or_insert_with(String::new).push_str(&text);
                    } else if target.as_slice() == b"v" || target.as_slice() == b"t" {
                        cell.value.push_str(&text);
                    }
                }
            }
            Event::Empty(event) if event.name().as_ref() == b"f" => {
                if let Some(cell) = &mut current_cell {
                    cell.formula.get_or_insert_with(String::new);
                    cell.shared_index =
                        xml_event_attribute(&event, b"si").and_then(|value| value.parse().ok());
                }
            }
            Event::End(event) => match event.name().as_ref() {
                b"f" | b"v" | b"t" => text_target = None,
                b"c" => {
                    if let Some(cell) = current_cell.take() {
                        let value = xml_batch_cell(
                            cell,
                            &shared_strings,
                            &date_styles,
                            date_1904,
                            &mut shared_formulas,
                        )?;
                        if let Some(row) = &mut current_row {
                            row.insert(value.0, value.1);
                        }
                    }
                }
                b"row" => {
                    let cells = current_row.take().unwrap_or_default();
                    let row = row_number.saturating_sub(1);
                    let values = (start_column..=end_column)
                        .map(|column| {
                            if let Some(link) = links.get(&(row, column)) {
                                link_batch_cell(link)
                            } else {
                                cells.get(&column).cloned().unwrap_or_else(blank_batch_cell)
                            }
                        })
                        .collect::<Vec<_>>();
                    if row + 1 >= start_row && values.iter().any(|cell| cell.kind != "EMPTY") {
                        while next_row < row + 1 {
                            rows.push(blank_batch_row(end_column - start_column + 1));
                            next_row += 1;
                            flush_batch(
                                &mut rows,
                                &mut first_row,
                                next_row,
                                batch_size,
                                closed,
                                sender,
                            )?;
                        }
                        rows.push(values);
                        next_row += 1;
                        flush_batch(
                            &mut rows,
                            &mut first_row,
                            next_row,
                            batch_size,
                            closed,
                            sender,
                        )?;
                    }
                }
                _ => {}
            },
            Event::Eof => break,
            _ => {}
        }
        buffer.clear();
    }
    if !rows.is_empty() && !closed.load(Ordering::Relaxed) {
        send_batch(
            sender,
            closed,
            Ok(BatchRows {
                start_row: first_row,
                rows,
            }),
        );
    }
    Ok(())
}

struct XmlCell {
    row: usize,
    column: usize,
    kind: Option<String>,
    style: Option<usize>,
    value: String,
    formula: Option<String>,
    shared_index: Option<usize>,
    text_target: Option<Vec<u8>>,
}

fn flush_batch(
    rows: &mut Vec<Vec<BatchCell>>,
    first_row: &mut usize,
    next_row: usize,
    batch_size: usize,
    closed: &AtomicBool,
    sender: &SyncSender<Result<BatchRows, String>>,
) -> Result<(), String> {
    if rows.len() == batch_size {
        let batch = BatchRows {
            start_row: *first_row,
            rows: std::mem::take(rows),
        };
        if !send_batch(sender, closed, Ok(batch)) {
            return Err("scan_batches: scanner closed".to_owned());
        }
        *first_row = next_row;
    }
    Ok(())
}

fn send_batch(
    sender: &SyncSender<Result<BatchRows, String>>,
    closed: &AtomicBool,
    value: Result<BatchRows, String>,
) -> bool {
    let mut value = Some(value);
    loop {
        if closed.load(Ordering::Relaxed) {
            return false;
        }
        match sender.try_send(
            value
                .take()
                .expect("batch is retained after a full channel"),
        ) {
            Ok(()) => return true,
            Err(TrySendError::Full(item)) => {
                value = Some(item);
                std::thread::sleep(Duration::from_millis(1));
            }
            Err(TrySendError::Disconnected(_)) => return false,
        }
    }
}

fn blank_batch_row(width: usize) -> Vec<BatchCell> {
    (0..width).map(|_| blank_batch_cell()).collect()
}

fn blank_batch_cell() -> BatchCell {
    BatchCell {
        value: String::new(),
        number: None,
        boolean: None,
        date: None,
        datetime: None,
        formula: None,
        cached_value: None,
        link: None,
        error: None,
        kind: "EMPTY",
    }
}

fn link_batch_cell(link: &str) -> BatchCell {
    BatchCell {
        value: link.to_owned(),
        number: None,
        boolean: None,
        date: None,
        datetime: None,
        formula: None,
        cached_value: None,
        link: Some(LinkValue {
            url: link.to_owned(),
            display_text: None,
        }),
        error: None,
        kind: "LINK",
    }
}

fn xml_batch_cell(
    cell: XmlCell,
    shared_strings: &[String],
    date_styles: &HashMap<usize, bool>,
    date_1904: bool,
    shared_formulas: &mut HashMap<usize, (usize, usize, String)>,
) -> Result<(usize, BatchCell), String> {
    let cached_value = cell
        .formula
        .as_ref()
        .and_then(|_| (!cell.value.is_empty()).then(|| cell.value.clone()));
    if let Some(formula) = cell.formula {
        let formula = xml_unescape(&formula);
        let formula = if formula.is_empty() {
            let (source_row, source_column, source) = shared_formulas
                .get(&cell.shared_index.ok_or("scan_batches: empty formula")?)
                .ok_or("scan_batches: shared formula anchor is missing")?;
            translate_formula(
                source,
                cell.row as isize - *source_row as isize,
                cell.column as isize - *source_column as isize,
            )?
        } else if formula.starts_with('=') {
            formula
        } else {
            format!("={formula}")
        };
        if let Some(index) = cell.shared_index {
            shared_formulas.insert(index, (cell.row, cell.column, formula.clone()));
        }
        return Ok((
            cell.column,
            BatchCell {
                value: formula.clone(),
                number: None,
                boolean: None,
                date: None,
                datetime: None,
                formula: Some(formula),
                cached_value,
                link: None,
                error: None,
                kind: "FORMULA",
            },
        ));
    }
    let kind = cell.kind.as_deref().unwrap_or_default();
    let value = xml_unescape(&cell.value);
    let result = match kind {
        "s" => BatchCell {
            value: shared_strings
                .get(
                    value
                        .parse::<usize>()
                        .map_err(|_| "scan_batches: invalid shared string index")?,
                )
                .cloned()
                .ok_or_else(|| "scan_batches: shared string index out of range".to_owned())?,
            number: None,
            boolean: None,
            date: None,
            datetime: None,
            formula: None,
            cached_value: None,
            link: None,
            error: None,
            kind: "TEXT",
        },
        "b" => BatchCell {
            value: if value == "0" { "FALSE" } else { "TRUE" }.to_owned(),
            number: None,
            boolean: Some(value != "0"),
            date: None,
            datetime: None,
            formula: None,
            cached_value: None,
            link: None,
            error: None,
            kind: "BOOLEAN",
        },
        "e" => BatchCell {
            error: excel_error_from_code(&value),
            value,
            number: None,
            boolean: None,
            date: None,
            datetime: None,
            formula: None,
            cached_value: None,
            link: None,
            kind: "ERROR",
        },
        "inlineStr" | "str" => BatchCell {
            value,
            number: None,
            boolean: None,
            date: None,
            datetime: None,
            formula: None,
            cached_value: None,
            link: None,
            error: None,
            kind: "TEXT",
        },
        _ if value.is_empty() => blank_batch_cell(),
        _ => {
            let number = value
                .parse::<f64>()
                .map_err(|_| "scan_batches: invalid numeric cell")?;
            if let Some(is_datetime) = cell
                .style
                .and_then(|style| date_styles.get(&style))
                .copied()
            {
                let datetime = serial_to_datetime(number, date_1904);
                if let Some(datetime) = datetime {
                    BatchCell {
                        value,
                        number: None,
                        boolean: None,
                        date: (!is_datetime).then(|| datetime.date.clone()),
                        datetime: is_datetime.then_some(datetime),
                        formula: None,
                        cached_value: None,
                        link: None,
                        error: None,
                        kind: if is_datetime { "DATETIME" } else { "DATE" },
                    }
                } else {
                    BatchCell {
                        value,
                        number: Some(number),
                        boolean: None,
                        date: None,
                        datetime: None,
                        formula: None,
                        cached_value: None,
                        link: None,
                        error: None,
                        kind: "NUMBER",
                    }
                }
            } else {
                BatchCell {
                    value,
                    number: Some(number),
                    boolean: None,
                    date: None,
                    datetime: None,
                    formula: None,
                    cached_value: None,
                    link: None,
                    error: None,
                    kind: "NUMBER",
                }
            }
        }
    };
    Ok((cell.column, result))
}

fn xml_event_attribute(event: &BytesStart<'_>, name: &[u8]) -> Option<String> {
    event
        .attributes()
        .filter_map(Result::ok)
        .find(|attribute| attribute.key.as_ref() == name)
        .map(|attribute| xml_unescape(&String::from_utf8_lossy(attribute.value.as_ref())))
}

fn xml_unescape(value: &str) -> String {
    value
        .replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", "\"")
        .replace("&apos;", "'")
}

fn translate_formula(
    formula: &str,
    row_delta: isize,
    column_delta: isize,
) -> Result<String, String> {
    if formula.to_ascii_uppercase().contains("INDIRECT(") || formula.contains('#') {
        return Err("insert_rows: unsupported formula construct".to_owned());
    }
    let bytes = formula.as_bytes();
    let mut output = String::with_capacity(formula.len());
    let mut index = 0;
    while index < bytes.len() {
        if bytes[index] == b'"' {
            let start = index;
            index += 1;
            while index < bytes.len() {
                if bytes[index] == b'"' {
                    index += 1;
                    if index == bytes.len() || bytes[index] != b'"' {
                        break;
                    }
                    index += 1;
                } else {
                    index += 1;
                }
            }
            output.push_str(&formula[start..index]);
            continue;
        }
        let start = index;
        let absolute_column = bytes[index] == b'$';
        if absolute_column {
            index += 1;
        }
        let letters_start = index;
        while index < bytes.len() && bytes[index].is_ascii_uppercase() {
            index += 1;
        }
        let letters_end = index;
        let absolute_row = index < bytes.len() && bytes[index] == b'$';
        if absolute_row {
            index += 1;
        }
        let digits_start = index;
        while index < bytes.len() && bytes[index].is_ascii_digit() {
            index += 1;
        }
        if letters_start == letters_end
            || digits_start == index
            || (start > 0 && (bytes[start - 1].is_ascii_alphanumeric() || bytes[start - 1] == b'_'))
            || (index < bytes.len()
                && (bytes[index].is_ascii_alphanumeric() || bytes[index] == b'_'))
        {
            output.push_str(&formula[start..index.max(start + 1)]);
            index = index.max(start + 1);
            continue;
        }
        let column = cell_position(&format!("{}1", &formula[letters_start..letters_end]))
            .map_err(|error| error.to_string())?
            .1 as isize;
        let row = formula[digits_start..index]
            .parse::<isize>()
            .map_err(|_| "scan_batches: invalid shared formula reference")?
            - 1;
        let column = if absolute_column {
            column
        } else {
            column + column_delta
        };
        let row = if absolute_row { row } else { row + row_delta };
        if row < 0 || column < 0 {
            return Err(
                "scan_batches: shared formula reference moved outside worksheet".to_owned(),
            );
        }
        let reference = cell_reference(row as usize, column as usize);
        if absolute_column {
            output.push('$');
        }
        let split = reference
            .find(|character: char| character.is_ascii_digit())
            .unwrap_or(reference.len());
        output.push_str(&reference[..split]);
        if absolute_row {
            output.push('$');
        }
        output.push_str(&reference[split..]);
    }
    Ok(output)
}

fn sheet_part<R: Read + std::io::Seek>(
    archive: &mut ZipArchive<R>,
    sheet: &str,
) -> Result<(String, bool), String> {
    let workbook = zip_text(archive, "xl/workbook.xml").map_err(|error| error.to_string())?;
    let relation = workbook
        .split("<sheet")
        .skip(1)
        .find_map(|tag| {
            let tag = tag.split_once('>').map(|(tag, _)| tag)?;
            (xml_attribute(tag, "name").is_some_and(|name| xml_unescape(&name) == sheet))
                .then(|| xml_attribute(tag, "r:id"))
                .flatten()
        })
        .ok_or_else(|| format!("scan_batches: worksheet not found: {sheet}"))?;
    let relationships =
        zip_text(archive, "xl/_rels/workbook.xml.rels").map_err(|error| error.to_string())?;
    let target = relationships
        .split("<Relationship")
        .skip(1)
        .find_map(|tag| {
            let tag = tag.split_once('>').map(|(tag, _)| tag)?;
            (xml_attribute(tag, "Id").as_deref() == Some(&relation))
                .then(|| xml_attribute(tag, "Target"))
                .flatten()
        })
        .ok_or_else(|| "scan_batches: worksheet relationship is missing".to_owned())?;
    let date_1904 = workbook_date_1904_xml(&workbook);
    Ok((normalize_part("xl", &target), date_1904))
}

fn worksheet_part_paths(bytes: &[u8], worksheets: &[String]) -> PyResult<Vec<String>> {
    let mut archive = ZipArchive::new(Cursor::new(bytes))
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    worksheets
        .iter()
        .map(|name| {
            sheet_part(&mut archive, name)
                .map(|(part, _)| part)
                .map_err(PyValueError::new_err)
        })
        .collect()
}

fn workbook_date_1904(bytes: &[u8]) -> PyResult<bool> {
    let mut archive = ZipArchive::new(Cursor::new(bytes))
        .map_err(|error| PyValueError::new_err(error.to_string()))?;
    let workbook = zip_text(&mut archive, "xl/workbook.xml")?;
    Ok(workbook_date_1904_xml(&workbook))
}

fn workbook_date_1904_xml(workbook: &str) -> bool {
    workbook
        .split("<workbookPr")
        .nth(1)
        .and_then(|tag| tag.split_once('>').map(|(tag, _)| tag))
        .and_then(|tag| xml_attribute(tag, "date1904"))
        .is_some_and(|value| value == "1" || value.eq_ignore_ascii_case("true"))
}

fn normalize_part(base: &str, target: &str) -> String {
    let mut parts = base.split('/').collect::<Vec<_>>();
    for part in target.split('/') {
        match part {
            "" | "." => {}
            ".." => {
                parts.pop();
            }
            _ => parts.push(part),
        }
    }
    parts.join("/")
}

fn relative_part(from: &str, to: &str) -> Result<String, String> {
    let (directory, _) = from
        .rsplit_once('/')
        .ok_or_else(|| "invalid worksheet part".to_owned())?;
    let from = directory.split('/').collect::<Vec<_>>();
    let to = to.split('/').collect::<Vec<_>>();
    let common = from
        .iter()
        .zip(&to)
        .take_while(|(left, right)| left == right)
        .count();
    let mut path = vec![".."; from.len() - common];
    path.extend_from_slice(&to[common..]);
    Ok(path.join("/"))
}

fn worksheet_relationship_part(sheet_part: &str) -> PyResult<String> {
    part_relationship_part(sheet_part).map_err(PyValueError::new_err)
}

fn part_relationship_part(part: &str) -> Result<String, String> {
    let (directory, name) = part
        .rsplit_once('/')
        .ok_or_else(|| "invalid package part".to_owned())?;
    Ok(format!("{directory}/_rels/{name}.rels"))
}

fn read_links_part<R: Read + std::io::Seek>(
    archive: &mut ZipArchive<R>,
    sheet_part: &str,
) -> Result<Vec<(usize, usize, String)>, String> {
    let relationships = zip_text(
        archive,
        &worksheet_relationship_part(sheet_part).map_err(|error| error.to_string())?,
    )
    .unwrap_or_default();
    let sheet = archive
        .by_name(sheet_part)
        .map_err(|error| error.to_string())?;
    let mut reader = XmlReader::from_reader(BufReader::new(sheet));
    let mut buffer = Vec::new();
    let mut links = Vec::new();
    loop {
        match reader
            .read_event_into(&mut buffer)
            .map_err(|error| error.to_string())?
        {
            Event::Start(event) if event.name().as_ref() == b"hyperlink" => {
                append_link(&mut links, &event, &relationships);
            }
            Event::Empty(event) if event.name().as_ref() == b"hyperlink" => {
                append_link(&mut links, &event, &relationships);
            }
            Event::Eof => return Ok(links),
            _ => {}
        }
        buffer.clear();
    }
}

fn append_link(links: &mut Vec<(usize, usize, String)>, tag: &BytesStart<'_>, relationships: &str) {
    let Some(reference) = xml_event_attribute(tag, b"ref") else {
        return;
    };
    let target = xml_event_attribute(tag, b"location").or_else(|| {
        xml_event_attribute(tag, b"r:id").and_then(|id| relationship_target(relationships, &id))
    });
    let Some(target) = target else {
        return;
    };
    let (first, last) = reference
        .split_once(':')
        .unwrap_or((&reference, &reference));
    if let (Ok((first_row, first_column)), Ok((last_row, last_column))) =
        (cell_position(first), cell_position(last))
    {
        for row in first_row..=last_row {
            for column in first_column..=last_column {
                links.push((row, column, target.clone()));
            }
        }
    }
}

fn read_shared_strings<R: Read + std::io::Seek>(
    archive: &mut ZipArchive<R>,
) -> Result<Vec<String>, String> {
    let xml = match zip_text(archive, "xl/sharedStrings.xml") {
        Ok(xml) => xml,
        Err(_) => return Ok(Vec::new()),
    };
    let mut reader = XmlReader::from_str(&xml);
    reader.config_mut().trim_text(false);
    let mut buffer = Vec::new();
    let mut values = Vec::new();
    let mut value = String::new();
    let mut in_string = false;
    loop {
        match reader
            .read_event_into(&mut buffer)
            .map_err(|error| error.to_string())?
        {
            Event::Start(event) if event.name().as_ref() == b"si" => {
                in_string = true;
                value.clear();
            }
            Event::Text(event) if in_string => {
                value.push_str(&xml_unescape(&String::from_utf8_lossy(event.as_ref())))
            }
            Event::CData(event) if in_string => {
                value.push_str(&xml_unescape(&String::from_utf8_lossy(event.as_ref())))
            }
            Event::End(event) if event.name().as_ref() == b"si" => {
                values.push(value.clone());
                in_string = false;
            }
            Event::Eof => return Ok(values),
            _ => {}
        }
        buffer.clear();
    }
}

fn read_date_styles<R: Read + std::io::Seek>(
    archive: &mut ZipArchive<R>,
) -> Result<HashMap<usize, bool>, String> {
    let xml = match zip_text(archive, "xl/styles.xml") {
        Ok(xml) => xml,
        Err(_) => return Ok(HashMap::new()),
    };
    let mut formats = HashMap::new();
    for tag in xml.split("<numFmt ").skip(1) {
        let tag = tag.split_once('>').map(|(tag, _)| tag).unwrap_or(tag);
        if let (Some(id), Some(code)) = (
            xml_attribute(tag, "numFmtId"),
            xml_attribute(tag, "formatCode"),
        ) {
            formats.insert(id, code);
        }
    }
    let Some((_, xfs)) = xml.split_once("<cellXfs") else {
        return Ok(HashMap::new());
    };
    let xfs = xfs
        .split_once("</cellXfs>")
        .map(|(xfs, _)| xfs)
        .unwrap_or(xfs);
    Ok(xfs
        .split("<xf")
        .skip(1)
        .enumerate()
        .filter_map(|(index, tag)| {
            let tag = tag.split_once('>').map(|(tag, _)| tag).unwrap_or(tag);
            let id = xml_attribute(tag, "numFmtId")?;
            let builtin = id
                .parse::<u32>()
                .is_ok_and(|id| (14..=22).contains(&id) || (45..=47).contains(&id));
            let custom = formats.get(&id).is_some_and(|code| is_date_format(code));
            let is_datetime = id
                .parse::<u32>()
                .is_ok_and(|id| (18..=22).contains(&id) || (45..=47).contains(&id))
                || formats.get(&id).is_some_and(|code| is_time_format(code));
            (builtin || custom).then_some((index, is_datetime))
        })
        .collect())
}

fn is_date_format(format: &str) -> bool {
    let format = format.to_ascii_lowercase();
    format.contains('y') || format.contains('d') || format.contains('h') || format.contains('s')
}

fn is_time_format(format: &str) -> bool {
    let format = format.to_ascii_lowercase();
    format.contains('h') || format.contains('s') || format.contains(':')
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
        return Ok(CellValue::Link(value.clone()));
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
    state: &mut WorkbookState,
    sheet: usize,
    row: usize,
    count: usize,
    format_from: &str,
) -> PyResult<()> {
    let exceeds_bounds = |value_row: usize| value_row >= 1_048_576 - count;
    if state.values.keys().any(|(value_sheet, value_row, _)| {
        *value_sheet == sheet && *value_row >= row && exceeds_bounds(*value_row)
    }) || state.styles.keys().any(|(style_sheet, style_row, _)| {
        *style_sheet == sheet && *style_row >= row && exceeds_bounds(*style_row)
    }) || state.row_heights.keys().any(|(height_sheet, height_row)| {
        *height_sheet == sheet && *height_row >= row && exceeds_bounds(*height_row)
    }) || state.patches.keys().any(|(patch_sheet, patch_row, _)| {
        *patch_sheet == sheet && *patch_row >= row && exceeds_bounds(*patch_row)
    }) || state.clears.iter().any(|(clear_sheet, clear_row, _)| {
        *clear_sheet == sheet && *clear_row >= row && exceeds_bounds(*clear_row)
    }) || state.merges.iter().any(|merge| {
        merge.sheet == sheet && merge.last_row >= row && exceeds_bounds(merge.last_row)
    }) || state.formula_groups.iter().any(|group| {
        group.sheet == sheet && group.last_row >= row && exceeds_bounds(group.last_row)
    }) {
        return Err(PyValueError::new_err(
            "insert_rows: insertion exceeds worksheet bounds",
        ));
    }
    if state
        .merges
        .iter()
        .any(|merge| merge.sheet == sheet && merge.first_row < row && row <= merge.last_row)
        || state
            .formula_groups
            .iter()
            .any(|group| group.sheet == sheet && group.first_row < row && row <= group.last_row)
    {
        return Err(PyValueError::new_err(
            "insert_rows: range intersects a merge or formula group",
        ));
    }
    if state
        .tables
        .iter()
        .any(|table| table.sheet == sheet && table.first_row < row && row <= table.last_row)
    {
        return Err(PyValueError::new_err(
            "insert_rows: range intersects an Excel Table",
        ));
    }
    if state.pivots.iter().any(|pivot| {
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
    let sheet_name = &state.worksheets[sheet];
    let mut values = HashMap::new();
    for (&(value_sheet, value_row, column), value) in &state.values {
        let value = match value {
            CellValue::Formula(formula) => CellValue::Formula(
                shift_formula_rows(
                    formula,
                    &state.worksheets[value_sheet],
                    sheet_name,
                    row,
                    count,
                    &state.worksheets,
                )
                .map_err(PyValueError::new_err)?,
            ),
            value => value.clone(),
        };
        let value_row = if value_sheet == sheet && value_row >= row {
            value_row + count
        } else {
            value_row
        };
        values.insert((value_sheet, value_row, column), value);
    }
    let move_positions = |positions: &HashSet<(usize, usize, usize)>| {
        positions
            .iter()
            .map(|&(value_sheet, value_row, column)| {
                (
                    value_sheet,
                    if value_sheet == sheet && value_row >= row {
                        value_row + count
                    } else {
                        value_row
                    },
                    column,
                )
            })
            .collect()
    };
    let mut patches = HashMap::new();
    for (&(value_sheet, value_row, column), value) in &state.patches {
        let value = match value {
            CellValue::Formula(formula) => CellValue::Formula(
                shift_formula_rows(
                    formula,
                    &state.worksheets[value_sheet],
                    sheet_name,
                    row,
                    count,
                    &state.worksheets,
                )
                .map_err(PyValueError::new_err)?,
            ),
            value => value.clone(),
        };
        let value_row = if value_sheet == sheet && value_row >= row {
            value_row + count
        } else {
            value_row
        };
        patches.insert((value_sheet, value_row, column), value);
    }
    let mut styles = HashMap::new();
    for (&(value_sheet, value_row, column), style) in &state.styles {
        let value_row = if value_sheet == sheet && value_row >= row {
            value_row + count
        } else {
            value_row
        };
        styles.insert((value_sheet, value_row, column), style.clone());
    }
    let mut formula_caches = HashMap::new();
    for (&(value_sheet, value_row, column), value) in &state.formula_caches {
        let value_row = if value_sheet == sheet && value_row >= row {
            value_row + count
        } else {
            value_row
        };
        formula_caches.insert((value_sheet, value_row, column), value.clone());
    }
    let formula_cache_absent = state
        .formula_cache_absent
        .iter()
        .map(|&(value_sheet, value_row, column)| {
            (
                value_sheet,
                if value_sheet == sheet && value_row >= row {
                    value_row + count
                } else {
                    value_row
                },
                column,
            )
        })
        .collect();
    let source_row = match format_from {
        "above" => row.checked_sub(1),
        _ => Some(row),
    };
    if let Some(source_row) = source_row {
        let copied_styles = state
            .styles
            .iter()
            .filter(|((style_sheet, style_row, _), _)| {
                *style_sheet == sheet && *style_row == source_row
            })
            .map(|((_, _, column), style)| (*column, style.clone()))
            .collect::<Vec<_>>();
        for inserted_row in row..row + count {
            for (column, style) in &copied_styles {
                styles.insert((sheet, inserted_row, *column), style.clone());
            }
        }
    }
    let mut row_heights = HashMap::new();
    for (&(height_sheet, height_row), &height) in &state.row_heights {
        row_heights.insert(
            (
                height_sheet,
                if height_sheet == sheet && height_row >= row {
                    height_row + count
                } else {
                    height_row
                },
            ),
            height,
        );
    }
    if let Some(source_row) = source_row {
        if let Some(&height) = state.row_heights.get(&(sheet, source_row)) {
            for inserted_row in row..row + count {
                row_heights.insert((sheet, inserted_row), height);
            }
        }
    }
    for merge in &mut state.merges {
        if merge.sheet == sheet && merge.first_row >= row {
            merge.first_row += count;
            merge.last_row += count;
        }
    }
    for table in &mut state.tables {
        if table.sheet == sheet && table.first_row >= row {
            table.first_row += count;
            table.last_row += count;
            table.dirty = true;
        }
    }
    for group in &mut state.formula_groups {
        if group.sheet == sheet && group.first_row >= row {
            group.first_row += count;
            group.last_row += count;
            group.anchor.0 += count;
        }
    }
    if let Some((rows, columns)) = state.freeze_panes.get_mut(&sheet) {
        if *rows >= row {
            *rows += count;
        }
        let _ = columns;
    }
    state.values = values;
    state.patches = patches;
    state.styles = styles;
    state.formula_caches = formula_caches;
    state.formula_cache_absent = formula_cache_absent;
    state.row_heights = row_heights;
    state.clears = move_positions(&state.clears);
    state.row_insertions.push((sheet, row, count));
    state.requires_commit = true;
    Ok(())
}

fn prepare_table(state: &WorkbookState, mut table: TableData) -> PyResult<TableData> {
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

fn apply_table_column_formats(state: &mut WorkbookState, current: &TableData, updated: &TableData) {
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

fn sort_table_rows(state: &mut WorkbookState, table: &TableData) -> PyResult<()> {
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
            .map(|(row, _)| state.patches.remove(&(table.sheet, *row, column)))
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
            .map(|(row, _)| state.clears.remove(&(table.sheet, *row, column)))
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
                state.patches.insert(position, value);
            }
            if let Some(value) = formula_caches[index].clone() {
                state.formula_caches.insert(position, value);
            }
            if formula_cache_absent[index] {
                state.formula_cache_absent.insert(position);
            }
            if clears[index] {
                state.clears.insert(position);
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
    if !formula.is_ascii() {
        return Err("insert_rows: non-ASCII formulas are not supported".to_owned());
    }
    if formula.to_ascii_uppercase().contains("INDIRECT(") || formula.contains('#') {
        return Err("insert_rows: unsupported formula construct".to_owned());
    }
    if formula.contains('[') && formula.contains(']') && formula.contains('!') {
        return Err("insert_rows: external workbook references are not supported".to_owned());
    }
    for worksheet in worksheets {
        let quoted = format!("'{}':", worksheet.replace('\'', "''"));
        if formula.contains(&format!("{worksheet}:")) || formula.contains(&quoted) {
            return Err("insert_rows: 3D references are not supported".to_owned());
        }
    }
    let bytes = formula.as_bytes();
    let mut output = String::with_capacity(formula.len());
    let mut index = 0;
    while index < bytes.len() {
        if bytes[index] == b'"' {
            let start = index;
            index += 1;
            while index < bytes.len() {
                if bytes[index] == b'"' {
                    index += 1;
                    if index == bytes.len() || bytes[index] != b'"' {
                        break;
                    }
                }
                index += 1;
            }
            output.push_str(&formula[start..index]);
            continue;
        }
        if let Some((prefix, qualified_sheet)) = worksheet_prefix(&formula[index..], worksheets) {
            output.push_str(prefix);
            index += prefix.len();
            if let Some((end, row_start, row_end)) = a1_reference(bytes, index) {
                output.push_str(&formula[index..row_start]);
                let current_row = formula[row_start..row_end]
                    .parse::<usize>()
                    .map_err(|_| "insert_rows: invalid A1 reference")?;
                output.push_str(
                    &(if qualified_sheet.eq_ignore_ascii_case(target_sheet)
                        && current_row > inserted_row
                    {
                        current_row + count
                    } else {
                        current_row
                    })
                    .to_string(),
                );
                index = end;
                if bytes.get(index) == Some(&b':') {
                    output.push(':');
                    index += 1;
                    let (end, row_start, row_end) = a1_reference(bytes, index)
                        .ok_or_else(|| "insert_rows: invalid A1 range".to_owned())?;
                    output.push_str(&formula[index..row_start]);
                    let current_row = formula[row_start..row_end]
                        .parse::<usize>()
                        .map_err(|_| "insert_rows: invalid A1 reference")?;
                    output.push_str(
                        &(if qualified_sheet.eq_ignore_ascii_case(target_sheet)
                            && current_row > inserted_row
                        {
                            current_row + count
                        } else {
                            current_row
                        })
                        .to_string(),
                    );
                    index = end;
                }
                continue;
            }
            return Err("insert_rows: unsupported qualified reference".to_owned());
        }
        if bytes[index] == b'!' {
            return Err("insert_rows: unsupported sheet reference".to_owned());
        }
        if let Some((end, row_start, row_end)) = a1_reference(bytes, index) {
            output.push_str(&formula[index..row_start]);
            let current_row = formula[row_start..row_end]
                .parse::<usize>()
                .map_err(|_| "insert_rows: invalid A1 reference")?;
            output.push_str(
                &(if formula_sheet.eq_ignore_ascii_case(target_sheet) && current_row > inserted_row
                {
                    current_row + count
                } else {
                    current_row
                })
                .to_string(),
            );
            index = end;
            continue;
        }
        output.push(bytes[index] as char);
        index += 1;
    }
    Ok(output)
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
    state: &Rc<RefCell<WorkbookState>>,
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
    state.write_blocks.push(WriteBlock::Cells {
        sheet,
        first_row,
        first_column,
        rows,
        formula_caches,
    });
    state.requires_commit = true;
    Ok(())
}

fn materialize_write_blocks(state: &mut WorkbookState) {
    for block in std::mem::take(&mut state.write_blocks) {
        materialize_write_block(state, block);
    }
    materialize_style_blocks(state);
}

fn materialize_intersecting_write_blocks(
    state: &mut WorkbookState,
    sheet: usize,
    first_row: usize,
    first_column: usize,
    last_row: usize,
    last_column: usize,
) {
    let blocks = std::mem::take(&mut state.write_blocks);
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
            state.write_blocks.push(block);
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
    match block {
        WriteBlock::Cells {
            sheet,
            first_row,
            first_column,
            rows,
            ..
        } => (
            *sheet,
            *first_row,
            *first_column,
            *first_row + rows.len().saturating_sub(1),
            *first_column + rows.first().map_or(0, Vec::len).saturating_sub(1),
        ),
        WriteBlock::Fill {
            sheet,
            first_row,
            first_column,
            last_row,
            last_column,
            ..
        } => (*sheet, *first_row, *first_column, *last_row, *last_column),
    }
}

fn materialize_write_block(state: &mut WorkbookState, block: WriteBlock) {
    match block {
        WriteBlock::Cells {
            sheet,
            first_row,
            first_column,
            rows,
            formula_caches,
        } => {
            for (row_offset, (values, caches)) in rows.into_iter().zip(formula_caches).enumerate() {
                for (column_offset, (value, cache)) in values.into_iter().zip(caches).enumerate() {
                    let position = (sheet, first_row + row_offset, first_column + column_offset);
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
        }
        WriteBlock::Fill {
            sheet,
            first_row,
            first_column,
            last_row,
            last_column,
            value,
        } => {
            for row in first_row..=last_row {
                for column in first_column..=last_column {
                    write_cell_value(state, (sheet, row, column), value.clone());
                }
            }
        }
    }
}

fn materialize_style_blocks(state: &mut WorkbookState) {
    for block in std::mem::take(&mut state.style_blocks) {
        materialize_style_block(state, block);
    }
}

fn materialize_intersecting_style_blocks(
    state: &mut WorkbookState,
    sheet: usize,
    first_row: usize,
    first_column: usize,
    last_row: usize,
    last_column: usize,
) {
    let blocks = std::mem::take(&mut state.style_blocks);
    for block in blocks {
        if block.sheet == sheet
            && block.first_row <= last_row
            && first_row <= block.last_row
            && block.first_column <= last_column
            && first_column <= block.last_column
        {
            materialize_style_block(state, block);
        } else {
            state.style_blocks.push(block);
        }
    }
}

fn materialize_style_block(state: &mut WorkbookState, block: StyleBlock) {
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
    state: &mut WorkbookState,
    sheet: usize,
    first_row: usize,
    first_column: usize,
    last_row: usize,
    last_column: usize,
) -> PyResult<()> {
    if last_row >= 1_048_576 || last_column >= 16_384 {
        return Err(PyValueError::new_err(
            "write: range exceeds worksheet bounds",
        ));
    }
    for row in first_row..=last_row {
        for column in first_column..=last_column {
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
    state.ensure_formula_groups()?;
    state.validate_formula_group_change(
        sheet,
        first_row,
        first_column,
        last_row,
        last_column,
        false,
    )?;
    state.apply_formula_group_change(sheet, first_row, first_column, last_row, last_column);
    Ok(())
}

fn write_cell_value(state: &mut WorkbookState, position: (usize, usize, usize), value: CellValue) {
    state.formula_caches.remove(&position);
    state.formula_cache_absent.remove(&position);
    state.values.insert(position, value.clone());
    state.patches.insert(position, value);
    state.clears.remove(&position);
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
        state.write_blocks.push(WriteBlock::Fill {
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
        state.validate_formula_group_change(
            self.sheet,
            self.first_row,
            self.first_column,
            self.last_row,
            self.last_column,
            true,
        )?;
        state.apply_formula_group_change(
            self.sheet,
            self.first_row,
            self.first_column,
            self.last_row,
            self.last_column,
        );
        for row in self.first_row..=self.last_row {
            for column in self.first_column..=self.last_column {
                let position = (self.sheet, row, column);
                state.values.remove(&position);
                state.patches.remove(&position);
                state.formula_caches.remove(&position);
                state.formula_cache_absent.remove(&position);
                state.styles.remove(&position);
                state.source_styles.remove(&position);
                state.source_style_ids.remove(&position);
                state.clears.insert(position);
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
    state: &mut WorkbookState,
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
    state.style_blocks.push(StyleBlock {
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

fn link_from_python(value: &Bound<'_, PyAny>) -> PyResult<LinkValue> {
    if let Ok(link) = value.extract::<PyRef<'_, LinkValue>>() {
        return Ok(link.clone());
    }
    Ok(LinkValue {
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

fn date_to_serial(date: &DateValue, date_1904: bool) -> f64 {
    if date_1904 {
        return (days_from_civil(date.year, date.month, date.day) - days_from_civil(1904, 1, 1))
            as f64;
    }
    let mut serial =
        days_from_civil(date.year, date.month, date.day) - days_from_civil(1899, 12, 31);
    if (date.year, date.month, date.day) >= (1900, 3, 1) {
        serial += 1;
    }
    serial as f64
}

fn datetime_to_serial(datetime: &DateTimeValue, date_1904: bool) -> f64 {
    date_to_serial(&datetime.date, date_1904)
        + (f64::from(datetime.hour) * 3_600.0
            + f64::from(datetime.minute) * 60.0
            + f64::from(datetime.second)
            + f64::from(datetime.microsecond) / 1_000_000.0)
            / 86_400.0
}

fn serial_to_datetime(serial: f64, date_1904: bool) -> Option<DateTimeValue> {
    if !serial.is_finite() {
        return None;
    }
    let whole_days = serial.floor() as i64;
    if (!date_1904 && (whole_days == 60 || whole_days < 1)) || (date_1904 && whole_days < 0) {
        return None;
    }
    let microseconds = ((serial - whole_days as f64) * 86_400_000_000.0).round() as i64;
    let days = if date_1904 {
        days_from_civil(1904, 1, 1).checked_add(whole_days)
    } else {
        days_from_civil(1899, 12, 31).checked_add(whole_days - i64::from(whole_days > 60))
    }?
    .checked_add(microseconds.div_euclid(86_400_000_000))?;
    if !(days_from_civil(1, 1, 1)..=days_from_civil(9999, 12, 31)).contains(&days) {
        return None;
    }
    let (year, month, day) = civil_from_days(days);
    let microseconds = microseconds.rem_euclid(86_400_000_000) as u64;
    Some(DateTimeValue {
        date: DateValue { year, month, day },
        hour: (microseconds / 3_600_000_000) as u8,
        minute: ((microseconds % 3_600_000_000) / 60_000_000) as u8,
        second: ((microseconds % 60_000_000) / 1_000_000) as u8,
        microsecond: (microseconds % 1_000_000) as u32,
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
        Self { url, display_text }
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
        state.validate_formula_group_change(sheet, row, column, row, column, true)?;
        state.apply_formula_group_change(sheet, row, column, row, column);
        state.values.remove(&self.position);
        state.patches.remove(&self.position);
        state.formula_caches.remove(&self.position);
        state.formula_cache_absent.remove(&self.position);
        state.styles.remove(&self.position);
        state.source_styles.remove(&self.position);
        state.source_style_ids.remove(&self.position);
        state.clears.insert(self.position);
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

fn cell_range_or_cell(range: &str) -> PyResult<(usize, usize, usize, usize)> {
    cell_range(range)
        .or_else(|_| cell_position(range).map(|(row, column)| (row, column, row, column)))
}

fn merges_intersect(first: &Merge, second: &Merge) -> bool {
    first.sheet == second.sheet
        && first.first_row <= second.last_row
        && second.first_row <= first.last_row
        && first.first_column <= second.last_column
        && second.first_column <= first.last_column
}

fn is_merge_interior(merge: &Merge, sheet: usize, row: usize, column: usize) -> bool {
    merge.sheet == sheet
        && row >= merge.first_row
        && row <= merge.last_row
        && column >= merge.first_column
        && column <= merge.last_column
        && (row != merge.first_row || column != merge.first_column)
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

fn cell_range_reference(table: &TableData) -> String {
    format!(
        "{}:{}",
        cell_reference(table.first_row, table.first_column),
        cell_reference(table.last_row, table.last_column)
    )
}

fn table_body_last_row(table: &TableData) -> usize {
    table.last_row - usize::from(table.totals.is_some())
}

#[cfg(test)]
mod tests {
    use std::cell::RefCell;
    use std::collections::{HashMap, HashSet};
    use std::io::Cursor;
    use std::rc::Rc;

    use calamine::{Reader, Xlsx};
    use rust_xlsxwriter::Workbook as XlsxWorkbook;

    use super::{translate_formula, CellValue, Workbook, WorkbookDefaults, WorkbookState};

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
            state: Rc::new(RefCell::new(WorkbookState {
                worksheets: vec!["Report".to_owned()],
                date_1904: false,
                values: HashMap::new(),
                patches: HashMap::new(),
                styles: HashMap::new(),
                source_styles: HashMap::new(),
                source_style_ids: HashMap::new(),
                named_styles: HashMap::new(),
                column_widths: HashMap::new(),
                row_heights: HashMap::new(),
                freeze_panes: HashMap::new(),
                merges: Vec::new(),
                tables: Vec::new(),
                pivot_sources: HashSet::new(),
                pivots: Vec::new(),
                pivot_renames: Vec::new(),
                formula_groups: Vec::new(),
                formula_group_source: None,
                formula_caches: HashMap::new(),
                formula_cache_absent: HashSet::new(),
                row_insertions: Vec::new(),
                write_blocks: Vec::new(),
                style_blocks: Vec::new(),
                read_only: false,
                requires_commit: false,
                clears: HashSet::new(),
                clear_sheets: HashSet::new(),
                deleted_tables: Vec::new(),
                template_clears: HashSet::new(),
                defaults: WorkbookDefaults::default(),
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
                date_1904: false,
                values: HashMap::new(),
                patches: HashMap::new(),
                styles: HashMap::new(),
                source_styles: HashMap::new(),
                source_style_ids: HashMap::new(),
                named_styles: HashMap::new(),
                column_widths: HashMap::new(),
                row_heights: HashMap::new(),
                freeze_panes: HashMap::new(),
                merges: Vec::new(),
                tables: Vec::new(),
                pivot_sources: HashSet::new(),
                pivots: Vec::new(),
                pivot_renames: Vec::new(),
                formula_groups: Vec::new(),
                formula_group_source: None,
                formula_caches: HashMap::new(),
                formula_cache_absent: HashSet::new(),
                row_insertions: Vec::new(),
                write_blocks: Vec::new(),
                style_blocks: Vec::new(),
                read_only: false,
                requires_commit: false,
                clears: HashSet::new(),
                clear_sheets: HashSet::new(),
                deleted_tables: Vec::new(),
                template_clears: HashSet::new(),
                defaults: WorkbookDefaults::default(),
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
                date_1904: false,
                values: HashMap::new(),
                patches: HashMap::new(),
                styles: HashMap::new(),
                source_styles: HashMap::new(),
                source_style_ids: HashMap::new(),
                named_styles: HashMap::new(),
                column_widths: HashMap::new(),
                row_heights: HashMap::new(),
                freeze_panes: HashMap::new(),
                merges: Vec::new(),
                tables: Vec::new(),
                pivot_sources: HashSet::new(),
                pivots: Vec::new(),
                pivot_renames: Vec::new(),
                formula_groups: Vec::new(),
                formula_group_source: None,
                formula_caches: HashMap::new(),
                formula_cache_absent: HashSet::new(),
                row_insertions: Vec::new(),
                write_blocks: Vec::new(),
                style_blocks: Vec::new(),
                read_only: false,
                requires_commit: false,
                clears: HashSet::new(),
                clear_sheets: HashSet::new(),
                deleted_tables: Vec::new(),
                template_clears: HashSet::new(),
                defaults: WorkbookDefaults::default(),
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
