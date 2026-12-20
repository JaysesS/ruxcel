use std::cell::RefCell;
use std::collections::{HashMap, HashSet};
use std::io::{self, Read, Seek, SeekFrom, Write};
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
use domain::dense::Dense;
use domain::formulas::StoredFormulaLength;
use domain::operations::{
    apply_inferred_format, apply_table_column_formats, style_with_number_format, BlockBounds,
    FormatOrigin, WriteBlock,
};
use domain::styles::{
    default_border, AlignmentData, BorderData, BorderSideData, FillData, FontData,
    NumberFormatOrigin, StyleData,
};
use domain::table_sort::{prepare_table_sort, TableSort};
use domain::values::{
    CachedValue, CellValue, DateTimeValue, DateValue, FormulaCache, FormulaCacheRows, LinkData,
};
use domain::workbook::{
    Merge, SortColumn, SortKeyData, TableData, TableId, WorkbookDefaults as WorkbookDefaultsData,
    WorkbookState,
};
use pyo3::exceptions::{
    PyAttributeError, PyImportError, PyKeyError, PyOSError, PyOverflowError, PyTypeError,
    PyUserWarning, PyValueError,
};
use pyo3::prelude::*;
use pyo3::types::{
    PyAny, PyBool, PyBytes, PyDate, PyDateAccess, PyDateTime, PyDict, PyDictKeys, PyFloat, PyInt,
    PyMapping, PyMappingProxy, PyString, PyTimeAccess, PyType, PyTzInfo, PyTzInfoAccess,
};
use pyo3::PyTypeInfo;
use pyo3_arrow::PyTable;
use ruxcel_adapters::filesystem::FileSystemStorage;
use ruxcel_adapters::ooxml::{self, DeletedTable, OoxmlBatchReader, OoxmlCodec, OoxmlMetadata};
use ruxcel_application::table_sort_service::TableSortService;
use ruxcel_application::template_service::{TemplateContext, TemplateService};
use ruxcel_application::workbook_service::{
    ApplicationError, BatchScan, BatchScanConfig, BatchScanError, BatchScanSource, OpenedWorkbook,
    WorkbookLoadLimits, WorkbookService,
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

/// Positive limits for XLSX size, total unpacked bytes, per-part compression ratio and XML depth.
///
/// Raises:
///     TypeError: A limit is not an integer or is a bool.
///     ValueError: A limit is zero, negative, or exceeds its supported range.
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

impl OperationLog {
    fn repeat_styles(
        &mut self,
        block: &domain::template::TemplateBlock,
        count: usize,
    ) -> Result<(), String> {
        for style in std::mem::take(&mut self.style_blocks) {
            for bounds in block.repeat_bounds(style.bounds, count)? {
                self.style_blocks.push(StyleBlock {
                    bounds,
                    operation: style.operation.clone(),
                });
            }
        }
        Ok(())
    }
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
    fn make_read_only(&mut self) {
        self.state.read_only = true;
        // The source is still needed for lazy groups, but never for saving.
        if !self.ooxml.formula_groups_pending {
            self.ooxml.origin = None;
        }
    }

    fn new(state: WorkbookState) -> Self {
        Self {
            state,
            ooxml: OoxmlMetadata::default(),
            operation_log: OperationLog::default(),
        }
    }

    fn commit(&mut self) {
        materialize_write_blocks(self);
        self.requires_commit = false;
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
) -> Result<(WorkbookSession, bool), String> {
    let opened = WorkbookService::new(OoxmlCodec, FileSystemStorage)
        .open_checked_bytes(bytes, application_load_limits(limits))
        .map_err(|error| error.to_string())?;
    Ok((
        session_from_opened(opened.workbook),
        opened.has_unsupported_artifacts,
    ))
}

fn session_from_ooxml_path(
    path: &Path,
    limits: &LoadLimits,
) -> Result<(WorkbookSession, bool), String> {
    let opened = WorkbookService::new(OoxmlCodec, FileSystemStorage)
        .open_checked_path(path, application_load_limits(limits))
        .map_err(|error| error.to_string())?;
    Ok((
        session_from_opened(opened.workbook),
        opened.has_unsupported_artifacts,
    ))
}

enum WorkbookSource<'a> {
    Bytes(&'a [u8]),
    Path(&'a Path),
}

fn open_session(
    py: Python<'_>,
    source: WorkbookSource<'_>,
    operation: &str,
    options: Option<&OpenOptions>,
) -> PyResult<WorkbookSession> {
    let default = LoadLimits::default();
    let limits = options.map_or(&default, |options| &options.load_limits);
    let (opened, suffix) = match source {
        WorkbookSource::Bytes(bytes) => (session_from_ooxml(bytes, limits), "_bytes"),
        WorkbookSource::Path(path) => (session_from_ooxml_path(path, limits), ""),
    };
    let (state, has_unsupported_artifacts) =
        opened.map_err(|error| PyOSError::new_err(format!("{operation}: {error}")))?;
    if has_unsupported_artifacts
        && options.is_none_or(|options| options.warn_on_unsupported_artifacts)
    {
        PyModule::import(py, "warnings")?.getattr("warn")?.call1((
            format!("{operation}{suffix}: unsupported OOXML artifacts may not round-trip"),
            PyUserWarning::type_object(py),
        ))?;
    }
    Ok(state)
}

#[derive(Clone)]
struct StyleBlock {
    bounds: BlockBounds,
    operation: StyleBlockOperation,
}

#[derive(Clone)]
enum StyleBlockOperation {
    Source(Rc<StyleData>, usize),
    Set(Rc<StyleData>),
    Patch(Rc<Style>),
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

/// Column, header, totals, formatting, and sort settings for a table.
///
/// Creating or shrinking a table requires at least one data row.
/// A blank row counts. Header and totals rows are excluded.
///
/// New names must be unique across the workbook ignoring case. Use up to
/// 255 ASCII letters, digits or underscores, starting with a letter or
/// underscore. A name cannot match an A1 address within the worksheet.
/// Creating or renaming a table with an invalid name raises ValueError
/// before the workbook changes. With name=None, creation picks an unused
/// Table number and apply_spec keeps the current name.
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
    id: TableId,
    state: Rc<RefCell<WorkbookSession>>,
}

#[pyclass(unsendable)]
struct Template {
    state: WorkbookSession,
    render_formulas: bool,
}

struct PythonTemplateContext<'py> {
    context: &'py Bound<'py, PyMapping>,
    timezone: &'py str,
}

impl TemplateContext for PythonTemplateContext<'_> {
    type Item = Py<PyAny>;
    type Error = PyErr;

    fn error(&self, message: String) -> PyErr {
        PyValueError::new_err(message)
    }

    fn collection(
        &self,
        sheet: &str,
        block: &domain::template::TemplateBlock,
    ) -> PyResult<Vec<Self::Item>> {
        let source = format!(
            "Template.render: {sheet}!{}:{}",
            block.first_row + 1,
            block.last_row + 1
        );
        let collection = template_field(self.context, &block.name)?.ok_or_else(|| {
            PyValueError::new_err(format!("{source}: missing path {}", block.name))
        })?;
        let invalid =
            || PyValueError::new_err(format!("{source}: repeating rows require a collection"));
        if collection.is_instance_of::<PyMapping>() || collection.extract::<String>().is_ok() {
            return Err(invalid());
        }
        collection
            .try_iter()
            .map_err(|_| invalid())?
            .map(|item| item.map(|item| item.unbind()))
            .collect()
    }

    fn render_text(
        &self,
        text: &str,
        item: Option<&Self::Item>,
        source: (&str, usize, usize),
    ) -> PyResult<(CellValue, FormulaCache)> {
        render_template_text_with_item(
            text,
            self.context,
            item.map(|item| item.bind(self.context.py())),
            self.timezone,
            source,
        )
    }

    fn render_formula(&self, expression: &str, source: (&str, usize, usize)) -> PyResult<String> {
        render_template_formula(expression, self.context, source)
    }
}

#[derive(Clone)]
enum NumberFormatPatch {
    Unset,
    Reset,
    Set(String),
}

#[derive(Clone, Default, PartialEq)]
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

#[derive(Clone, Default, PartialEq)]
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

#[derive(Clone, Default, PartialEq)]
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

/// A formula expression with an optional cached result.
///
/// A new expression and its stored form must each fit in 8192 Unicode
/// characters, excluding one leading '='. In new workbooks this includes
/// function prefixes added during serialization, such as '_xlfn.'.
/// Exceeding either limit raises ValueError before the workbook changes.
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
        let styles = named_styles_from_python(named_styles, "Workbook.new")?;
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
        py: Python<'_>,
    ) -> PyResult<ReadWorkbook> {
        let mut state = open_session(py, WorkbookSource::Bytes(bytes), "open_read", options)?;
        state.make_read_only();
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
        py: Python<'_>,
    ) -> PyResult<ReadWorkbook> {
        let mut state = open_session(py, WorkbookSource::Path(&path), "open_read", options)?;
        state.make_read_only();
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
        let mut state = open_session(py, WorkbookSource::Bytes(bytes), "open_edit", options)?;
        state.named_styles = named_styles_from_python(named_styles, "Workbook.open_edit_bytes")?;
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
        let mut state = open_session(py, WorkbookSource::Path(&path), "open_edit", options)?;
        state.named_styles = named_styles_from_python(named_styles, "Workbook.open_edit")?;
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
        let state = open_session(py, WorkbookSource::Bytes(bytes), "open_template", options)?;
        Ok(Template {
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
        let state = open_session(py, WorkbookSource::Path(&path), "open_template", options)?;
        Ok(Template {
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

    /// Serialize the current workbook to XLSX bytes.
    ///
    /// Raises:
    ///     ValueError: Workbook data is invalid.
    ///     OSError: Package I/O fails or the output requires ZIP64.
    fn to_bytes<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyBytes>> {
        materialize_write_blocks(&mut self.state.borrow_mut());
        let buffer = PythonZip(PyModule::import(py, "_io")?.getattr("BytesIO")?.call0()?);
        let streamed = {
            let session = self.state.borrow();
            OoxmlCodec::write_scalar_to(&session.state, &session.ooxml, buffer)
                .map_err(|error| serialization_error("to_bytes", error))?
        };
        if let Some(buffer) = streamed {
            return Ok(buffer.0.call_method0("getvalue")?.cast_into::<PyBytes>()?);
        }
        let bytes = self
            .to_xlsx_bytes()
            .map_err(|error| serialization_error("to_bytes", error))?;
        Ok(PyBytes::new(py, &bytes))
    }

    /// Save the current workbook to an XLSX path, replacing the target only on success.
    ///
    /// Raises:
    ///     TypeError: The path is not a string or a string-valued path-like object.
    ///     ValueError: The path or workbook data is invalid.
    ///     OSError: XLSX processing, file writing, or replacement fails, or the output requires ZIP64.
    fn save(&self, #[pyo3(from_py_with = save_path_from_python)] path: PathBuf) -> PyResult<()> {
        materialize_write_blocks(&mut self.state.borrow_mut());
        self.save_to_path(&path).map_err(|error| {
            let context = match path.to_str() {
                Some(path) => format!("save: {path}"),
                None => format!("save: {path:?}"),
            };
            serialization_error(&context, error)
        })
    }

    fn commit(&self) {
        self.state.borrow_mut().commit();
    }
}

fn serialization_error(context: &str, error: ApplicationError) -> PyErr {
    let message = format!("{context}: {error}");
    match error {
        ApplicationError::Domain(_) => PyValueError::new_err(message),
        ApplicationError::External(_) => PyOSError::new_err(message),
    }
}

// Keep the growing archive private until all local headers and the
// central directory have been checked. BytesIO owns its storage throughout.
struct PythonZip<'py>(Bound<'py, PyAny>);

impl Write for PythonZip<'_> {
    fn write(&mut self, data: &[u8]) -> io::Result<usize> {
        self.0
            .call_method1("write", (PyBytes::new(self.0.py(), data),))
            .and_then(|n| n.extract())
            .map_err(io::Error::other)
    }

    fn flush(&mut self) -> io::Result<()> {
        Ok(())
    }
}

impl Seek for PythonZip<'_> {
    fn seek(&mut self, pos: SeekFrom) -> io::Result<u64> {
        let result = match pos {
            SeekFrom::Start(offset) => self.0.call_method1("seek", (offset, 0)),
            SeekFrom::Current(offset) => self.0.call_method1("seek", (offset, 1)),
            SeekFrom::End(offset) => self.0.call_method1("seek", (offset, 2)),
        };
        result.and_then(|n| n.extract()).map_err(io::Error::other)
    }
}

impl Read for PythonZip<'_> {
    fn read(&mut self, data: &mut [u8]) -> io::Result<usize> {
        let bytes = self
            .0
            .call_method1("read", (data.len(),))
            .and_then(|s| s.extract::<Vec<u8>>())
            .map_err(io::Error::other)?;
        bytes.as_slice().read(data)
    }
}

fn save_path_from_python(path: &Bound<'_, PyAny>) -> PyResult<PathBuf> {
    let path = path.extract::<PathBuf>().map_err(|error| {
        let invalid = if error.is_instance_of::<PyTypeError>(path.py()) {
            PyTypeError::new_err("save: path must be str or os.PathLike[str]")
        } else if error.is_instance_of::<PyValueError>(path.py()) {
            PyValueError::new_err(format!("save: invalid path: {error}"))
        } else if error.is_instance_of::<PyOSError>(path.py()) {
            PyOSError::new_err(format!("save: cannot resolve path: {error}"))
        } else {
            return error;
        };
        invalid.set_cause(path.py(), Some(error));
        invalid
    })?;
    if path.file_name().is_none() {
        return Err(PyValueError::new_err(format!(
            "save: path has no file name: {path:?}"
        )));
    }
    if path.as_os_str().as_encoded_bytes().contains(&0) {
        return Err(PyValueError::new_err(format!(
            "save: path contains NUL: {path:?}"
        )));
    }
    Ok(path)
}

fn mapping_snapshot<T: PyTypeInfo, V>(
    value: &Bound<'_, PyAny>,
    message: &str,
    convert: impl Fn(&Bound<'_, T>) -> PyResult<V>,
) -> PyResult<HashMap<String, V>> {
    let invalid = || PyTypeError::new_err(message.to_owned());
    let mapping = value.cast::<PyMapping>().map_err(|_| invalid())?;
    let mut result = HashMap::new();
    for key in mapping.try_iter()? {
        let key = key?;
        let name = key.cast::<PyString>().map_err(|_| invalid())?.to_str()?;
        let value = mapping.get_item(&key)?;
        let value = value.cast::<T>().map_err(|_| invalid())?;
        result.insert(name.to_owned(), convert(value)?);
    }
    Ok(result)
}

fn named_styles_from_python(
    named_styles: Option<&Bound<'_, PyAny>>,
    operation: &str,
) -> PyResult<HashMap<String, StyleData>> {
    let Some(styles) = named_styles else {
        return Ok(HashMap::new());
    };
    mapping_snapshot(
        styles,
        &format!("{operation}: named_styles must be a Mapping[str, Style]"),
        |style: &Bound<'_, Style>| Ok(style.try_borrow()?.resolve_full()),
    )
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
    #[pyo3(
        signature = (
            max_compressed_bytes=IntegerArgument::Value(LoadLimits::default().max_compressed_bytes),
            max_uncompressed_bytes=IntegerArgument::Value(LoadLimits::default().max_uncompressed_bytes),
            max_compression_ratio=IntegerArgument::Value(LoadLimits::default().max_compression_ratio),
            max_xml_depth=IntegerArgument::Value(LoadLimits::default().max_xml_depth)
        ),
        text_signature = "(max_compressed_bytes=104857600, max_uncompressed_bytes=1073741824, max_compression_ratio=100, max_xml_depth=128)"
    )]
    fn new(
        max_compressed_bytes: IntegerArgument<u64>,
        max_uncompressed_bytes: IntegerArgument<u64>,
        max_compression_ratio: IntegerArgument<u64>,
        max_xml_depth: IntegerArgument,
    ) -> PyResult<Self> {
        Ok(Self {
            max_compressed_bytes: max_compressed_bytes.load_limit("max_compressed_bytes")?,
            max_uncompressed_bytes: max_uncompressed_bytes.load_limit("max_uncompressed_bytes")?,
            max_compression_ratio: max_compression_ratio.load_limit("max_compression_ratio")?,
            max_xml_depth: max_xml_depth.load_limit("max_xml_depth")?,
        })
    }
}

#[pymethods]
impl WorkbookDefaults {
    #[new]
    #[pyo3(
        signature = (timezone=None, number=None, money=None, percent=None, date=None, datetime=None, time=None),
        text_signature = "(timezone='UTC', number='General', money='$#,##0.00', percent='0.00%', date='yyyy-mm-dd', datetime='yyyy-mm-dd hh:mm:ss', time='hh:mm:ss')"
    )]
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
            zone_info(py, &timezone)?;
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

fn table_mapping(value: &Bound<'_, PyAny>, field: &str) -> PyResult<HashMap<String, String>> {
    mapping_snapshot(
        value,
        &format!("TableSpec: {field} must be a Mapping[str, str]"),
        |text: &Bound<'_, PyString>| text.extract(),
    )
}

fn table_totals(totals: Option<&Bound<'_, PyAny>>) -> PyResult<Option<HashMap<String, String>>> {
    let totals = totals
        .map(|value| table_mapping(value, "totals"))
        .transpose()?;
    if totals.as_ref().is_some_and(HashMap::is_empty) {
        return Err(PyValueError::new_err("TableSpec: totals must not be empty"));
    }
    Ok(totals)
}

#[pymethods]
impl TableSpec {
    #[new]
    #[expect(
        clippy::too_many_arguments,
        reason = "the constructor mirrors the public TableSpec signature"
    )]
    #[pyo3(signature = (headers=None, header_first_row=false, name=None, style=None, totals=None, range=None, column_formats=None, sort_by=None))]
    fn new(
        headers: Option<Vec<String>>,
        header_first_row: bool,
        name: Option<String>,
        style: Option<String>,
        totals: Option<&Bound<'_, PyAny>>,
        range: Option<String>,
        column_formats: Option<&Bound<'_, PyAny>>,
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
        let totals = table_totals(totals)?;
        let column_formats = column_formats
            .map(|value| table_mapping(value, "column_formats"))
            .transpose()?;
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
    fn set_totals(&mut self, totals: Option<&Bound<'_, PyAny>>) -> PyResult<()> {
        self.totals = table_totals(totals)?;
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
    fn set_column_formats(&mut self, column_formats: &Bound<'_, PyAny>) -> PyResult<()> {
        self.column_formats = table_mapping(column_formats, "column_formats")?;
        Ok(())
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
    fn column(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        Ok(match &self.data.column {
            SortColumn::Header(column) => column.into_pyobject(py)?.into_any().unbind(),
            SortColumn::Index(column) => column.into_pyobject(py)?.into_any().unbind(),
        })
    }

    #[getter]
    fn descending(&self) -> bool {
        self.data.descending
    }
}

impl ExcelTable {
    fn resolve<'a>(
        &self,
        state: &'a WorkbookState,
        operation: &str,
    ) -> PyResult<(usize, &'a TableData)> {
        state
            .tables
            .iter()
            .enumerate()
            .find(|(_, table)| table.id == self.id)
            .ok_or_else(|| {
                PyValueError::new_err(format!("ExcelTable.{operation}: table no longer exists"))
            })
    }
}

#[pymethods]
impl ExcelTable {
    #[getter]
    fn name(&self) -> PyResult<String> {
        let state = self.state.borrow();
        let (_, table) = self.resolve(&state, "name")?;
        Ok(table.name.clone())
    }

    #[getter]
    fn spec(&self) -> PyResult<TableSpec> {
        let state = self.state.borrow();
        let (_, table) = self.resolve(&state, "spec")?;
        Ok(TableSpec {
            headers: Some(table.headers.clone()),
            header_first_row: false,
            name: Some(table.name.clone()),
            style: table.style.clone(),
            totals: table.totals.clone(),
            range: Some(cell_range_reference(table)),
            column_formats: table.column_formats.clone(),
            sort_by: table.sort_by.clone(),
        })
    }

    #[getter]
    fn top_left(&self) -> PyResult<Cell> {
        let (sheet, address) = {
            let state = self.state.borrow();
            let (_, table) = self.resolve(&state, "top_left")?;
            (
                table.sheet,
                cell_reference(table.first_row, table.first_column),
            )
        };
        Worksheet {
            index: sheet,
            state: Rc::clone(&self.state),
        }
        .cell(AddressArgument::Text(address))
    }

    /// Apply changes atomically. Resizing requires at least one data row.
    ///
    /// While a source table has no data rows, you can reapply its current
    /// specification, rename it or change its built-in style. Other changes
    /// require expanding the table to include a data row.
    fn apply_spec(&self, spec: PyRef<'_, TableSpec>) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        let mut state = self.state.borrow_mut();
        let (index, current) = self.resolve(&state, "apply_spec")?;
        let current = current.clone();
        let mut updated = current.clone();
        let context = format!(
            "ExcelTable.apply_spec: {}!{}",
            state.worksheets[current.sheet],
            spec.range
                .clone()
                .unwrap_or_else(|| cell_range_reference(&current))
        );
        if let Some(range) = &spec.range {
            let (first_row, first_column, last_row, last_column) =
                domain::limits::cell_range(range)
                    .map_err(|_| PyValueError::new_err(format!("{context}: invalid range")))?;
            updated.first_row = first_row;
            updated.first_column = first_column;
            updated.last_row = last_row;
            updated.last_column = last_column;
        }
        if let Some(headers) = &spec.headers {
            updated.headers = headers.clone();
        }
        updated
            .validate_headers()
            .map_err(|error| PyValueError::new_err(format!("{context}: {error}")))?;
        if let Some(name) = &spec.name {
            updated.name = name.clone();
        }
        updated.style = spec.style.clone();
        updated.totals = spec.totals.clone();
        updated.last_row = domain::operations::updated_table_last_row(&current, &updated, &context)
            .map_err(|error| PyValueError::new_err(error.to_string()))?;
        updated.column_formats = spec.column_formats.clone();
        updated.sort_by = spec.sort_by.clone();
        updated
            .validate_body(Some(&current))
            .map_err(|error| PyValueError::new_err(format!("{context}: {error}")))?;
        if !updated.sort_by.is_empty() && state.requires_commit {
            return Err(PyValueError::new_err(format!(
                "{context}: call workbook.commit() before sorting"
            )));
        }
        let has_body = !updated.body_rows().is_empty();
        if has_body
            && updated.totals.as_ref().is_some_and(|totals| {
                totals.is_empty()
                    || totals.keys().any(|name| !updated.headers.contains(name))
                    || totals.values().any(|total| {
                        !matches!(total.as_str(), "sum" | "average" | "count" | "min" | "max")
                    })
            })
        {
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
        if (has_body || updated.style != current.style)
            && updated
                .style
                .as_deref()
                .is_some_and(|style| !is_builtin_table_style(style))
        {
            return Err(PyValueError::new_err(format!(
                "ExcelTable.apply_spec: {}!{}: style must be a built-in Excel Table style",
                state.worksheets[updated.sheet],
                cell_range_reference(&updated)
            )));
        }
        let pivot_source = state.pivot_sources.contains(&current.name);
        if pivot_source && !updated.same_schema(&current) {
            return Err(PyValueError::new_err(
                "ExcelTable.apply_spec: cannot change a Pivot source schema",
            ));
        }
        if updated.name != current.name {
            updated
                .prepare_name(&state.tables)
                .map_err(|error| PyValueError::new_err(format!("{context}: {error}")))?;
        }
        if state.merges.iter().any(|merge| {
            merge.sheet == updated.sheet
                && merge.first_row <= updated.last_row
                && updated.first_row <= merge.last_row
                && merge.first_column <= updated.last_column
                && updated.first_column <= merge.last_column
        }) || state.tables.iter().any(|table| {
            table.id != self.id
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
            current.sheet,
            current.first_row,
            current.first_column,
            current.last_row,
            current.last_column,
        );
        materialize_intersecting_write_blocks(
            &mut state,
            updated.sheet,
            updated.first_row,
            updated.first_column,
            updated.last_row,
            updated.last_column,
        );
        let target = format!(
            "ExcelTable.apply_spec: {}!{}",
            state.worksheets[updated.sheet],
            cell_range_reference(&updated)
        );
        let totals = if has_body && updated.totals.is_some() {
            state.prepare_table_totals(&updated, updated.last_row, Some(&current), &target)?
        } else {
            if updated.has_header_row
                && (current.first_row != updated.first_row
                    || current.first_column != updated.first_column
                    || current.headers != updated.headers)
            {
                state.ensure_formula_groups()?;
            }
            Vec::new()
        };
        let headers = domain::operations::prepare_table_headers(
            &current,
            &updated,
            &state.formula_groups,
            |position| state.ooxml.table_cell(&state, position),
        )
        .map_err(|error| PyValueError::new_err(format!("{target}: {error}")))?;
        let sort = prepare_table_sort(&updated, |row, col| {
            // After a resize the old totals row can become part of the sorted body.
            state
                .ooxml
                .cell_value(&state, (updated.sheet, row, col))
                .filter(|value| {
                    !matches!(value, CellValue::Formula(_)) || current.total_at(row, col).is_none()
                })
        })
        .map_err(|error| PyValueError::new_err(format!("{target}: {error}")))?;
        let obsolete = obsolete_totals(&state, &current, &updated);
        let changed_totals = obsolete
            .iter()
            .copied()
            .chain(totals.iter().map(|(position, _)| *position))
            .collect::<Vec<_>>();
        state.prepare_table_changes(&sort, 0, &changed_totals, &target)?;
        for position in obsolete {
            write_cell_value(&mut state, position, CellValue::Blank);
        }
        // The newly included cells are still at their original coordinates.
        apply_table_column_formats(&mut state.state, &updated, Some(&current), default_style);
        sort_table_rows(&mut state, &sort);
        if pivot_source && current.name != updated.name {
            state.pivot_sources.remove(&current.name);
            state.pivot_sources.insert(updated.name.clone());
            for pivot in &mut state.ooxml.pivots {
                if pivot.source_table.as_ref() == Some(&current.name) {
                    pivot.source_table = Some(updated.name.clone());
                    pivot.source_renamed = true;
                }
            }
        }
        for (position, value) in headers.into_iter().chain(totals) {
            write_cell_value(&mut state, position, value);
        }
        let mut metadata = state
            .ooxml
            .tables
            .remove(&table_key(&current))
            .unwrap_or_default();
        metadata.dirty = true;
        #[expect(
            clippy::cast_possible_wrap,
            reason = "both row numbers have been validated against the Excel row limit"
        )]
        let delta = updated.first_row as isize - current.first_row as isize;
        metadata.resize_row_delta += delta;
        state.ooxml.tables.insert(table_key(&updated), metadata);
        state.tables[index] = updated;
        Ok(())
    }

    fn delete(&self) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        let mut state = self.state.borrow_mut();
        let (index, table) = self.resolve(&state, "delete")?;
        if state.pivot_sources.contains(&table.name) {
            return Err(PyValueError::new_err(
                "ExcelTable.delete: cannot delete a Pivot source Table",
            ));
        }
        let table = table.clone();
        let range = BlockBounds {
            sheet: table.sheet,
            first_row: table.first_row,
            first_column: table.first_column,
            last_row: table.last_row,
            last_column: table.last_column,
        };
        let context = format!(
            "ExcelTable.delete: {}!{}",
            state.worksheets[table.sheet],
            cell_range_reference(&table)
        );
        materialize_intersecting_write_blocks(
            &mut state,
            table.sheet,
            table.first_row,
            table.first_column,
            table.last_row,
            table.last_column,
        );
        state
            .hydrate_formula_groups()
            .map_err(|error| PyValueError::new_err(format!("{context}: {error}")))?;
        let change = domain::operations::clear_table_formula_groups(&mut state.state, range)
            .map_err(|error| PyValueError::new_err(format!("{context}: {error}")))?;
        record_formula_group_change(&mut state, change);
        for row in table.first_row..=table.last_row {
            for column in table.first_column..=table.last_column {
                let position = (table.sheet, row, column);
                state.values.remove(&position);
                state.ooxml.patches.remove(&position);
                state.styles.remove(&position);
                state.source_styles.remove(&position);
                state.ooxml.source_style_ids.remove(&position);
                state.ooxml.unmapped_cells.remove(&position);
                state.formula_caches.remove(&position);
                state.ooxml.clears.insert(position);
            }
        }
        state.ooxml.clear_grouped_links(range);
        state.tables.remove(index);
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
        let mut state = workbook.state.borrow().clone();
        materialize_values(&mut state);
        state.requires_commit = false;
        Self {
            state,
            render_formulas,
        }
    }

    fn render(&self, context: &Bound<'_, PyAny>) -> PyResult<Workbook> {
        let context = context
            .cast::<PyMapping>()
            .map_err(|_| PyTypeError::new_err("Template.render: context must be a Mapping"))?;
        let mut operation_log = self.state.operation_log.clone();
        let mut opened = OpenedWorkbook {
            state: self.state.state.clone(),
            metadata: self.state.ooxml.clone(),
        };
        opened.state.expand_template_sheets(default_style);
        let replacements = TemplateService::render(
            &mut opened,
            &OoxmlCodec,
            &PythonTemplateContext {
                context,
                timezone: &self.state.defaults.timezone,
            },
            self.render_formulas,
            self.state.ooxml.stored_formula_length(),
            |block, count| operation_log.repeat_styles(block, count),
        )?;
        let mut session = WorkbookSession {
            state: opened.state,
            ooxml: opened.metadata,
            operation_log,
        };
        for position @ (sheet, row, column) in replacements {
            materialize_intersecting_style_blocks(&mut session, sheet, row, column, row, column);
            if let Some(value) = session.values.get(&position).cloned() {
                apply_inferred_format(
                    &mut session.state,
                    position,
                    &value,
                    FormatOrigin::Template,
                    default_style,
                );
            }
        }
        Ok(Workbook {
            state: Rc::new(RefCell::new(session)),
        })
    }
}

fn render_template_text_with_item(
    text: &str,
    context: &Bound<'_, PyMapping>,
    item: Option<&Bound<'_, PyAny>>,
    timezone: &str,
    source: (&str, usize, usize),
) -> PyResult<(CellValue, FormulaCache)> {
    let mut output = String::new();
    let mut remaining = text;
    while let Some(start) = remaining
        .as_bytes()
        .windows(2)
        .position(|pair| matches!(pair, b"{{" | b"}}"))
    {
        output.push_str(&remaining[..start]);
        remaining = &remaining[start..];
        // Consume an escape only outside a placeholder, in the original text.
        if remaining.starts_with("{{{{") || remaining.starts_with("}}}}") {
            output.push_str(&remaining[..2]);
            remaining = &remaining[4..];
            continue;
        }
        let after = remaining
            .strip_prefix("{{")
            .ok_or_else(|| PyValueError::new_err("Template: malformed placeholder"))?;
        let end = after
            .find("}}")
            .ok_or_else(|| PyValueError::new_err("Template: malformed placeholder"))?;
        let path = after[..end].trim();
        let value = if let Some(path) = path.strip_prefix("root.") {
            template_path(context, path, source)?
        } else if let Some(path) = path.strip_prefix("item.") {
            let item =
                item.ok_or_else(|| PyValueError::new_err("Template: malformed placeholder"))?;
            template_path(item, path, source)?
        } else {
            return Err(PyValueError::new_err("Template: malformed placeholder"));
        };
        if remaining.len() == text.len() && end + 2 == after.len() {
            if let Ok(formula) = value.extract::<PyRef<'_, FormulaValue>>() {
                return Ok((
                    CellValue::Formula(formula.expression.clone()),
                    formula.cached_value.clone(),
                ));
            }
            return Ok((template_cell_value(&value, timezone, Some(source))?, None));
        }
        output.push_str(&template_interpolation(&value)?);
        remaining = &after[end + 2..];
    }
    output.push_str(remaining);
    Ok((CellValue::Text(output), None))
}

fn template_cell_context((sheet, row, column): (&str, usize, usize)) -> String {
    format!("Template.render: {sheet}!{}", cell_reference(row, column))
}

fn template_cell_value(
    value: &Bound<'_, PyAny>,
    timezone: &str,
    source: Option<(&str, usize, usize)>,
) -> PyResult<CellValue> {
    if is_missing_scalar(value)? {
        return Ok(CellValue::Blank);
    }
    let context = source.map(template_cell_context);
    let datetime = PyModule::import(value.py(), "datetime")?;
    if value.is_instance(&datetime.getattr("datetime")?)? {
        return datetime_from_python_in_timezone(
            value,
            timezone,
            context.as_deref().unwrap_or("Template"),
        )
        .map(CellValue::DateTime);
    }
    if value.is_instance(&datetime.getattr("date")?)? {
        return Ok(CellValue::Date(date_from_python(value)?));
    }
    cell_value_from_python(value, timezone, context.as_deref().unwrap_or("write"))
}

fn render_template_formula(
    expression: &str,
    context: &Bound<'_, PyMapping>,
    source: (&str, usize, usize),
) -> PyResult<String> {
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
            let value = template_path(context, path, source)?;
            output.push_str(&template_formula_literal(&value)?);
            remaining = &after[end + 2..];
        } else if remaining.starts_with("}}") {
            return Err(PyValueError::new_err("Template: malformed placeholder"));
        } else {
            let Some(ch) = remaining.chars().next() else {
                break;
            };
            output.push(ch);
            remaining = &remaining[ch.len_utf8()..];
        }
    }
    Ok(output)
}

fn template_formula_literal(value: &Bound<'_, PyAny>) -> PyResult<String> {
    if let Ok(value) = value.extract::<PyRef<'_, FormulaValue>>() {
        return Ok(value.expression.clone());
    }
    match template_cell_value(value, "UTC", None)? {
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

fn template_field<'py>(
    mapping: &Bound<'py, PyMapping>,
    key: &str,
) -> PyResult<Option<Bound<'py, PyAny>>> {
    // Guard dict.__missing__ without asking a generic Mapping to fetch the value twice.
    if let Ok(dict) = mapping.cast::<PyDict>() {
        if !dict.contains(key)? {
            return Ok(None);
        }
    } else if mapping.is_instance_of::<PyMappingProxy>() {
        let keys = mapping.call_method0("keys")?;
        if keys.is_instance_of::<PyDictKeys>() && !keys.contains(key)? {
            return Ok(None);
        }
    }
    match mapping.get_item(key) {
        Ok(value) => Ok(Some(value)),
        Err(error) if error.is_instance_of::<PyKeyError>(mapping.py()) => Ok(None),
        Err(error) => Err(error),
    }
}

fn template_path<'py>(
    context: &Bound<'py, PyAny>,
    path: &str,
    source: (&str, usize, usize),
) -> PyResult<Bound<'py, PyAny>> {
    let mut value = context.clone();
    for part in path.split('.') {
        let mapping = value.cast::<PyMapping>().map_err(|_| {
            PyTypeError::new_err(format!(
                "{}: expected a Mapping for path {path}",
                template_cell_context(source)
            ))
        })?;
        value = template_field(mapping, part)?.ok_or_else(|| {
            PyValueError::new_err(format!(
                "{}: missing path {path}",
                template_cell_context(source)
            ))
        })?;
    }
    Ok(value)
}

fn template_interpolation(value: &Bound<'_, PyAny>) -> PyResult<String> {
    if is_missing_scalar(value)? {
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

fn argument_message(
    operation: &str,
    parameter: &str,
    reason: &str,
    location: Option<&str>,
) -> String {
    match location {
        Some(location) => format!("{operation}: {parameter} {reason} ({location})"),
        None => format!("{operation}: {parameter} {reason}"),
    }
}

fn column_from_python(
    value: &Bound<'_, PyAny>,
    operation: &str,
    parameter: &str,
    sheet: Option<&str>,
) -> PyResult<usize> {
    let message = |reason: &str| argument_message(operation, parameter, reason, sheet);
    let name = value
        .cast::<PyString>()
        .map_err(|_| PyTypeError::new_err(message("must be a column name")))?;
    let name = name
        .to_str()
        .map_err(|_| PyValueError::new_err(message("is invalid")))?;
    domain::limits::column_index(name)
        .ok_or_else(|| PyValueError::new_err(message(&format!("{name:?} must be in A..XFD"))))
}

// Defer argument errors until the binding knows the operation and worksheet.
enum AddressArgument {
    Text(String),
    WrongType,
}

impl<'a, 'py> FromPyObject<'a, 'py> for AddressArgument {
    type Error = PyErr;

    fn extract(value: Borrowed<'a, 'py, PyAny>) -> PyResult<Self> {
        if value.is_instance_of::<PyString>() {
            String::extract(value).map(Self::Text)
        } else {
            Ok(Self::WrongType)
        }
    }
}

impl AddressArgument {
    fn text(self, operation: &str, parameter: &str, sheet: &str) -> PyResult<String> {
        match self {
            Self::Text(text) => Ok(text),
            Self::WrongType => Err(PyTypeError::new_err(argument_message(
                operation,
                parameter,
                "must be a string",
                Some(sheet),
            ))),
        }
    }
}

enum IntegerArgument<T = usize> {
    Value(T),
    OutOfRange,
    WrongType,
}

impl<'a, 'py, T: FromPyObject<'a, 'py, Error = PyErr>> FromPyObject<'a, 'py>
    for IntegerArgument<T>
{
    type Error = PyErr;

    fn extract(value: Borrowed<'a, 'py, PyAny>) -> PyResult<Self> {
        if value.is_instance_of::<PyBool>() {
            return Ok(Self::WrongType);
        }
        match T::extract(value) {
            Ok(number) => Ok(Self::Value(number)),
            Err(error) if error.is_instance_of::<PyOverflowError>(value.py()) => {
                Ok(Self::OutOfRange)
            }
            Err(error) if error.is_instance_of::<PyTypeError>(value.py()) => Ok(Self::WrongType),
            Err(error) => Err(error),
        }
    }
}

impl<T> IntegerArgument<T> {
    fn unsigned(self, operation: &str, parameter: &str, location: Option<&str>) -> PyResult<T> {
        let message = |reason: &str| argument_message(operation, parameter, reason, location);
        match self {
            Self::Value(value) => Ok(value),
            Self::OutOfRange => Err(PyValueError::new_err(message("is out of range"))),
            Self::WrongType => Err(PyTypeError::new_err(message("must be an integer"))),
        }
    }

    fn load_limit(self, parameter: &str) -> PyResult<T>
    where
        T: From<u8> + PartialEq,
    {
        let value = self.unsigned("LoadLimits", parameter, None)?;
        if value == T::from(0) {
            return Err(PyValueError::new_err(format!(
                "LoadLimits: {parameter} must be positive"
            )));
        }
        Ok(value)
    }
}

impl IntegerArgument {
    fn row_number(self, operation: &str, sheet: &str) -> PyResult<usize> {
        let row = self.unsigned(operation, "row", Some(sheet))?;
        if !(1..=domain::limits::MAX_ROWS).contains(&row) {
            return Err(PyValueError::new_err(format!(
                "{operation}: invalid row ({sheet}!{row})"
            )));
        }
        Ok(row)
    }
}

#[pymethods]
impl BatchConfig {
    #[new]
    #[pyo3(
        signature = (
            start_row=IntegerArgument::Value(1), start_column=None, *,
            end_column, batch_size=IntegerArgument::Value(1000), metadata=false
        ),
        text_signature = "(start_row=1, start_column=None, *, end_column, batch_size=1000, metadata=False)"
    )]
    fn new(
        start_row: IntegerArgument,
        start_column: Option<&Bound<'_, PyAny>>,
        end_column: &Bound<'_, PyAny>,
        batch_size: IntegerArgument,
        metadata: bool,
    ) -> PyResult<Self> {
        let start_row = start_row.unsigned("BatchConfig", "start_row", None)?;
        let batch_size = batch_size.unsigned("BatchConfig", "batch_size", None)?;
        if !(1..=domain::limits::MAX_ROWS).contains(&start_row) {
            return Err(PyValueError::new_err(format!(
                "BatchConfig: start_row {start_row} is outside worksheet bounds"
            )));
        }
        if batch_size == 0 {
            return Err(PyValueError::new_err(
                "BatchConfig: batch_size must be positive",
            ));
        }
        let start_column = match start_column {
            Some(column) => column_from_python(column, "BatchConfig", "start_column", None)?,
            None => 0,
        };
        let end_column = column_from_python(end_column, "BatchConfig", "end_column", None)?;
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
            Ok(Err(BatchScanError::Value(error))) => Err(PyValueError::new_err(error)),
            Ok(Err(BatchScanError::Io(error))) => {
                Err(PyOSError::new_err(format!("scan_batches: {error}")))
            }
            Err(_) => Err(pyo3::exceptions::PyStopIteration::new_err("")),
        }
    }
    fn close(&mut self) {
        self.scan.close();
    }
}

/// Stream rows from XLSX bytes or a path. None uses the default LoadLimits.
/// A limit violation raises OSError during iteration and exhausts the scanner.
/// Previously returned batches remain usable.
#[pyfunction]
#[pyo3(signature = (source, *, sheet, config, load_limits=None))]
fn scan_batches(
    source: &Bound<'_, PyAny>,
    sheet: String,
    config: &BatchConfig,
    load_limits: Option<PyRef<'_, LoadLimits>>,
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
        limits: application_load_limits(load_limits.as_deref().unwrap_or(&LoadLimits::default())),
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
        let font_changed = match &self.font {
            FontStylePatch::Unset => false,
            FontStylePatch::Reset => {
                style.font = default_font();
                true
            }
            FontStylePatch::Set(patch) => {
                apply_font_patch(&mut style.font, patch);
                *patch != FontPatch::default()
            }
        };
        let fill_changed = match &self.fill {
            FillStylePatch::Unset => false,
            FillStylePatch::Reset => {
                style.fill = default_fill();
                true
            }
            FillStylePatch::Set(patch) => {
                apply_fill_patch(&mut style.fill, patch);
                *patch != FillPatch::default()
            }
        };
        let border_changed = match &self.border {
            BorderStylePatch::Unset => false,
            BorderStylePatch::Reset => {
                style.border = default_border();
                true
            }
            BorderStylePatch::Set(patch) => {
                apply_border_patch(std::sync::Arc::make_mut(&mut style.border), patch)
            }
        };
        let alignment_changed = match &self.alignment {
            AlignmentStylePatch::Unset => false,
            AlignmentStylePatch::Reset => {
                style.alignment = default_alignment();
                true
            }
            AlignmentStylePatch::Set(patch) => {
                apply_alignment_patch(&mut style.alignment, patch);
                *patch != AlignmentPatch::default()
            }
        };
        let format_changed = !matches!(self.patch, NumberFormatPatch::Unset);
        if format_changed {
            style.number_format_origin = NumberFormatOrigin::Explicit;
        }
        if let Some(source) = &mut style.source {
            source.number_format_changed |= format_changed;
            source.font_changed |= font_changed;
            source.fill_changed |= fill_changed;
            source.border_changed |= border_changed;
            source.alignment_changed |= alignment_changed;
            source.alignment_reset |= matches!(self.alignment, AlignmentStylePatch::Reset);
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
        number_format_origin: NumberFormatOrigin::Automatic,
        source: Default::default(),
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
            patch: full_border_side_patch(&BorderSideData::default()),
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

fn apply_border_patch(border: &mut BorderData, patch: &BorderPatch) -> bool {
    let mut changed = false;
    for (side, part) in [
        (&mut border.left, &patch.left),
        (&mut border.right, &patch.right),
        (&mut border.top, &patch.top),
        (&mut border.bottom, &patch.bottom),
        (&mut border.diagonal, &patch.diagonal),
    ] {
        match part {
            BorderSideStylePatch::Unset => {}
            BorderSideStylePatch::Reset => {
                *side = BorderSideData::default();
                changed = true;
            }
            BorderSideStylePatch::Set(patch) => {
                if let Some(style) = &patch.style {
                    side.style = style.clone();
                    changed = true;
                }
                if let Some(color) = &patch.color {
                    side.color = color.clone();
                    side.source_color = None;
                    changed = true;
                }
            }
        }
    }
    changed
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
    fn to_xlsx_bytes(&self) -> Result<Vec<u8>, ApplicationError> {
        let session = self.state.borrow();
        WorkbookService::new(OoxmlCodec, FileSystemStorage).to_bytes(&session.state, &session.ooxml)
    }

    fn save_to_path(&self, path: &Path) -> Result<(), ApplicationError> {
        let session = self.state.borrow();
        WorkbookService::new(OoxmlCodec, FileSystemStorage).save_path(
            path,
            &session.state,
            &session.ooxml,
        )
    }
}

type TableTotals = Vec<(domain::operations::Position, CellValue)>;

impl WorkbookSession {
    fn batch_settings(&self) -> (String, Option<StoredFormulaLength>) {
        (
            self.defaults.timezone.clone(),
            self.ooxml.stored_formula_length(),
        )
    }

    fn ensure_writable(&self) -> PyResult<()> {
        domain::operations::ensure_writable(self.read_only)
            .map_err(|error| PyTypeError::new_err(error.to_string()))
    }

    fn prepare_table_totals(
        &mut self,
        table: &TableData,
        source_row: usize,
        current: Option<&TableData>,
        context: &str,
    ) -> PyResult<TableTotals> {
        self.hydrate_formula_groups()
            .map_err(|error| PyValueError::new_err(format!("{context}: {error}")))?;
        domain::operations::validate_table_totals(
            table,
            source_row,
            current,
            &self.formula_groups,
            |position| self.ooxml.table_cell(self, position),
        )
        .map_err(|error| PyValueError::new_err(format!("{context}: {error}")))?;
        let mut totals = Vec::new();
        for (column, formula) in domain::formulas::table_subtotals(table) {
            let position = (table.sheet, table.last_row, column);
            // Validation already rejected replacement of an unmapped value.
            // Only a formula may need rebuilding after a rename.
            if current.is_some_and(|old| {
                self.ooxml.has_unmapped_value(position)
                    || (table.keeps_total(old, column)
                        && matches!(self.values.get(&position), Some(CellValue::Formula(_))))
            }) {
                continue;
            }
            domain::formulas::validate_length_at(
                &formula,
                &self.worksheets[table.sheet],
                table.last_row,
                column,
                self.ooxml.stored_formula_length(),
            )
            .map_err(|error| PyValueError::new_err(format!("{context}: {error}")))?;
            totals.push((position, CellValue::Formula(formula)));
        }
        Ok(totals)
    }

    fn prepare_table_changes(
        &mut self,
        sort: &TableSort<'_>,
        header_shift: usize,
        changed_totals: &[domain::operations::Position],
        context: &str,
    ) -> PyResult<()> {
        let body = sort.body();
        if body.is_none() && changed_totals.is_empty() {
            return Ok(());
        }
        self.hydrate_formula_groups()
            .map_err(|error| PyValueError::new_err(format!("{context}: {error}")))?;
        let change = domain::operations::prepare_table_changes(
            &mut self.state,
            body,
            header_shift,
            changed_totals,
            |bounds| self.ooxml.unmapped_value_in(bounds),
        )
        .map_err(|error| PyValueError::new_err(format!("{context}: {error}")))?;
        record_formula_group_change(self, change);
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
        self.hydrate_formula_groups().map_err(PyValueError::new_err)
    }

    fn hydrate_formula_groups(&mut self) -> Result<(), String> {
        WorkbookService::new(OoxmlCodec, FileSystemStorage)
            .hydrate_formula_groups(&mut self.state, &mut self.ooxml)
            .map_err(|error| error.to_string())
    }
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

impl Worksheet {
    fn write_address(
        &self,
        operation: &str,
        parameter: &str,
        address: AddressArgument,
    ) -> PyResult<(String, String)> {
        let state = self.state.borrow();
        let sheet = &state.worksheets[self.index];
        let address = address.text(operation, parameter, sheet)?;
        state.ensure_writable()?;
        let context = format!("{operation}: {sheet}!{address}");
        Ok((address, context))
    }

    fn range_with_context(
        &self,
        address: &str,
        context: impl std::fmt::Display,
    ) -> PyResult<Range> {
        let (first_row, first_column, last_row, last_column) = cell_range(address, context)?;
        Ok(Range {
            sheet: self.index,
            first_row,
            first_column,
            last_row,
            last_column,
            state: Rc::clone(&self.state),
        })
    }

    fn table_handle(&self, table: &TableData) -> ExcelTable {
        ExcelTable {
            id: table.id.clone(),
            state: Rc::clone(&self.state),
        }
    }

    fn attach_table(
        &self,
        state: &mut WorkbookSession,
        table: TableData,
        totals: TableTotals,
    ) -> ExcelTable {
        let handle = self.table_handle(&table);
        for (position, value) in totals {
            write_cell_value(state, position, value);
        }
        state.tables.push(table);
        handle
    }

    fn write_table(
        &self,
        context: &str,
        (row, column): (usize, usize),
        rows: Vec<Vec<CellValue>>,
        formula_caches: FormulaCacheRows,
        width: usize,
        spec: TableSpec,
    ) -> PyResult<ExcelTable> {
        let headers = if let Some(headers) = spec.headers {
            headers
        } else if spec.header_first_row {
            rows[0]
                .iter()
                .map(|value| table_header(Some(value), context))
                .collect::<PyResult<Vec<_>>>()?
        } else {
            return Err(PyValueError::new_err(format!(
                "{context}: table requires headers or header_first_row=True"
            )));
        };
        let table = TableData {
            id: TableId::default(),
            sheet: self.index,
            first_row: row,
            first_column: column,
            last_row: row + rows.len() - 1 + usize::from(spec.totals.is_some()),
            last_column: column + width - 1,
            has_header_row: true,
            headers,
            name: spec.name.unwrap_or_default(),
            style: spec.style,
            totals: spec.totals,
            column_formats: spec.column_formats,
            sort_by: spec.sort_by,
        };
        table
            .validate_body(None)
            .map_err(|error| PyValueError::new_err(format!("{context}: {error}")))?;
        let (table, totals) = prepare_table(&mut self.state.borrow_mut(), table, 0, context)?;
        let sort = prepare_table_sort(&table, |r, c| Some(rows[r - row][c - column].clone()))
            .map_err(|error| PyValueError::new_err(format!("{context}: {error}")))?;
        write_batch(
            self.index,
            &self.state,
            row,
            column,
            rows,
            formula_caches,
            context,
        )?;
        let mut state = self.state.borrow_mut();
        materialize_intersecting_write_blocks(
            &mut state,
            self.index,
            row,
            column,
            table.last_row,
            table.last_column,
        );
        state.expand_dense(default_style);
        apply_table_column_formats(&mut state.state, &table, None, default_style);
        sort_table_rows(&mut state, &sort);
        Ok(self.attach_table(&mut state, table, totals))
    }
}

#[pymethods]
impl Worksheet {
    #[getter]
    fn name(&self) -> String {
        self.state.borrow().worksheets[self.index].clone()
    }

    fn set_named_style(&self, address: AddressArgument, name: String) -> PyResult<()> {
        let mut state = self.state.borrow_mut();
        let sheet = &state.worksheets[self.index];
        let address = address.text("set_named_style", "address", sheet)?;
        state.ensure_writable()?;
        let (row, column) =
            cell_position(&address, format_args!("set_named_style: {sheet}!{address}"))?;
        state.ensure_formula_groups()?;
        state.validate_formula_group_change(self.index, row, column, row, column, false)?;
        let style = state
            .named_styles
            .get(&name)
            .cloned()
            .ok_or_else(|| PyErr::new::<pyo3::exceptions::PyKeyError, _>(name))?;
        materialize_intersecting_write_blocks(&mut state, self.index, row, column, row, column);
        state.styles.insert((self.index, row, column), style);
        Ok(())
    }

    fn set_column_width(&self, column: &Bound<'_, PyAny>, width: f64) -> PyResult<()> {
        let mut state = self.state.borrow_mut();
        state.ensure_writable()?;
        let sheet = &state.worksheets[self.index];
        let column = column_from_python(column, "set_column_width", "column", Some(sheet))?;
        if !width.is_finite() || width <= 0.0 {
            return Err(PyValueError::new_err(format!(
                "set_column_width: width must be positive ({sheet})"
            )));
        }
        let previous = state.column_widths.insert((self.index, column), width);
        state.ooxml.recalculate_on_open |= previous != Some(width);
        Ok(())
    }

    fn set_row_height(&self, row: IntegerArgument, height: f64) -> PyResult<()> {
        let mut state = self.state.borrow_mut();
        state.ensure_writable()?;
        let sheet = &state.worksheets[self.index];
        let row = row.row_number("set_row_height", sheet)?;
        if !height.is_finite() || height <= 0.0 {
            return Err(PyValueError::new_err(format!(
                "set_row_height: invalid height ({sheet}!{row})"
            )));
        }
        let previous = state.row_heights.insert((self.index, row - 1), height);
        state.ooxml.recalculate_on_open |= previous != Some(height);
        Ok(())
    }

    fn freeze_panes(&self, rows: IntegerArgument, columns: IntegerArgument) -> PyResult<()> {
        let mut state = self.state.borrow_mut();
        state.ensure_writable()?;
        let sheet = &state.worksheets[self.index];
        let rows = rows.unsigned("freeze_panes", "rows", Some(sheet))?;
        let columns = columns.unsigned("freeze_panes", "columns", Some(sheet))?;
        domain::operations::freeze_panes(&mut state.state, self.index, rows, columns).map_err(
            |error| {
                PyValueError::new_err(format!(
                    "{error} ({}: rows={rows}, columns={columns})",
                    state.worksheets[self.index]
                ))
            },
        )?;
        if state.ooxml.origin.is_some() {
            state.ooxml.changed_panes.insert(self.index);
        }
        Ok(())
    }

    fn column_width(&self, column: &Bound<'_, PyAny>) -> PyResult<Option<f64>> {
        let state = self.state.borrow();
        let sheet = &state.worksheets[self.index];
        let column = column_from_python(column, "column_width", "column", Some(sheet))?;
        Ok(state.column_widths.get(&(self.index, column)).copied())
    }

    fn row_height(&self, row: IntegerArgument) -> PyResult<Option<f64>> {
        let state = self.state.borrow();
        let row = row.row_number("row_height", &state.worksheets[self.index])?;
        Ok(state.row_heights.get(&(self.index, row - 1)).copied())
    }

    fn frozen_panes(&self) -> Option<(usize, usize)> {
        self.state.borrow().freeze_panes.get(&self.index).copied()
    }

    #[pyo3(
        signature = (row, count=IntegerArgument::Value(1), format_from="above".to_owned()),
        text_signature = "($self, row, count=1, format_from='above')"
    )]
    fn insert_rows(
        &self,
        row: IntegerArgument,
        count: IntegerArgument,
        format_from: String,
    ) -> PyResult<()> {
        let mut state = self.state.borrow_mut();
        state.ensure_writable()?;
        let sheet = &state.worksheets[self.index];
        let row = row.row_number("insert_rows", sheet)?;
        let location = format!("{sheet}!{row}");
        let count = count.unsigned("insert_rows", "count", Some(&location))?;
        let error = |message: &str| PyValueError::new_err(format!("{message} ({location})"));
        if count == 0 || count > domain::limits::MAX_ROWS - row + 1 {
            return Err(error("insert_rows: invalid count"));
        }
        if format_from != "above" && format_from != "below" {
            return Err(error("insert_rows: format_from must be above or below"));
        }
        if state.requires_commit {
            return Err(error(
                "insert_rows: call workbook.commit() before a structural edit",
            ));
        }
        insert_rows(&mut state, self.index, row - 1, count, &format_from)
            .map_err(|message| error(&message))
    }

    /// Create a table over an A1 range using the supplied specification.
    ///
    /// Include at least one data row. An entirely blank row counts.
    /// With spec.headers the whole input range contains data.
    ///
    /// Call Workbook.commit() after writes on any sheet before inserting a header
    /// row with spec.headers or sorting existing rows with spec.sort_by.
    ///
    /// Raises:
    ///     ValueError: The range or table configuration is invalid, or pending
    ///         writes require commit() before header insertion or sorting.
    fn add_table(
        &self,
        range: AddressArgument,
        spec: PyRef<'_, TableSpec>,
    ) -> PyResult<ExcelTable> {
        let (range, context) = self.write_address("add_table", "range", range)?;
        let (first_row, first_column, last_row, last_column) = cell_range(&range, &context)?;
        let mut state = self.state.borrow_mut();
        let spec = spec.clone();
        if spec.headers.is_none() && !spec.header_first_row {
            return Err(PyValueError::new_err(format!(
                "{context}: specify headers or header_first_row=True"
            )));
        }
        let insert_header = spec.headers.is_some();
        let header_shift = usize::from(insert_header);
        let mut table = TableData {
            id: TableId::default(),
            sheet: self.index,
            first_row,
            first_column,
            last_row: last_row + header_shift + usize::from(spec.totals.is_some()),
            last_column,
            has_header_row: true,
            headers: spec.headers.unwrap_or_default(),
            name: spec.name.unwrap_or_default(),
            style: spec.style,
            totals: spec.totals,
            column_formats: spec.column_formats,
            sort_by: spec.sort_by,
        };
        table
            .validate_body(None)
            .map_err(|error| PyValueError::new_err(format!("{context}: {error}")))?;
        if state.requires_commit && (insert_header || !table.sort_by.is_empty()) {
            return Err(PyValueError::new_err(format!(
                "{context}: call workbook.commit() before inserting a header row or sorting"
            )));
        }
        materialize_intersecting_write_blocks(
            &mut state,
            self.index,
            first_row,
            first_column,
            last_row,
            last_column,
        );
        state.expand_dense(default_style);
        if !insert_header {
            table.headers = (first_column..=last_column)
                .map(|column| {
                    table_header(state.values.get(&(self.index, first_row, column)), &context)
                })
                .collect::<PyResult<Vec<_>>>()?;
        }
        let (table, totals) = prepare_table(&mut state, table, header_shift, &context)?;
        let sort = prepare_table_sort(&table, |row, col| {
            state
                .ooxml
                .cell_value(&state, (self.index, row - header_shift, col))
        })
        .map_err(|error| PyValueError::new_err(format!("{context}: {error}")))?;
        state.prepare_table_changes(&sort, header_shift, &[], &context)?;
        if insert_header {
            materialize_intersecting_write_blocks(
                &mut state,
                self.index,
                first_row.saturating_sub(1),
                0,
                1_048_575,
                16_383,
            );
            insert_rows(&mut state, self.index, first_row, 1, "above").map_err(|error| {
                let reason = error.strip_prefix("insert_rows: ").unwrap_or(&error);
                PyValueError::new_err(format!("{context}: {reason}"))
            })?;
            for (column, header) in table.headers.iter().enumerate() {
                let position = (self.index, first_row, first_column + column);
                let value = CellValue::Text(header.clone());
                write_cell_value(&mut state, position, value);
            }
        }
        apply_table_column_formats(&mut state.state, &table, None, default_style);
        sort_table_rows(&mut state, &sort);
        Ok(self.attach_table(&mut state, table, totals))
    }

    fn tables(&self) -> Vec<ExcelTable> {
        self.state
            .borrow()
            .tables
            .iter()
            .filter(|table| table.sheet == self.index)
            .map(|table| self.table_handle(table))
            .collect()
    }

    fn table(&self, name: String) -> PyResult<ExcelTable> {
        self.state
            .borrow()
            .tables
            .iter()
            .find(|table| table.sheet == self.index && table.name.eq_ignore_ascii_case(&name))
            .map(|table| self.table_handle(table))
            .ok_or_else(|| PyValueError::new_err(format!("table: table not found: {name}")))
    }

    fn merge(&self, range: AddressArgument) -> PyResult<()> {
        let (range, context) = self.write_address("merge", "range", range)?;
        let (first_row, first_column, last_row, last_column) = cell_range(&range, &context)?;
        let state = &mut *self.state.borrow_mut();
        let merge = Merge {
            sheet: self.index,
            first_row,
            first_column,
            last_row,
            last_column,
        };
        state
            .hydrate_formula_groups()
            .map_err(|error| PyValueError::new_err(format!("{context}: {error}")))?;
        materialize_intersecting_values(
            state,
            self.index,
            first_row,
            first_column,
            last_row,
            last_column,
        );
        let (interior, change) = domain::operations::merge(&mut state.state, merge, |position| {
            if state.ooxml.origin.is_some() {
                state.ooxml.clears.insert(position);
            }
        })
        .map_err(|error| PyValueError::new_err(format!("{context}: {error}")))?;
        state.ooxml.recalculate_on_open = true;
        // XML-only cells and hyperlink ranges need not have an entry in the domain.
        for area in interior {
            clear_cell_metadata(&mut state.ooxml, area);
            take_intersecting_styles(state, area, |_, _| {});
        }
        record_formula_group_change(state, change);
        Ok(())
    }

    fn unmerge(&self, range: AddressArgument) -> PyResult<()> {
        let (range, context) = self.write_address("unmerge", "range", range)?;
        let (first_row, first_column, last_row, last_column) = cell_range(&range, &context)?;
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
        .map_err(|error| PyValueError::new_err(format!("{context}: {error}")))?;
        state.ooxml.recalculate_on_open = true;
        Ok(())
    }

    fn clear(&self) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        let mut state = self.state.borrow_mut();
        let cleared_tables = state
            .tables
            .iter()
            .filter(|table| table.sheet == self.index)
            .map(|table| table.name.clone())
            .collect::<HashSet<_>>();
        if state.ooxml.pivots.iter().any(|pivot| {
            pivot.output_range.sheet != self.index
                && pivot
                    .source_table
                    .as_deref()
                    .is_some_and(|table| cleared_tables.contains(table))
        }) {
            return Err(PyValueError::new_err(
                "Worksheet.clear: cannot clear a Pivot source Table on another sheet",
            ));
        }
        materialize_intersecting_write_blocks(&mut state, self.index, 0, 0, 1_048_575, 16_383);
        state.ensure_formula_groups()?;
        domain::operations::clear_worksheet(&mut state.state, self.index)
            .map_err(|error| PyValueError::new_err(error.to_string()))?;
        state
            .ooxml
            .tables
            .retain(|(sheet, _), _| *sheet != self.index);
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
            .unmapped_cells
            .retain(|(sheet, _, _), _| *sheet != self.index);
        state
            .ooxml
            .grouped_links
            .retain(|(sheet, _, _), _| *sheet != self.index);
        state
            .ooxml
            .row_attribute_sources
            .retain(|(sheet, _), _| *sheet != self.index);
        state
            .ooxml
            .clears
            .retain(|(sheet, _, _)| *sheet != self.index);
        state
            .ooxml
            .pivots
            .retain(|pivot| pivot.output_range.sheet != self.index);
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

    fn range(&self, address: AddressArgument) -> PyResult<Range> {
        let sheet = &self.state.borrow().worksheets[self.index];
        let address = address.text("range", "address", sheet)?;
        self.range_with_context(&address, format_args!("range: {sheet}!{address}"))
    }

    fn fill_range(&self, address: AddressArgument, value: &Bound<'_, PyAny>) -> PyResult<()> {
        let (address, context) = self.write_address("fill_range", "address", address)?;
        self.range_with_context(&address, &context)?
            .fill_with_context(value, Some(context))
    }

    fn cell(&self, address: AddressArgument) -> PyResult<Cell> {
        let mut state = self.state.borrow_mut();
        let sheet = &state.worksheets[self.index];
        let address = address.text("cell", "address", sheet)?;
        let (row, column) = cell_position(&address, format_args!("cell: {sheet}!{address}"))?;
        materialize_intersecting_write_blocks(&mut state, self.index, row, column, row, column);
        let value = state.ooxml.cell_value(&state, (self.index, row, column));
        let style = state
            .direct_style((self.index, row, column), default_style)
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

    /// Write one semantic value to a cell.
    ///
    /// The formula alias accepts a string or Formula. Exceeding 8192 Unicode
    /// characters before or after adding function prefixes raises ValueError.
    /// One leading '=' does not count towards the limit.
    #[pyo3(signature = (address, **aliases))]
    fn write(&self, address: AddressArgument, aliases: Option<&Bound<'_, PyDict>>) -> PyResult<()> {
        let (address, context) = self.write_address("write", "address", address)?;
        let (row, column) = cell_position(&address, &context)?;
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
                style = Some(value.extract::<PyRef<'_, Style>>()?);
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
            "text" | "number" | "money" | "percent" | "boolean" | "date" | "datetime" | "time"
            | "formula" | "link" | "error"
                if is_missing_scalar(&value)? =>
            {
                CellValue::Blank
            }
            "text" => CellValue::Text(value.extract::<String>()?),
            "number" | "money" | "percent" => {
                CellValue::Number(number_from_python(&value, &context)?)
            }
            "boolean" => CellValue::Boolean(value.extract::<bool>()?),
            "blank" if value.is(PyBool::new(value.py(), true)) => CellValue::Blank,
            "blank" => return Err(PyTypeError::new_err("write: blank must be True")),
            "date" => CellValue::Date(date_from_python(&value)?),
            "datetime" => CellValue::DateTime(datetime_from_python_in_timezone(
                &value,
                &defaults.timezone,
                &context,
            )?),
            "time" => CellValue::Number(time_from_python(&value)?),
            "formula" => {
                let expression = if let Some(formula) = &formula {
                    formula.expression.clone()
                } else {
                    value.extract::<String>()?
                };
                checked_formula(
                    expression,
                    &context,
                    self.state.borrow().ooxml.stored_formula_length(),
                )?
            }
            "link" => checked_link(link_from_python(&value)?, &context)?,
            "error" => CellValue::Error(error_from_python(&value)?),
            _ => return Err(PyTypeError::new_err("write: unknown semantic alias")),
        };
        let mut state = self.state.borrow_mut();
        materialize_intersecting_write_blocks(&mut state, self.index, row, column, row, column);
        let position = (self.index, row, column);
        prepare_write_range(&mut state, self.index, row, column, row, column, &context)?;
        let existing_style = state.direct_style(position, default_style);
        let format = match alias.as_str() {
            _ if matches!(value, CellValue::Blank) => None,
            "number" if style.is_some() || existing_style.is_none() => Some(defaults.number),
            "money" => Some(defaults.money),
            "percent" => Some(defaults.percent),
            "date" => Some(defaults.date),
            "datetime" => Some(defaults.datetime),
            "time" => Some(defaults.time),
            _ => None,
        };
        if let Some(style) = style {
            let mut base = default_style();
            if let Some(format) = format {
                base.number_format = format;
            }
            state.styles.insert(position, style.apply_to(base));
        } else if let Some(format) = format {
            let base = existing_style.unwrap_or_else(default_style);
            state
                .styles
                .insert(position, style_with_number_format(base, format));
        }
        write_cell_value(&mut state, position, value);
        if let Some(cache) = formula.and_then(|formula| formula.cached_value) {
            state.formula_caches.insert(position, cache);
        }
        state.requires_commit = true;
        Ok(())
    }

    fn write_row(&self, address: AddressArgument, values: &Bound<'_, PyAny>) -> PyResult<()> {
        let (address, context) = self.write_address("write_row", "address", address)?;
        let (row, column) = cell_position(&address, &context)?;
        let (timezone, stored_length) = self.state.borrow().batch_settings();
        let (values, formula_caches) =
            batch_cell_values(values, &timezone, &context, stored_length)?;
        write_batch(
            self.index,
            &self.state,
            row,
            column,
            vec![values],
            vec![formula_caches],
            &context,
        )
    }

    fn write_column(&self, address: AddressArgument, values: &Bound<'_, PyAny>) -> PyResult<()> {
        let (address, context) = self.write_address("write_column", "address", address)?;
        let (row, column) = cell_position(&address, &context)?;
        let (timezone, stored_length) = self.state.borrow().batch_settings();
        let (values, formula_caches) =
            batch_cell_values(values, &timezone, &context, stored_length)?;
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
            &context,
        )
    }

    /// Write a rectangular matrix. With a table, supply at least one data
    /// row in addition to the header. A row of blank cells counts.
    #[pyo3(signature = (address, values, table=None))]
    fn write_matrix(
        &self,
        address: AddressArgument,
        values: &Bound<'_, PyAny>,
        table: Option<PyRef<'_, TableSpec>>,
    ) -> PyResult<Option<ExcelTable>> {
        let (address, context) = self.write_address("write_matrix", "address", address)?;
        let (row, column) = cell_position(&address, &context)?;
        let (timezone, stored_length) = self.state.borrow().batch_settings();
        let buffer = buffer_matrix(values, (row, column), &context)?;
        let mut snapshot = Dense::default();
        let mut compact = table.is_none() && self.state.borrow().ooxml.origin.is_none();
        let (mut rows, mut formula_caches) = (Vec::new(), Vec::new());
        let mut width = 0;
        let mut height = 0;
        let mut rectangular = true;
        // The iterator may call back into Python or fail on its last item. Don't
        // borrow or publish anything in the session while consuming it.
        for item in buffer.as_ref().unwrap_or(values).try_iter()? {
            let (cells, caches) = batch_cell_values(&item?, &timezone, &context, stored_length)?;
            if height == 0 {
                width = cells.len();
            }
            rectangular &= width == cells.len();
            height += 1;
            if !rectangular {
                continue;
            }
            if compact {
                if snapshot.push_row((self.index, row + height - 1, column), &cells) {
                    continue;
                }
                // A late formula/link/error needs the general batch representation.
                let prefix = std::mem::take(&mut snapshot);
                for ((_, r, c), v) in prefix.cells() {
                    if c == column {
                        rows.push(Vec::with_capacity(width));
                        formula_caches.push(vec![None; width]);
                    }
                    rows[r - row].push(v.to_cell());
                }
                compact = false;
            }
            rows.push(cells);
            formula_caches.push(caches);
        }
        if !rectangular {
            return Err(PyValueError::new_err(format!(
                "{context}: matrix must be rectangular"
            )));
        }
        let Some(spec) = table else {
            if !snapshot.is_empty() {
                let bounds = BlockBounds {
                    sheet: self.index,
                    first_row: row,
                    first_column: column,
                    last_row: row + height - 1,
                    last_column: column + width - 1,
                };
                enqueue_write(
                    &self.state,
                    WriteBlock::Dense { bounds, snapshot },
                    &context,
                )?;
            } else {
                write_batch(
                    self.index,
                    &self.state,
                    row,
                    column,
                    rows,
                    formula_caches,
                    &context,
                )?;
            }
            return Ok(None);
        };
        let spec = spec.clone();
        if rows.is_empty() || rows[0].is_empty() {
            return Err(PyValueError::new_err(format!(
                "{context}: table data must not be empty"
            )));
        }
        let width = rows[0].len();
        if let Some(headers) = &spec.headers {
            rows.insert(0, headers.iter().cloned().map(CellValue::Text).collect());
            formula_caches.insert(0, vec![None; width]);
        }
        self.write_table(&context, (row, column), rows, formula_caches, width, spec)
            .map(Some)
    }

    /// Write an Arrow, pandas, or Polars frame. A frame with columns and no
    /// rows writes headers only. Requesting a table for such a frame raises
    /// ValueError before writing any headers.
    #[pyo3(signature = (address, values, table=None))]
    fn write_dataframe(
        &self,
        address: AddressArgument,
        values: &Bound<'_, PyAny>,
        table: Option<PyRef<'_, TableSpec>>,
    ) -> PyResult<Option<ExcelTable>> {
        let (address, context) = self.write_address("write_dataframe", "address", address)?;
        let (row, column) = cell_position(&address, &context)?;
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
        let mut checked_source_years = Vec::new();
        let dataframe = if module == "pandas" || module.starts_with("pandas.") {
            let pandas = PyModule::import(values.py(), "pandas")?;
            let multi_index = pandas.getattr("MultiIndex")?;
            let columns = values.getattr("columns")?;
            if values.getattr("index")?.is_instance(&multi_index)?
                || columns.is_instance(&multi_index)?
            {
                return Err(PyValueError::new_err(format!(
                    "{context}: pandas MultiIndex is not supported"
                )));
            }
            checked_source_years =
                validate_pandas_scalars(values, &pandas.getattr("NaT")?, &context)?;
            if columns.getattr("is_unique")?.is_truthy()? {
                let kwargs = PyDict::new(values.py());
                kwargs.set_item("preserve_index", false)?;
                table_type.call_method("from_pandas", (values,), Some(&kwargs))
            } else {
                // from_pandas rejects repeated labels before TableSpec can replace them.
                let mut names = Vec::new();
                let mut series = Vec::new();
                for item in values.call_method0("items")?.try_iter()? {
                    let item = item?;
                    names.push(item.get_item(0)?.str()?);
                    series.push(item.get_item(1)?);
                }
                table_type.call_method1("from_arrays", (series, names))
            }
            .map_err(|error| {
                if !error.is_instance_of::<PyOverflowError>(values.py()) {
                    return error;
                }
                let invalid = PyValueError::new_err(format!(
                    "{context}: value out of range for Arrow conversion"
                ));
                invalid.set_cause(values.py(), Some(error));
                invalid
            })?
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
        let timezone = self.state.borrow().defaults.timezone.clone();
        let zone = (timezone != "UTC")
            .then(|| zone_info(values.py(), &timezone))
            .transpose()?;
        let mut rows = arrow_table_values(
            dataframe.extract::<PyTable>()?,
            &context,
            zone.as_ref(),
            &checked_source_years,
        )?;
        let Some(spec) = table else {
            let formula_caches = empty_formula_caches(&rows);
            write_batch(
                self.index,
                &self.state,
                row,
                column,
                rows,
                formula_caches,
                &context,
            )?;
            return Ok(None);
        };
        let spec = spec.clone();
        let width = rows[0].len();
        if let Some(headers) = &spec.headers {
            rows[0] = headers.iter().cloned().map(CellValue::Text).collect();
        }
        let formula_caches = empty_formula_caches(&rows);
        self.write_table(&context, (row, column), rows, formula_caches, width, spec)
            .map(Some)
    }
}

fn validate_pandas_scalars(
    frame: &Bound<'_, PyAny>,
    nat: &Bound<'_, PyAny>,
    context: &str,
) -> PyResult<Vec<Vec<bool>>> {
    let numpy_dtype = PyModule::import(frame.py(), "numpy")?.getattr("dtype")?;
    let decimal = PyModule::import(frame.py(), "decimal")?.getattr("Decimal")?;
    let mut checked = Vec::new();
    for item in frame.call_method0("items")?.try_iter()? {
        let series = item?.get_item(1)?;
        let dtype = series.getattr("dtype")?;
        // Arrow masks NaN in NumPy float columns. Nullable pandas dtypes
        // have a separate null mask and must keep their missing values.
        if dtype.is_instance(&numpy_dtype)?
            && dtype.getattr("kind")?.eq("f")?
            && series.getattr("hasnans")?.is_truthy()?
        {
            return Err(invalid_number(context));
        }
        let categorical = dtype.eq("category")?;
        let value_dtype = if categorical {
            dtype.getattr("categories")?.getattr("dtype")?
        } else {
            dtype
        };
        let mut checked_rows = Vec::new();
        if value_dtype.eq("object")? {
            // Arrow can read the placeholder year 1972 from an out-of-range
            // pandas.Timestamp. Mixed Arrow scalars still need a later year check.
            for (row, value) in series.try_iter()?.enumerate() {
                let value = value?;
                if value.is_instance_of::<PyDateTime>() && !value.is(nat) {
                    datetime_year_from_python(&value, context)?;
                    checked_rows.resize(row, false);
                    checked_rows.push(true);
                } else if value.is_instance_of::<PyBool>() || value.is_instance_of::<PyString>() {
                    continue;
                } else if value.get_type().is_subclass(&decimal)? {
                    number_from_decimal(&value, &decimal, context)?;
                } else if value.is_instance_of::<PyInt>()
                    || value.is_instance_of::<PyFloat>()
                    || numpy_number_type(&value.get_type())?.is_some()
                {
                    // Iterating a categorical series yields NaN for a missing code.
                    if categorical
                        && value.is_instance_of::<PyFloat>()
                        && value.extract::<f64>()?.is_nan()
                    {
                        continue;
                    }
                    number_from_python(&value, context)?;
                }
            }
        }
        checked.push(checked_rows);
    }
    Ok(checked)
}

fn arrow_table_values(
    table: PyTable,
    context: &str,
    zone: Option<&Bound<'_, PyTzInfo>>,
    checked_source_years: &[Vec<bool>],
) -> PyResult<Vec<Vec<CellValue>>> {
    let (batches, schema) = table.into_inner();
    if schema.fields().is_empty() {
        return Err(PyValueError::new_err(format!(
            "{context}: dataframe must have at least one column"
        )));
    }
    let mut rows = vec![schema
        .fields()
        .iter()
        .map(|field| CellValue::Text(field.name().to_owned()))
        .collect()];
    for batch in batches {
        for row in 0..batch.num_rows() {
            let source_row = rows.len() - 1; // Exclude the header, include all previous batches.
            rows.push(
                batch
                    .columns()
                    .iter()
                    .zip(schema.fields())
                    .enumerate()
                    .map(|(column, (array, field))| {
                        let checked = checked_source_years
                            .get(column)
                            .and_then(|checked_rows| checked_rows.get(source_row))
                            .copied()
                            .unwrap_or(false);
                        arrow_cell_value(array, field.data_type(), row, checked, zone, context)
                    })
                    .collect::<PyResult<Vec<_>>>()?,
            );
        }
    }
    Ok(rows)
}

fn arrow_cell_value(
    array: &ArrayRef,
    data_type: &DataType,
    row: usize,
    source_year_checked: bool,
    zone: Option<&Bound<'_, PyTzInfo>>,
    context: &str,
) -> PyResult<CellValue> {
    if array.is_null(row) {
        return Ok(CellValue::Blank);
    }
    match data_type {
        DataType::Null => Ok(CellValue::Blank),
        DataType::Boolean => Ok(CellValue::Boolean(
            arrow_array::<BooleanArray>(array)?.value(row),
        )),
        DataType::Int8 => arrow_number(arrow_array::<Int8Array>(array)?.value(row), context),
        DataType::Int16 => arrow_number(arrow_array::<Int16Array>(array)?.value(row), context),
        DataType::Int32 => arrow_number(arrow_array::<Int32Array>(array)?.value(row), context),
        DataType::Int64 => arrow_number(arrow_array::<Int64Array>(array)?.value(row), context),
        DataType::UInt8 => arrow_number(arrow_array::<UInt8Array>(array)?.value(row), context),
        DataType::UInt16 => arrow_number(arrow_array::<UInt16Array>(array)?.value(row), context),
        DataType::UInt32 => arrow_number(arrow_array::<UInt32Array>(array)?.value(row), context),
        DataType::UInt64 => arrow_number(arrow_array::<UInt64Array>(array)?.value(row), context),
        DataType::Float32 => arrow_number(arrow_array::<Float32Array>(array)?.value(row), context),
        DataType::Float64 => arrow_number(arrow_array::<Float64Array>(array)?.value(row), context),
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
        DataType::Timestamp(unit, source) => {
            // Arrow infers a single zone from mixed pandas objects. Only the original
            // objects tell us which local year each instant came from.
            let source = source.as_deref().filter(|_| !source_year_checked);
            datetime_from_arrow_timestamp(array, *unit, row, source, zone, context)
        }
        DataType::Decimal128(_, scale) => arrow_decimal(
            &arrow_array::<Decimal128Array>(array)?
                .value(row)
                .to_string(),
            *scale,
            context,
        ),
        DataType::Decimal256(_, scale) => arrow_decimal(
            &arrow_array::<Decimal256Array>(array)?
                .value(row)
                .to_string(),
            *scale,
            context,
        ),
        DataType::Dictionary(_, value_type) => {
            let flattened = cast(array, value_type.as_ref())
                .map_err(|error| PyValueError::new_err(error.to_string()))?;
            arrow_cell_value(
                &flattened,
                value_type,
                row,
                source_year_checked,
                zone,
                context,
            )
        }
        _ => Err(PyValueError::new_err(format!(
            "{context}: unsupported Arrow type: {data_type}"
        ))),
    }
}

fn arrow_number(value: impl ToString, context: &str) -> PyResult<CellValue> {
    number_from_text(&value.to_string(), context).map(CellValue::Number)
}

fn arrow_decimal(unscaled: &str, scale: i8, context: &str) -> PyResult<CellValue> {
    let negative = unscaled.starts_with('-');
    let digits = unscaled.trim_start_matches('-');
    let places = usize::from(scale.unsigned_abs());
    let value = if scale <= 0 {
        format!("{unscaled}{}", "0".repeat(places))
    } else if digits.len() > places {
        let split = digits.len() - places;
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
            "0".repeat(places - digits.len()),
            digits
        )
    };
    number_from_text(&value, context).map(CellValue::Number)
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
    source: Option<&str>,
    zone: Option<&Bound<'_, PyTzInfo>>,
    context: &str,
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
    .ok_or_else(|| datetime_out_of_range(context))?;
    let days = micros.div_euclid(86_400_000_000);
    let time = micros.rem_euclid(86_400_000_000);
    let (year, month, day) = civil_from_days(days_from_civil(1970, 1, 1) + days);
    checked_datetime_year(year, context)?;
    #[expect(
        clippy::cast_possible_truncation,
        clippy::cast_sign_loss,
        reason = "rem_euclid confines time to a single nonnegative day"
    )]
    let utc = DateTimeValue {
        date: DateValue { year, month, day },
        hour: (time / 3_600_000_000) as u8,
        minute: ((time / 60_000_000) % 60) as u8,
        second: ((time / 1_000_000) % 60) as u8,
        microsecond: (time % 1_000_000) as u32,
    };
    // A UTC offset is less than one day. Only these UTC dates can fall
    // outside Python's year range in the source column's timezone.
    if matches!((year, month, day), (1, 1, 1) | (9999, 12, 31)) {
        if let Some(name) = source.filter(|&name| name != "UTC") {
            Python::attach(|py| {
                let source_zone = arrow_source_timezone(py, name).map_err(|error| {
                    PyValueError::new_err(format!(
                        "{context}: invalid timestamp timezone {name}: {error}"
                    ))
                })?;
                datetime_from_utc(&utc, &source_zone, context)
            })?;
        }
    }
    let Some(zone) = zone else {
        return Ok(CellValue::DateTime(utc));
    };
    datetime_from_utc(&utc, zone, context).map(CellValue::DateTime)
}

fn arrow_source_timezone<'py>(py: Python<'py>, name: &str) -> PyResult<Bound<'py, PyTzInfo>> {
    if name.starts_with(['+', '-']) {
        // Unlike time.fromisoformat, %z rejects invalid minutes instead of carrying
        // them into the next hour. Keep accepting whole-hour ISO offsets.
        let offset = if name.len() == 3 {
            format!("{name}:00")
        } else {
            name.to_owned()
        };
        return Ok(PyModule::import(py, "datetime")?
            .getattr("datetime")?
            .call_method1("strptime", (offset, "%z"))?
            .getattr("tzinfo")?
            .cast_into::<PyTzInfo>()?);
    }
    zone_info(py, name)
}

fn datetime_from_utc(
    utc: &DateTimeValue,
    zone: &Bound<'_, PyTzInfo>,
    context: &str,
) -> PyResult<DateTimeValue> {
    // ZoneInfo.fromutc expects UTC fields tagged with the destination zone.
    let tagged = datetime_with_zone(utc, zone, false)?;
    let local = zone
        .call_method1("fromutc", (tagged,))
        .map_err(|error| datetime_error(zone.py(), error, context))?;
    datetime_parts(&local, context)
}

fn buffer_matrix<'py>(
    values: &Bound<'py, PyAny>,
    (first_row, first_column): (usize, usize),
    context: &str,
) -> PyResult<Option<Bound<'py, PyAny>>> {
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
    let invalid_buffer = || {
        PyValueError::new_err(format!(
            "{context}: buffer must be two-dimensional C-contiguous native-endian bool, integer, float32, or float64"
        ))
    };
    if view.getattr("ndim")?.extract::<usize>()? != 2
        || !view.getattr("c_contiguous")?.extract::<bool>()?
    {
        return Err(invalid_buffer());
    }
    let format = view.getattr("format")?.extract::<String>()?;
    let (order, code) = native_buffer_format(&format).ok_or_else(invalid_buffer)?;
    let (height, width) = view.getattr("shape")?.extract::<(usize, usize)>()?;
    if height == 0 {
        return Ok(Some(pyo3::types::PyList::empty(values.py()).into_any()));
    }
    domain::limits::validate_range(
        context,
        first_row,
        first_column,
        first_row + height - 1,
        first_column + width.saturating_sub(1),
    )
    .map_err(|error| PyValueError::new_err(error.to_string()))?;
    if width == 0 {
        // Empty rows still count towards worksheet bounds, even though there are no bytes.
        return Ok(Some(
            PyModule::import(values.py(), "itertools")?
                .getattr("repeat")?
                .call1((pyo3::types::PyTuple::empty(values.py()), height))?,
        ));
    }
    // iter_unpack owns the view and decodes one row at a time, including
    // formats with explicit native byte order that memoryview.tolist rejects.
    let row = PyModule::import(values.py(), "struct")?
        .getattr("Struct")?
        .call1((format!("{order}{width}{code}"),))?;
    if row.getattr("size")?.extract::<usize>()?
        != width * view.getattr("itemsize")?.extract::<usize>()?
    {
        return Err(invalid_buffer());
    }
    row.call_method1("iter_unpack", (view,)).map(Some)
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

fn native_buffer_format(format: &str) -> Option<(&str, &str)> {
    let (byte_order, code) = match format.as_bytes().first() {
        Some(b'@' | b'=' | b'<' | b'>' | b'!') => (&format[..1], &format[1..]),
        _ => ("", format),
    };
    if (byte_order == "<" && cfg!(target_endian = "big"))
        || ((byte_order == ">" || byte_order == "!") && cfg!(target_endian = "little"))
    {
        return None;
    }
    match code {
        "n" | "N" if matches!(byte_order, "" | "@") => Some((byte_order, code)),
        "?" | "b" | "B" | "h" | "H" | "i" | "I" | "l" | "L" | "q" | "Q" | "f" | "d" => {
            Some((byte_order, code))
        }
        _ => None,
    }
}

fn checked_formula(
    expression: String,
    context: &str,
    stored_length: Option<StoredFormulaLength>,
) -> PyResult<CellValue> {
    domain::formulas::validate_length(&expression, stored_length)
        .map_err(|error| PyValueError::new_err(format!("{context}: {error}")))?;
    Ok(CellValue::Formula(expression))
}

fn checked_link(link: LinkData, context: &str) -> PyResult<CellValue> {
    ooxml::validate_external_link(&link)
        .map_err(|error| PyValueError::new_err(format!("{context}: {error}")))?;
    Ok(CellValue::Link(link))
}

fn batch_cell_values(
    values: &Bound<'_, PyAny>,
    timezone: &str,
    context: &str,
    stored_length: Option<StoredFormulaLength>,
) -> PyResult<(Vec<CellValue>, Vec<FormulaCache>)> {
    Ok(values
        .try_iter()?
        .map(|value| batch_cell_value_from_python(&value?, timezone, context, stored_length))
        .collect::<PyResult<Vec<_>>>()?
        .into_iter()
        .unzip())
}

fn batch_cell_value_from_python(
    value: &Bound<'_, PyAny>,
    timezone: &str,
    context: &str,
    stored_length: Option<StoredFormulaLength>,
) -> PyResult<(CellValue, FormulaCache)> {
    // Builtin scalars cannot be formula, link, ExcelError or pandas sentinels.
    // Subclasses still go through the full conversion and validation below.
    if value.is_exact_instance_of::<PyString>() {
        if let Ok(text) = value.extract::<String>() {
            return Ok((CellValue::Text(text), None));
        }
    } else if value.is_exact_instance_of::<PyInt>() {
        if let Ok(number) = value.extract::<i64>() {
            // Every integer up to 15 digits can be represented exactly as f64.
            if number.unsigned_abs() < 1_000_000_000_000_000 {
                #[expect(
                    clippy::cast_precision_loss,
                    reason = "the magnitude is below 10^15 and therefore below 2^53"
                )]
                let exact = number as f64;
                return Ok((CellValue::Number(exact), None));
            }
        }
        return Ok((CellValue::Number(number_from_python(value, context)?), None));
    } else if value.is_exact_instance_of::<PyFloat>() {
        return Ok((CellValue::Number(number_from_python(value, context)?), None));
    } else if value.is_instance_of::<PyBool>() {
        return Ok((CellValue::Boolean(value.extract()?), None));
    } else if value.is_none() {
        return Ok((CellValue::Blank, None));
    }
    // Exact builtins have no overridden fields or pandas missing sentinels.
    // Naive inputs are UTC instants. Only the exact UTC singleton is
    // equivalent here. Other zones still need both conversions for DST.
    if let Ok(day) = value.cast_exact::<PyDate>() {
        return Ok((CellValue::Date(calendar_day(day)), None));
    }
    if let Ok(stamp) = value.cast_exact::<PyDateTime>() {
        let utc = timezone == "UTC"
            && match stamp.get_tzinfo() {
                None => true,
                Some(tz) => tz.is(&PyModule::import(value.py(), "datetime")?.getattr("UTC")?),
            };
        let local = if utc {
            DateTimeValue {
                date: calendar_day(stamp),
                hour: stamp.get_hour(),
                minute: stamp.get_minute(),
                second: stamp.get_second(),
                microsecond: stamp.get_microsecond(),
            }
        } else {
            datetime_from_python_in_timezone(value, timezone, context)?
        };
        return Ok((CellValue::DateTime(local), None));
    }
    if let Ok(value) = value.extract::<PyRef<'_, FormulaValue>>() {
        return Ok((
            checked_formula(value.expression.clone(), context, stored_length)?,
            value.cached_value.clone(),
        ));
    }
    Ok((cell_value_from_python(value, timezone, context)?, None))
}

fn is_missing_scalar(value: &Bound<'_, PyAny>) -> PyResult<bool> {
    if value.is_none() {
        return Ok(true);
    }
    // Both sentinels are singletons. Do not import an optional dependency to test identity.
    let modules = PyModule::import(value.py(), "sys")?.getattr("modules")?;
    let Some(pandas) = modules.cast::<PyDict>()?.get_item("pandas")? else {
        return Ok(false);
    };
    let Ok(pandas) = pandas.cast::<PyModule>() else {
        return Ok(false);
    };
    let exports = pandas.dict();
    Ok(exports.get_item("NA")?.is_some_and(|na| value.is(&na))
        || exports.get_item("NaT")?.is_some_and(|nat| value.is(&nat)))
}

fn cell_value_from_python(
    value: &Bound<'_, PyAny>,
    timezone: &str,
    context: &str,
) -> PyResult<CellValue> {
    if is_missing_scalar(value)? {
        return Ok(CellValue::Blank);
    }
    if value.is_instance_of::<PyBool>() {
        return Ok(CellValue::Boolean(value.extract()?));
    }
    if let Ok(value) = value.extract::<PyRef<'_, LinkValue>>() {
        return checked_link(value.data.clone(), context);
    }
    if let Ok(value) = error_from_python(value) {
        return Ok(CellValue::Error(value));
    }
    if value.is_instance_of::<PyDateTime>() {
        return datetime_from_python_in_timezone(value, timezone, context).map(CellValue::DateTime);
    }
    if let Ok(value) = date_from_python(value) {
        return Ok(CellValue::Date(value));
    }
    if let Ok(value) = value.extract::<String>() {
        return Ok(CellValue::Text(value));
    }
    number_from_python(value, context).map(CellValue::Number)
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
) -> Result<(), String> {
    state
        .hydrate_formula_groups()
        .map_err(|error| format!("insert_rows: {error}"))?;
    let exceeds_bounds = |value_row: usize| value_row >= 1_048_576 - count;
    if state
        .ooxml
        .patches
        .keys()
        .chain(state.ooxml.unmapped_cells.keys())
        .any(|(patch_sheet, patch_row, _)| {
            *patch_sheet == sheet && *patch_row >= row && exceeds_bounds(*patch_row)
        })
        || state
            .ooxml
            .row_attribute_sources
            .keys()
            .any(|&(index, source_row)| {
                index == sheet && source_row >= row && exceeds_bounds(source_row)
            })
        || state
            .operation_log
            .style_blocks
            .iter()
            .map(|style| &style.bounds)
            .chain(
                state
                    .ooxml
                    .grouped_links
                    .values()
                    .flat_map(|group| &group.areas),
            )
            .any(|bounds| {
                bounds.sheet == sheet && bounds.last_row >= row && exceeds_bounds(bounds.last_row)
            })
    {
        return Err("insert_rows: insertion exceeds worksheet bounds".to_owned());
    }
    let pivot_outputs = state
        .ooxml
        .pivots
        .iter()
        .map(|pivot| {
            domain::operations::pivot_output_after_insert(
                pivot.source_range,
                pivot.output_range,
                sheet,
                row,
                count,
            )
        })
        .collect::<Result<Vec<_>, _>>()
        .map_err(|error| error.to_string())?;
    let shift_row = |index, source_row| {
        if index == sheet && source_row >= row {
            source_row + count
        } else {
            source_row
        }
    };
    let shift = |(index, source_row, column): domain::operations::Position| {
        (index, shift_row(index, source_row), column)
    };
    state.prepare_dense_insert(sheet, row, count, default_style);
    let insertion = domain::operations::insert_rows(
        &mut state.state,
        sheet,
        row,
        count,
        format_from,
        state.ooxml.stored_formula_length(),
    )
    .map_err(|error| error.to_string())?;
    domain::operations::shift_cell_rows(&mut state.ooxml.patches, sheet, row, count);
    domain::operations::shift_cell_rows(&mut state.ooxml.unmapped_cells, sheet, row, count);
    let mut inherited_ids = domain::operations::insert_style_rows(
        &mut state.ooxml.source_style_ids,
        sheet,
        row,
        count,
        format_from,
    );
    if state.ooxml.origin.is_some() {
        for position in insertion.changed_formulas {
            let Some(value) = state.values.get(&position).cloned() else {
                continue;
            };
            state.ooxml.patches.insert(position, value);
        }
    }
    for style in &mut state.operation_log.style_blocks {
        style.bounds.insert_rows(sheet, row, count, format_from);
    }
    for (pivot, output) in state.ooxml.pivots.iter_mut().zip(pivot_outputs) {
        pivot.output_range = output;
    }
    for area in state
        .ooxml
        .grouped_links
        .values_mut()
        .flat_map(|group| &mut group.areas)
    {
        area.first_row = shift_row(area.sheet, area.first_row);
        area.last_row = shift_row(area.sheet, area.last_row);
    }
    // Inherit the effective base style before applying any pending patches.
    let mut inherited = insertion.inherited_source_styles;
    for (column, style) in insertion.inherited_styles {
        inherited_ids.remove(&column);
        inherited.insert(column, style);
    }
    let blocks = inherited.into_iter().map(|(column, style)| StyleBlock {
        bounds: BlockBounds {
            sheet,
            first_row: row,
            last_row: row + count - 1,
            first_column: column,
            last_column: column,
        },
        operation: match inherited_ids.get(&column) {
            Some(&id) => StyleBlockOperation::Source(Rc::new(style), id),
            None => StyleBlockOperation::Set(Rc::new(style)),
        },
    });
    state.operation_log.style_blocks.splice(0..0, blocks);
    for key in insertion.moved_tables {
        state.ooxml.tables.entry(key).or_default().dirty = true;
    }
    state.ooxml.row_attribute_sources = state
        .ooxml
        .row_attribute_sources
        .iter()
        .map(|(&(index, row), &source)| ((index, shift_row(index, row)), source))
        .collect();
    state.ooxml.clears = state.ooxml.clears.iter().copied().map(shift).collect();
    state.ooxml.template_clears = state
        .ooxml
        .template_clears
        .iter()
        .copied()
        .map(shift)
        .collect();
    state.ooxml.row_insertions.push((sheet, row, count));
    state.requires_commit = true;
    Ok(())
}

fn table_header(value: Option<&CellValue>, context: &str) -> PyResult<String> {
    match value {
        Some(CellValue::Text(text)) => Ok(text.clone()),
        _ => Err(PyValueError::new_err(format!(
            "{context}: header row must contain non-empty text"
        ))),
    }
}

fn prepare_table(
    state: &mut WorkbookSession,
    mut table: TableData,
    header_shift: usize,
    context: &str,
) -> PyResult<(TableData, TableTotals)> {
    domain::limits::validate_range(
        context,
        table.first_row,
        table.first_column,
        table.last_row,
        table.last_column,
    )
    .map_err(|error| PyValueError::new_err(error.to_string()))?;
    table
        .validate_headers()
        .map_err(|error| PyValueError::new_err(format!("{context}: {error}")))?;
    if table.totals.as_ref().is_some_and(|totals| {
        totals.keys().any(|header| !table.headers.contains(header))
            || totals
                .values()
                .any(|total| !matches!(total.as_str(), "sum" | "average" | "count" | "min" | "max"))
    }) {
        return Err(PyValueError::new_err(format!(
            "{context}: totals must name columns and use a supported function"
        )));
    }
    if table
        .column_formats
        .iter()
        .any(|(header, format)| !table.headers.contains(header) || format.is_empty())
    {
        return Err(PyValueError::new_err(format!(
            "{context}: column_formats must name columns with non-empty formats"
        )));
    }
    if table
        .style
        .as_deref()
        .is_some_and(|style| !is_builtin_table_style(style))
    {
        return Err(PyValueError::new_err(format!(
            "{context}: style must be a built-in Excel Table style"
        )));
    }
    table
        .prepare_name(&state.tables)
        .map_err(|error| PyValueError::new_err(format!("{context}: {error}")))?;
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
        return Err(PyValueError::new_err(format!(
            "{context}: range intersects a merge or table"
        )));
    }
    let totals =
        if let Some(row) = domain::operations::table_totals_source_row(&table, header_shift) {
            materialize_intersecting_values(
                state,
                table.sheet,
                row,
                table.first_column,
                row,
                table.last_column,
            );
            state.prepare_table_totals(&table, row, None, context)?
        } else {
            Vec::new()
        };
    Ok((table, totals))
}

fn is_builtin_table_style(style: &str) -> bool {
    let suffix = style
        .bytes()
        .position(|byte| byte.is_ascii_digit())
        .unwrap_or(style.len());
    let (family, number) = style.split_at(suffix);
    if family.is_empty() || number.is_empty() || number.starts_with('0') {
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

fn obsolete_totals(
    state: &WorkbookState,
    current: &TableData,
    updated: &TableData,
) -> Vec<domain::operations::Position> {
    let mut obsolete = Vec::new();
    let row = current.last_row;
    for column in current.first_column..=current.last_column {
        let position = (current.sheet, row, column);
        if current.total_at(row, column).is_some()
            && updated.total_at(row, column).is_none()
            && matches!(state.values.get(&position), Some(CellValue::Formula(_)))
        {
            obsolete.push(position);
        }
    }
    obsolete
}

fn sort_table_rows(state: &mut WorkbookSession, sort: &TableSort<'_>) {
    TableSortService::sort(&mut state.state, &mut state.ooxml, sort);
}

fn write_batch(
    sheet: usize,
    state: &Rc<RefCell<WorkbookSession>>,
    first_row: usize,
    first_column: usize,
    rows: Vec<Vec<CellValue>>,
    formula_caches: FormulaCacheRows,
    context: &str,
) -> PyResult<()> {
    enqueue_write(
        state,
        WriteBlock::Cells {
            sheet,
            first_row,
            first_column,
            rows,
            formula_caches,
        },
        context,
    )
}

fn enqueue_write(
    state: &Rc<RefCell<WorkbookSession>>,
    block: WriteBlock,
    context: &str,
) -> PyResult<()> {
    let (sheet, first_row, first_column, last_row, last_column) = write_block_bounds(&block);
    let mut state = state.borrow_mut();
    state.ensure_writable()?;
    if matches!(&block, WriteBlock::Cells {rows, ..} if rows.first().is_none_or(Vec::is_empty)) {
        return domain::limits::validate_range(
            context,
            first_row,
            first_column,
            last_row,
            last_column,
        )
        .map_err(|error| PyValueError::new_err(error.to_string()));
    }
    materialize_intersecting_values(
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
        context,
    )?;
    state.operation_log.write_blocks.push(block);
    state.requires_commit = true;
    Ok(())
}

fn materialize_write_blocks(state: &mut WorkbookSession) {
    materialize_values(state);
    materialize_style_blocks(state);
}

fn materialize_values(state: &mut WorkbookSession) {
    for block in std::mem::take(&mut state.operation_log.write_blocks) {
        materialize_write_block(state, block);
    }
}

fn materialize_intersecting_write_blocks(
    state: &mut WorkbookSession,
    sheet: usize,
    first_row: usize,
    first_column: usize,
    last_row: usize,
    last_column: usize,
) {
    materialize_intersecting_values(state, sheet, first_row, first_column, last_row, last_column);
    materialize_intersecting_style_blocks(
        state,
        sheet,
        first_row,
        first_column,
        last_row,
        last_column,
    );
}

fn materialize_intersecting_values(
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
}

fn write_block_bounds(block: &WriteBlock) -> (usize, usize, usize, usize, usize) {
    domain::operations::write_block_bounds(block)
}

fn materialize_write_block(state: &mut WorkbookSession, block: WriteBlock) {
    let (sheet, first_row, first_column, last_row, last_column) = write_block_bounds(&block);
    // A later style mutation would have materialized the write already. Resolve
    // earlier styles across the whole block, even when reading just one cell.
    let infers_format = |value: &CellValue| state.defaults.inferred_number_format(value).is_some();
    if !state.operation_log.style_blocks.is_empty()
        && match &block {
            WriteBlock::Dense { .. } => true,
            WriteBlock::Cells { rows, .. } => rows.iter().flatten().any(infers_format),
            WriteBlock::Fill { value, .. } => infers_format(value),
        }
    {
        materialize_intersecting_style_blocks(
            state,
            sheet,
            first_row,
            first_column,
            last_row,
            last_column,
        );
    }
    let block = match block {
        WriteBlock::Dense { bounds, snapshot } => match state.commit_dense(bounds, snapshot) {
            Ok(()) => return,
            Err(snapshot) => WriteBlock::Dense { bounds, snapshot },
        },
        other => other,
    };
    domain::operations::materialize_write_block(block, |position, value, cache| {
        apply_inferred_format(
            &mut state.state,
            position,
            &value,
            FormatOrigin::Batch,
            default_style,
        );
        write_cell_value(state, position, value);
        if let Some(cache) = cache {
            state.formula_caches.insert(position, cache);
        }
    });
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
    let range = BlockBounds {
        sheet,
        first_row,
        first_column,
        last_row,
        last_column,
    };
    take_intersecting_styles(state, range, materialize_style_block);
}

fn take_intersecting_styles(
    state: &mut WorkbookSession,
    range: BlockBounds,
    mut consume: impl FnMut(&mut WorkbookSession, StyleBlock),
) {
    let blocks = std::mem::take(&mut state.operation_log.style_blocks);
    for block in blocks {
        let pending = &mut state.operation_log.style_blocks;
        let Some((intersection, outside)) = block.bounds.split_intersection(range) else {
            pending.push(block);
            continue;
        };

        pending.extend(outside.into_iter().map(|bounds| StyleBlock {
            bounds,
            operation: block.operation.clone(),
        }));
        consume(
            state,
            StyleBlock {
                bounds: intersection,
                ..block
            },
        );
    }
}

fn materialize_style_block(state: &mut WorkbookSession, block: StyleBlock) {
    let bounds = block.bounds;
    for row in bounds.first_row..=bounds.last_row {
        for column in bounds.first_column..=bounds.last_column {
            let position = (bounds.sheet, row, column);
            let style = match &block.operation {
                StyleBlockOperation::Source(style, id) => {
                    state.source_styles.insert(position, (**style).clone());
                    state.ooxml.source_style_ids.insert(position, *id);
                    state
                        .ooxml
                        .patches
                        .entry(position)
                        .or_insert(CellValue::Blank);
                    continue;
                }
                StyleBlockOperation::Set(style) => (**style).clone(),
                StyleBlockOperation::Patch(patch) => patch.apply_to(
                    state
                        .direct_style(position, default_style)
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
    context: &str,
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
    .map_err(|error| PyValueError::new_err(format!("{context}: {error}")))?;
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
    let mut cleared_spills = change.cleared_spills;
    // Some source results (e.g. ISO dates) have no value in the Workbook IR.
    if !change.spill_ranges.is_empty() {
        for &area in &change.spill_ranges {
            state.ooxml.clear_grouped_links(area);
        }
        state.ooxml.unmapped_cells.retain(|&position, _| {
            if change
                .spill_ranges
                .iter()
                .any(|area| area.contains(position))
            {
                cleared_spills.push(position);
                return false;
            }
            true
        });
    }
    for position in cleared_spills {
        // Only the anchor is cleared. Its results lose their values, not their styles.
        if state.ooxml.source_style_ids.contains_key(&position) {
            state.ooxml.patches.insert(position, CellValue::Blank);
        } else {
            state.ooxml.patches.remove(&position);
            state.ooxml.clears.insert(position);
        }
    }
}

fn write_cell_value(
    state: &mut WorkbookSession,
    position: (usize, usize, usize),
    value: CellValue,
) {
    state.formula_caches.remove(&position);
    // Only opened workbooks patch source XML. Fresh books serialize values
    // directly and sorting can move them away from the original coordinates.
    if state.ooxml.origin.is_some() {
        state.ooxml.patches.insert(position, value.clone());
    }
    state.values.insert(position, value);
    state.ooxml.clear_grouped_links(BlockBounds {
        sheet: position.0,
        first_row: position.1,
        first_column: position.2,
        last_row: position.1,
        last_column: position.2,
    });
    state.ooxml.clears.remove(&position);
}

fn clear_cells(state: &mut WorkbookSession, range: BlockBounds, operation: &str) -> PyResult<()> {
    state.ensure_formula_groups()?;
    materialize_intersecting_values(
        state,
        range.sheet,
        range.first_row,
        range.first_column,
        range.last_row,
        range.last_column,
    );
    let metadata = &mut state.ooxml;
    let change = domain::operations::clear_range(&mut state.state, range, |position| {
        if metadata.origin.is_some() {
            metadata.clears.insert(position);
        }
    })
    .map_err(|error| {
        let sheet = &state.state.worksheets[range.sheet];
        let first = cell_reference(range.first_row, range.first_column);
        let address = if operation == "Range.clear" {
            format!(
                "{first}:{}",
                cell_reference(range.last_row, range.last_column)
            )
        } else {
            first
        };
        PyValueError::new_err(format!("{operation}: {error} ({sheet}!{address})"))
    })?;
    clear_cell_metadata(metadata, range);
    record_formula_group_change(state, change);
    take_intersecting_styles(state, range, |_, _| {});
    Ok(())
}

fn clear_cell_metadata(metadata: &mut OoxmlMetadata, range: BlockBounds) {
    metadata.clear_grouped_links(range);
    let mut keep = |&position: &domain::operations::Position| {
        if range.contains(position) {
            metadata.clears.insert(position);
            return false;
        }
        true
    };
    metadata.unmapped_cells.retain(|position, _| keep(position));
    metadata
        .source_style_ids
        .retain(|position, _| keep(position));
    metadata
        .patches
        .retain(|&position, _| !range.contains(position));
}

impl Range {
    fn fill_with_context(
        &self,
        value: &Bound<'_, PyAny>,
        worksheet_context: Option<String>,
    ) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        let height = self.last_row - self.first_row + 1;
        let width = self.last_column - self.first_column + 1;
        if height
            .checked_mul(width)
            .is_none_or(|cells| cells > 1_000_000)
        {
            let context = worksheet_context.as_deref().unwrap_or("Range.fill");
            return Err(PyValueError::new_err(format!(
                "{context}: range exceeds 1000000-cell limit"
            )));
        }
        let context = worksheet_context.unwrap_or_else(|| {
            format!(
                "Range.fill: {}!{}:{}",
                self.state.borrow().worksheets[self.sheet],
                cell_reference(self.first_row, self.first_column),
                cell_reference(self.last_row, self.last_column)
            )
        });
        let (timezone, stored_length) = self.state.borrow().batch_settings();
        let (value, formula_cache) =
            batch_cell_value_from_python(value, &timezone, &context, stored_length)?;
        let mut state = self.state.borrow_mut();
        materialize_intersecting_values(
            &mut state,
            self.sheet,
            self.first_row,
            self.first_column,
            self.last_row,
            self.last_column,
        );
        prepare_write_range(
            &mut state,
            self.sheet,
            self.first_row,
            self.first_column,
            self.last_row,
            self.last_column,
            &context,
        )?;
        state.operation_log.write_blocks.push(WriteBlock::Fill {
            sheet: self.sheet,
            first_row: self.first_row,
            first_column: self.first_column,
            last_row: self.last_row,
            last_column: self.last_column,
            value,
            formula_cache,
        });
        state.requires_commit = true;
        Ok(())
    }
}

#[pymethods]
impl Range {
    fn merge(&self) -> PyResult<()> {
        Worksheet {
            index: self.sheet,
            state: Rc::clone(&self.state),
        }
        .merge(AddressArgument::Text(format!(
            "{}:{}",
            cell_reference(self.first_row, self.first_column),
            cell_reference(self.last_row, self.last_column)
        )))
    }

    fn unmerge(&self) -> PyResult<()> {
        Worksheet {
            index: self.sheet,
            state: Rc::clone(&self.state),
        }
        .unmerge(AddressArgument::Text(format!(
            "{}:{}",
            cell_reference(self.first_row, self.first_column),
            cell_reference(self.last_row, self.last_column)
        )))
    }

    fn fill(&self, value: &Bound<'_, PyAny>) -> PyResult<()> {
        self.fill_with_context(value, None)
    }

    fn clear(&self) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        let mut state = self.state.borrow_mut();
        clear_cells(
            &mut state,
            BlockBounds {
                sheet: self.sheet,
                first_row: self.first_row,
                first_column: self.first_column,
                last_row: self.last_row,
                last_column: self.last_column,
            },
            "Range.clear",
        )
    }

    fn set_style(&self, style: &Style) -> PyResult<()> {
        self.state.borrow().ensure_writable()?;
        let style = style.resolve_full();
        let mut state = self.state.borrow_mut();
        enqueue_style_block(self, &mut state, StyleBlockOperation::Set(Rc::new(style)))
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
        enqueue_style_block(self, &mut state, StyleBlockOperation::Set(Rc::new(style)))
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
            StyleBlockOperation::Patch(Rc::new(style.clone())),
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
    materialize_intersecting_values(
        state,
        range.sheet,
        range.first_row,
        range.first_column,
        range.last_row,
        range.last_column,
    );
    state.operation_log.style_blocks.push(StyleBlock {
        bounds: BlockBounds {
            sheet: range.sheet,
            first_row: range.first_row,
            first_column: range.first_column,
            last_row: range.last_row,
            last_column: range.last_column,
        },
        operation,
    });
    state.requires_commit = true;
    Ok(())
}

fn number_from_python(value: &Bound<'_, PyAny>, context: &str) -> PyResult<f64> {
    let py = value.py();
    if value.is_instance_of::<PyBool>() {
        return Err(PyTypeError::new_err(format!(
            "{context}: number must not be bool"
        )));
    }

    // Use the numeric type's own representation before rounding to f64.
    // A subclass can override both __str__ and __repr__ for display.
    let text = if value.is_instance_of::<PyInt>() {
        match PyInt::type_object(py).call_method1("__repr__", (value,)) {
            Err(error) if error.is_instance_of::<PyValueError>(py) => {
                return Err(invalid_number(context));
            }
            result => result?,
        }
    } else if value.is_instance_of::<PyFloat>() {
        PyFloat::type_object(py).call_method1("__repr__", (value,))?
    } else {
        let decimal = PyModule::import(py, "decimal")?.getattr("Decimal")?;
        let value_type = value.get_type();
        if value_type.is_subclass(&decimal)? {
            return number_from_decimal(value, &decimal, context);
        } else if let Some(number) = numpy_number_type(&value_type)? {
            number.call_method1("__str__", (value,))?
        } else {
            return Err(PyTypeError::new_err(format!(
                "{context}: expected a numeric value"
            )));
        }
    };
    number_from_text(text.cast::<PyString>()?.to_str()?, context)
}

fn number_from_decimal(
    value: &Bound<'_, PyAny>,
    decimal: &Bound<'_, PyAny>,
    context: &str,
) -> PyResult<f64> {
    if !decimal.call_method1("is_finite", (value,))?.is_truthy()? {
        return Err(invalid_number(context));
    }
    let text = decimal.call_method1("__str__", (value,))?;
    let number = number_from_text(text.cast::<PyString>()?.to_str()?, context)?;
    // Only normal f64 values guarantee 15 decimal digits on a round trip.
    if number == 0.0 || number.is_subnormal() {
        let restored = decimal.call1((format!("{number:e}"),))?;
        if !decimal
            .call_method1("__eq__", (value, restored))?
            .is_truthy()?
        {
            return Err(PyValueError::new_err(format!(
                "{context}: Decimal loses significant digits at finite precision"
            )));
        }
    }
    Ok(number)
}

fn numpy_number_type<'py>(value_type: &Bound<'py, PyType>) -> PyResult<Option<Bound<'py, PyAny>>> {
    let modules = PyModule::import(value_type.py(), "sys")?.getattr("modules")?;
    let Some(numpy) = modules.cast::<PyDict>()?.get_item("numpy")? else {
        return Ok(None);
    };
    let Ok(number) = numpy.getattr("number") else {
        return Ok(None);
    };
    if !value_type.is_subclass(&number)? {
        return Ok(None);
    }
    let dtype = numpy.call_method1("dtype", (value_type,))?;
    match dtype.getattr("kind")?.extract::<char>()? {
        'i' | 'u' | 'f' => Ok(Some(dtype.getattr("type")?)),
        _ => Ok(None),
    }
}

fn invalid_number(context: &str) -> PyErr {
    PyValueError::new_err(format!(
        "{context}: number must be finite with at most 15 significant digits"
    ))
}

fn number_from_text(value: &str, operation: &str) -> PyResult<f64> {
    let number = value
        .parse::<f64>()
        .map_err(|_| PyTypeError::new_err(format!("{operation}: number is invalid")))?;
    let digits = value
        .split_once(['e', 'E'])
        .map_or(value, |(mantissa, _)| mantissa)
        .chars()
        .filter(char::is_ascii_digit)
        .collect::<String>();
    let significant_digits = digits.trim_start_matches('0').trim_end_matches('0').len();

    if !number.is_finite() || significant_digits > 15 {
        return Err(invalid_number(operation));
    }
    Ok(number)
}

fn error_from_python(value: &Bound<'_, PyAny>) -> PyResult<&'static str> {
    let errors = PyModule::import(value.py(), "ruxcel")?.getattr("ExcelError")?;
    if !value.is_instance(&errors)? {
        return Err(PyTypeError::new_err("write: error must be ExcelError"));
    }
    excel_error_code(value, "write")
}

fn excel_error_code(value: &Bound<'_, PyAny>, operation: &str) -> PyResult<&'static str> {
    excel_error_from_code(&value.getattr("value")?.extract::<String>()?)
        .ok_or_else(|| PyValueError::new_err(format!("{operation}: unsupported ExcelError")))
}

fn cached_value_from_python(value: &Bound<'_, PyAny>) -> PyResult<CachedValue> {
    if value.is_instance_of::<PyBool>() {
        return Ok(CachedValue::Boolean(value.extract()?));
    }
    if let Ok(value) = value.extract::<String>() {
        return Ok(CachedValue::Text(value));
    }
    if value.is_instance_of::<PyInt>() || value.is_instance_of::<PyFloat>() {
        return number_from_python(value, "Formula").map(CachedValue::Number);
    }
    let errors = PyModule::import(value.py(), "ruxcel")?.getattr("ExcelError")?;
    if value.get_type().is(&errors) {
        return excel_error_code(value, "Formula").map(CachedValue::Error);
    }
    Err(PyTypeError::new_err(
        "Formula: cached_value must be str, int, float, bool, ExcelError or None",
    ))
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

fn calendar_day(value: &impl PyDateAccess) -> DateValue {
    DateValue {
        year: value.get_year(),
        month: value.get_month(),
        day: value.get_day(),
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
    Ok(LinkData::from_url(value.extract()?, None))
}

fn zone_info<'py>(py: Python<'py>, timezone: &str) -> PyResult<Bound<'py, PyTzInfo>> {
    Ok(PyModule::import(py, "zoneinfo")?
        .getattr("ZoneInfo")?
        .call1((timezone,))?
        .cast_into::<PyTzInfo>()?)
}

fn datetime_out_of_range(context: &str) -> PyErr {
    PyValueError::new_err(format!("{context}: datetime is out of range"))
}

fn checked_datetime_year(year: i32, context: &str) -> PyResult<i32> {
    if !(1..=9999).contains(&year) {
        return Err(datetime_out_of_range(context));
    }
    Ok(year)
}

fn datetime_year_from_python(value: &Bound<'_, PyAny>, context: &str) -> PyResult<i32> {
    let year = value
        .getattr("year")?
        .extract()
        .map_err(|error| datetime_error(value.py(), error, context))?;
    checked_datetime_year(year, context)
}

fn datetime_error(py: Python<'_>, error: PyErr, context: &str) -> PyErr {
    if error.is_instance_of::<PyOverflowError>(py) {
        datetime_out_of_range(context)
    } else {
        error
    }
}

fn datetime_from_python_in_timezone(
    value: &Bound<'_, PyAny>,
    timezone: &str,
    context: &str,
) -> PyResult<DateTimeValue> {
    if !value.is_instance_of::<PyDateTime>() {
        return Err(PyTypeError::new_err(format!(
            "{context}: datetime must be datetime.datetime"
        )));
    }
    // Work at Python datetime precision, without pandas.Timestamp's nanosecond bounds.
    let fields = datetime_parts(value, context)?;
    let py = value.py();
    let utc = PyModule::import(py, "datetime")?
        .getattr("UTC")?
        .cast_into::<PyTzInfo>()?;
    let tzinfo = value.getattr("tzinfo")?;
    let source = if tzinfo.is_none() {
        &utc
    } else {
        tzinfo.cast::<PyTzInfo>()?
    };
    let moment = datetime_with_zone(&fields, source, value.getattr("fold")?.is_truthy()?)?;
    // A direct astimezone call skips conversion for the same zone, even across a DST gap.
    let instant = moment
        .call_method1("astimezone", (&utc,))
        .map_err(|error| datetime_error(py, error, context))?;
    let local = instant
        .call_method1("astimezone", (zone_info(py, timezone)?,))
        .map_err(|error| datetime_error(py, error, context))?;
    datetime_parts(&local, context)
}

fn datetime_with_zone<'py>(
    fields: &DateTimeValue,
    zone: &Bound<'py, PyTzInfo>,
    fold: bool,
) -> PyResult<Bound<'py, PyDateTime>> {
    PyDateTime::new_with_fold(
        zone.py(),
        fields.date.year,
        fields.date.month,
        fields.date.day,
        fields.hour,
        fields.minute,
        fields.second,
        fields.microsecond,
        Some(zone),
        fold,
    )
}

fn datetime_parts(value: &Bound<'_, PyAny>, context: &str) -> PyResult<DateTimeValue> {
    Ok(DateTimeValue {
        date: DateValue {
            year: datetime_year_from_python(value, context)?,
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

#[expect(
    clippy::cast_possible_truncation,
    clippy::cast_sign_loss,
    reason = "bounded day counts give i32 years, months 1..12 and days 1..31"
)]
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
            data: LinkData::from_url(url, display_text),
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
            .direct_style(self.position, default_style)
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
        clear_cells(
            &mut state,
            BlockBounds {
                sheet,
                first_row: row,
                first_column: column,
                last_row: row,
                last_column: column,
            },
            "Cell.clear",
        )?;
        let original_merges = state.merges.len();
        state.merges.retain(|merge| {
            merge.sheet != sheet
                || row < merge.first_row
                || row > merge.last_row
                || column < merge.first_column
                || column > merge.last_column
        });
        state.ooxml.recalculate_on_open |= state.merges.len() != original_merges;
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
        // A grouped hyperlink can cover an existing formula in the source worksheet.
        let not_formula = || PyTypeError::new_err("cell.formula: cell is not FORMULA");
        if self.link.is_some() {
            return Err(not_formula());
        }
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
                .ok_or_else(not_formula),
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

fn cell_position(address: &str, context: impl std::fmt::Display) -> PyResult<(usize, usize)> {
    domain::limits::cell_position(address)
        .map_err(|_| PyValueError::new_err(format!("{context}: invalid address")))
}

fn cell_range(
    range: &str,
    context: impl std::fmt::Display,
) -> PyResult<(usize, usize, usize, usize)> {
    domain::limits::cell_range(range)
        .map_err(|_| PyValueError::new_err(format!("{context}: invalid range")))
}

fn cell_reference(row: usize, column: usize) -> String {
    ooxml::cell_reference(row, column)
}

fn cell_range_reference(table: &TableData) -> String {
    ooxml::cell_range_reference(table)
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
    fn hydrated_session_keeps_existing_cell_storage() {
        let mut state = state_with_worksheets(vec!["Report".to_owned()]);
        let position = (0, 0, 0);
        state
            .values
            .insert(position, CellValue::Text("keep".into()));
        let cell = std::ptr::from_ref(&state.values[&position]);

        state.hydrate_formula_groups().unwrap();

        assert_eq!(std::ptr::from_ref(&state.values[&position]), cell);
    }

    #[test]
    fn new_workbook_uses_one_value_after_overwriting_a_shifted_formula() {
        let mut state = state_with_worksheets(vec!["Data".into()]);
        super::write_cell_value(&mut state, (0, 0, 0), CellValue::Formula("=A2".into()));
        assert!(state.ooxml.patches.is_empty());
        super::insert_rows(&mut state, 0, 0, 1, "below").unwrap();
        assert!(state.ooxml.patches.is_empty());
        super::write_cell_value(&mut state, (0, 1, 0), CellValue::Text("new".into()));
        assert!(state.ooxml.patches.is_empty());
        assert!(matches!(&state.values[&(0,1,0)], CellValue::Text(text) if text == "new"));
    }

    #[test]
    fn inserting_rows_defers_inherited_styles_until_read() {
        let mut state = state_with_worksheets(vec!["Report".to_owned()]);
        for column in 0..2 {
            state
                .source_styles
                .insert((0, 1, column), super::default_style());
            state.ooxml.source_style_ids.insert((0, 1, column), 5);
        }
        let mut edited = super::default_style();
        edited.font.bold = true;
        state.styles.insert((0, 1, 1), edited);

        super::insert_rows(&mut state, 0, 1, 3, "below").unwrap();

        assert_eq!(state.styles.len(), 1);
        assert_eq!(state.source_styles.len(), 2);
        assert_eq!(state.ooxml.source_style_ids.len(), 2);
        assert!(state.ooxml.patches.is_empty());
        assert_eq!(state.operation_log.style_blocks.len(), 2);
        super::materialize_intersecting_style_blocks(&mut state, 0, 2, 0, 2, 0);
        assert_eq!(state.ooxml.source_style_ids[&(0, 2, 0)], 5);
        assert_eq!(state.ooxml.patches.len(), 1);
        assert_eq!(state.source_styles.len(), 3);
        assert_eq!(state.styles.len(), 1);
        state.commit();
        for row in 1..=4 {
            assert!(state.styles[&(0, row, 1)].font.bold);
            assert_eq!(state.ooxml.source_style_ids[&(0, row, 0)], 5);
        }
    }

    #[test]
    fn inserting_rows_moves_cached_formulas_and_patches_dependent_sheets() {
        let mut state = state_with_worksheets(vec!["Data".into(), "Other".into()]);
        state.ooxml.origin = Some(Default::default());
        for (position, expression, cache) in [
            ((0, 1, 1), "=A2", "first"),
            ((0, 3, 1), "=A4", "second"),
            ((1, 1, 1), "=Data!A2", "other"),
        ] {
            super::write_cell_value(&mut state, position, CellValue::Formula(expression.into()));
            state
                .formula_caches
                .insert(position, super::CachedValue::Text(cache.into()));
        }

        super::insert_rows(&mut state, 0, 1, 2, "above").unwrap();

        assert_eq!(state.values.len(), 3);
        assert_eq!(state.ooxml.patches.len(), 3);
        assert_eq!(state.formula_caches.len(), 3);
        for (position, expression, cache) in [
            ((0, 3, 1), "=A4", "first"),
            ((0, 5, 1), "=A6", "second"),
            ((1, 1, 1), "=Data!A4", "other"),
        ] {
            for cells in [&state.values, &state.ooxml.patches] {
                assert!(
                    matches!(&cells[&position], CellValue::Formula(value) if value == expression)
                );
            }
            assert!(
                matches!(&state.formula_caches[&position], super::CachedValue::Text(value) if value == cache)
            );
        }
    }

    #[test]
    fn rejected_formula_growth_leaves_cells_and_patches_in_original_positions() {
        let mut state = state_with_worksheets(vec!["Data".into(), "Other".into()]);
        state.ooxml.origin = Some(Default::default());
        let position = (0, 8, 1);
        let formula = format!("=A9{}", "+1".repeat(4095));
        super::write_cell_value(&mut state, position, CellValue::Formula(formula.clone()));
        super::write_cell_value(&mut state, (1, 0, 0), CellValue::Formula("=Data!A9".into()));
        state
            .formula_caches
            .insert(position, super::CachedValue::Boolean(true));
        state.styles.insert(position, super::default_style());

        let error = super::insert_rows(&mut state, 0, 8, 1, "below").unwrap_err();

        assert!(error.contains("Data!B9: formula exceeds 8192"));
        for cells in [&state.values, &state.ooxml.patches] {
            assert!(matches!(&cells[&position], CellValue::Formula(value) if value == &formula));
            assert!(matches!(&cells[&(1, 0, 0)], CellValue::Formula(value) if value == "=Data!A9"));
        }
        assert!(matches!(
            state.formula_caches[&position],
            super::CachedValue::Boolean(true)
        ));
        assert!(state.styles.contains_key(&position));
        assert!(state.ooxml.row_insertions.is_empty());
        assert!(state.operation_log.style_blocks.is_empty());
    }

    #[test]
    fn expands_shared_formula_references() {
        assert_eq!(
            translate_formula("=SUM(A1:$B1)", 2, 3, &[]).unwrap(),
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
        let (state, _) = session_from_ooxml(&bytes, &LoadLimits::default()).unwrap();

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
