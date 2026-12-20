use std::borrow::Cow;
use std::collections::{BTreeMap, HashMap, HashSet};

mod batch;
mod dxf;
mod load;
mod scalar;
mod tables;
mod text;
use batch::scan_batch_rows;
pub use batch::{BatchCellData, BatchRowsData};
use dxf::read_dxf_formats;
pub(crate) use dxf::DifferentialFormat;
pub(crate) use tables::{table_column_sources, TableXml};
pub(crate) use text::inline_text;
use text::{decode_xstring, encode_xstring, invalid_xml_character};

use crate::classic_zip::{self, ZipBuffer};
use crate::patcher::{
    patch_xlsx, patch_xlsx_styles, relationship_xml_for_check, tag_with_attributes,
};

use calamine::{DataRef, Reader, Xlsx};
use load::{XmlDepth, ZipBudget, ZipSource};
use quick_xml::events::{BytesStart, Event};
use quick_xml::name::ResolveResult;
use quick_xml::{NsReader, Reader as XmlReader};
use rust_xlsxwriter::{
    Format, Formula, IntoDataValidationValue, Table, TableColumn, Url, Workbook as XlsxWorkbook,
    XlsxError,
};
use ruxcel_application::workbook_service::{
    ApplicationError, BatchInput, BatchReader, BatchScanConfig, BatchScanError, OpenedWorkbook,
    WorkbookCodec, WorkbookLoadLimits,
};
use ruxcel_domain::error::DomainError;
pub use ruxcel_domain::formulas::cell_reference;
use ruxcel_domain::formulas::{translate_relative, StoredFormulaLength};
use ruxcel_domain::limits::{cell_position, cell_range, cell_range_or_cell};
use ruxcel_domain::operations::{BlockBounds, Position, TableCell};
use ruxcel_domain::styles::{
    default_border, AlignmentData, BorderData, BorderSideData, ColorValue, FillData, FontData,
    NumberFormatOrigin, SourceColor, SourceStyle, StyleData,
};
use ruxcel_domain::table_sort::TableSort;
use ruxcel_domain::template::{
    affected_by_repeat, pivot_output_after_repeats, repeat_row_entries, shifted_row, TemplateBlock,
    UntouchedCells,
};
use ruxcel_domain::values::{CachedValue, CellValue, DateTimeValue, DateValue, LinkData};
use ruxcel_domain::workbook::{
    FormulaGroup, FormulaGroupKind, TableData, WorkbookDefaults, WorkbookState,
};
use std::io::{BufReader, Cursor, Read, Write};
use std::sync::Arc;
use zip::write::SimpleFileOptions;
use zip::{ZipArchive, ZipWriter};

pub struct OoxmlCodec;

impl OoxmlCodec {
    /// Stream a new scalar package to a private, initially empty buffer.
    /// A general workbook still needs intermediate parts or its source archive.
    pub fn write_scalar_to<W: Write + Read + std::io::Seek>(
        state: &WorkbookState,
        metadata: &OoxmlMetadata,
        sink: W,
    ) -> Result<Option<W>, ApplicationError> {
        if metadata.origin.is_some() || !scalar::supports(state) {
            return Ok(None);
        }
        validate_cell_values(state, metadata)?;
        scalar::write(state, sink).map(Some)
    }
}

impl WorkbookCodec for OoxmlCodec {
    type Metadata = OoxmlMetadata;

    fn read(&self, bytes: Cow<'_, [u8]>) -> Result<OpenedWorkbook<Self::Metadata>, String> {
        let mut workbook = read_workbook(&bytes)?;
        // Keep the original ZIP for lazy groups and for patching independently rendered copies.
        workbook.metadata.origin = Some(Arc::new(bytes.into_owned()));
        Ok(workbook)
    }

    fn write(
        &self,
        state: &WorkbookState,
        metadata: &Self::Metadata,
    ) -> Result<Vec<u8>, ApplicationError> {
        // Keep the editable snapshot intact when a general writer needs maps.
        let mut expanded;
        let scalar = metadata.origin.is_none() && scalar::supports(state);
        let state = if !scalar && !state.dense.is_empty() {
            expanded = state.clone();
            expanded.expand_dense(default_style);
            &expanded
        } else {
            state
        };
        validate_cell_values(state, metadata)?;
        if let Some(origin) = &metadata.origin {
            return patch_xlsx(origin, state, metadata).map_err(ApplicationError::External);
        }
        if scalar {
            return scalar::write(state, Cursor::new(Vec::new())).map(Cursor::into_inner);
        }
        let mut output = ZipBuffer::default();
        build_xlsx(state)?
            .save_to_writer(&mut output)
            .map_err(|error| ApplicationError::External(format!("classic ZIP: {error}")))?;
        let bytes = output.into_bytes().map_err(ApplicationError::External)?;
        if writer_output_is_final(state) {
            return Ok(bytes);
        }
        let errors = state
            .values
            .iter()
            .filter_map(|(&(sheet, row, column), value)| match value {
                CellValue::Error(error) => Some((sheet, row, column, *error)),
                _ => None,
            })
            .collect::<Vec<_>>();
        finalize_worksheets(
            write_error_cells(bytes, &errors).map_err(ApplicationError::External)?,
            &state.merges,
            Some(state),
        )
        .map_err(ApplicationError::External)
    }
    fn validate_load_limits(&self, bytes: &[u8], limits: WorkbookLoadLimits) -> Result<(), String> {
        validate_load_limits(
            bytes,
            limits.max_compressed_bytes,
            limits.max_uncompressed_bytes,
            limits.max_compression_ratio,
            limits.max_xml_depth,
        )
    }

    fn has_unsupported_artifacts(&self, bytes: &[u8]) -> Result<bool, String> {
        has_unsupported_artifacts(bytes)
    }

    fn hydrate_formula_groups(
        &self,
        state: &mut WorkbookState,
        metadata: &mut Self::Metadata,
    ) -> Result<(), String> {
        if !metadata.formula_groups_pending {
            return Ok(());
        }
        let bytes = metadata
            .origin
            .as_ref()
            .ok_or("missing source for formula groups")?;
        // Update the session only after parsing every group successfully.
        state.formula_groups =
            read_formula_groups(bytes, &metadata.source_sheet_parts, &state.worksheets)?;
        metadata.formula_groups_pending = false;
        if state.read_only {
            metadata.origin = None;
        }
        Ok(())
    }
}

pub type DirectStyles = HashMap<(usize, usize, usize), StyleData>;
pub type CellStyleIds = HashMap<(usize, usize, usize), usize>;

pub(crate) const ROW_ATTRIBUTES: &[&str] = &[
    "ht",
    "customHeight",
    "s",
    "customFormat",
    "hidden",
    "outlineLevel",
    "collapsed",
    "thickTop",
    "thickBot",
    "ph",
];

#[derive(Clone)]
pub struct GroupedLink {
    target: LinkData,
    pub areas: Vec<BlockBounds>,
}

#[derive(Clone, Copy)]
pub struct UnmappedCell {
    pub(crate) source_row: usize,
    has_value: bool,
}

#[derive(Clone, Default)]
pub struct OoxmlMetadata {
    // Added worksheets follow the original sheets in the IR and have no source XML.
    pub(crate) source_sheet_parts: Vec<String>,
    pub(crate) source_sheet_ids: HashSet<u32>,
    pub(crate) styles_part: Option<String>,
    pub(crate) strict: bool,
    pub patches: HashMap<(usize, usize, usize), CellValue>,
    pub source_style_ids: CellStyleIds,
    pub(crate) source_xfs: SourceXfs,
    // XML cells without an IR value at open. Keep the source row across writes
    // so Template copies the original attributes before applying value patches.
    pub unmapped_cells: HashMap<Position, UnmappedCell>,
    // Original hyperlink anchor -> surviving rectangles in current worksheet coordinates.
    pub grouped_links: HashMap<Position, GroupedLink>,
    pub pivots: Vec<PivotData>,
    pub formula_groups_pending: bool,
    pub origin: Option<Arc<Vec<u8>>>,
    pub row_insertions: Vec<(usize, usize, usize)>,
    pub clears: HashSet<(usize, usize, usize)>,
    pub clear_sheets: HashSet<usize>,
    pub changed_panes: HashSet<usize>,
    // A render or an in-place change to the original layout or link areas
    // may leave no cell or part patches to signal a change on save.
    pub recalculate_on_open: bool,
    pub tables: HashMap<(usize, String), TableMetadata>,
    pub deleted_tables: Vec<DeletedTable>,
    pub template_clears: HashSet<(usize, usize, usize)>,
    pub(crate) repeated_sheets: HashSet<usize>,
    // Map each logical formatted row to the corresponding source XML row.
    pub row_attribute_sources: HashMap<(usize, usize), usize>,
}

impl OoxmlMetadata {
    pub fn stored_formula_length(&self) -> Option<StoredFormulaLength> {
        // Only the new-workbook writer expands function names (e.g. _xlfn.IFS).
        if self.origin.is_some() {
            return None;
        }
        Some(|expression| writer_formula(expression).to_string_value().chars().count())
    }

    pub(crate) fn grouped_link_at(&self, position: Position) -> Option<&GroupedLink> {
        self.grouped_links
            .values()
            .find(|link| link.areas.iter().any(|area| area.contains(position)))
    }

    pub fn cell_value(&self, state: &WorkbookState, position: Position) -> Option<CellValue> {
        let value = state.values.get(&position);
        // A hyperlink can cover a cell with its own text or formula.
        if !matches!(value, Some(CellValue::Link(_))) {
            if let Some(link) = self.grouped_link_at(position) {
                return Some(link_cell(link.target.clone(), value));
            }
        }
        value
            .cloned()
            .or_else(|| state.dense.get(position).map(|v| v.to_cell()))
    }

    pub fn table_cell(&self, state: &WorkbookState, position: Position) -> TableCell {
        if self.has_unmapped_value(position) {
            return TableCell::Unmapped;
        }
        match self.cell_value(state, position) {
            None | Some(CellValue::Blank) => TableCell::Blank,
            Some(value) => TableCell::Value(value),
        }
    }

    pub fn has_unmapped_value(&self, position: Position) -> bool {
        self.unmapped_cells
            .get(&position)
            .is_some_and(|cell| cell.has_value)
            && !self.patches.contains_key(&position)
            && !self.clears.contains(&position)
    }

    pub fn unmapped_value_in(&self, bounds: BlockBounds) -> Option<Position> {
        self.unmapped_cells
            .keys()
            .copied()
            .filter(|&position| bounds.contains(position) && self.has_unmapped_value(position))
            .min()
    }

    fn moved_cell_patch(&self, position: Position, value: &CellValue) -> CellValue {
        // The source hyperlink element already carries the relationship for this area.
        if let CellValue::Link(link) = value {
            if self.grouped_link_at(position).is_some() {
                return CellValue::Text(link.display_text.as_ref().unwrap_or(&link.url).clone());
            }
        }
        value.clone()
    }

    pub fn clear_grouped_links(&mut self, range: BlockBounds) {
        for GroupedLink { areas, .. } in self.grouped_links.values_mut() {
            let mut pieces = Vec::new();
            areas.retain(|area| {
                if let Some((_, outside)) = area.split_intersection(range) {
                    self.recalculate_on_open = true;
                    pieces.extend(outside);
                    return false;
                }
                true
            });
            areas.extend(pieces);
        }
    }
}

impl ruxcel_application::table_sort_service::TableSortMetadata for OoxmlMetadata {
    fn prepare_sorted_rows(&mut self, state: &mut WorkbookState, sort: &TableSort<'_>) {
        if self.origin.is_none() {
            return;
        }
        for group in self.grouped_links.values_mut() {
            sort.reorder_areas(&mut group.areas);
        }
        let table = sort.table;
        let last_row = table.last_row - usize::from(table.totals.is_some());
        for row in table.first_body_row()..=last_row {
            for column in table.first_column..=table.last_column {
                let position = (table.sheet, row, column);
                state.styles.entry(position).or_insert_with(default_style);
                if let Some(value) = state.values.get(&position) {
                    self.patches
                        .insert(position, self.moved_cell_patch(position, value));
                    self.clears.remove(&position);
                } else {
                    self.patches.remove(&position);
                    self.clears.insert(position);
                }
            }
        }
    }
}

#[derive(Clone, Default)]
pub struct TableMetadata {
    pub(crate) columns: Vec<(String, Option<usize>)>,
    pub part: Option<String>,
    pub dirty: bool,
    // Changes to the top edge by apply_spec leave the underlying cells in place.
    pub resize_row_delta: isize,
}

#[derive(Clone)]
pub struct DeletedTable {
    pub sheet: usize,
    pub part: String,
}

#[derive(Clone)]
pub struct TablePart {
    pub table: TableData,
    pub part: String,
    pub relationship_id: String,
    pub id: usize,
    pub target: String,
}

#[derive(Clone)]
pub struct PivotData {
    pub source_table: Option<String>,
    pub source_renamed: bool,
    pub source_range: Option<BlockBounds>,
    pub output_range: BlockBounds,
    pub cache_part: String,
    pub cache_records: Vec<String>,
    pub table_part: String,
}

pub struct FormulaXmlCell {
    pub row: usize,
    pub column: usize,
    pub dynamic: bool,
}

pub struct FormulaXml {
    pub kind: String,
    pub range: Option<String>,
    pub shared_index: Option<usize>,
    pub expression: String,
}

struct SharedFormulaXml {
    anchor: (usize, usize),
    bounds: (usize, usize, usize, usize),
    expression: String,
    members: Vec<(usize, usize)>,
}

// Only for positions returned by quick-xml while parsing an in-memory slice.
#[expect(
    clippy::cast_possible_truncation,
    reason = "the source slice already fits in usize"
)]
pub(crate) fn xml_offset(offset: u64) -> usize {
    offset as usize
}

fn sheet_delta(position: usize, anchor: usize) -> Result<isize, String> {
    let coordinate = |n| isize::try_from(n).map_err(|_| "invalid worksheet coordinate");
    Ok(coordinate(position)? - coordinate(anchor)?)
}

impl SharedFormulaXml {
    fn expression_at(
        &self,
        (row, column): (usize, usize),
        worksheets: &[String],
    ) -> Result<String, String> {
        let (anchor_row, anchor_column) = self.anchor;
        translate_relative(
            &self.expression,
            sheet_delta(row, anchor_row)?,
            sheet_delta(column, anchor_column)?,
            worksheets,
        )
        .map_err(|error| error.to_string())
    }
}

fn shared_formula<'a>(
    groups: &'a mut HashMap<usize, SharedFormulaXml>,
    position: (usize, usize),
    formula: &mut FormulaXml,
) -> Result<&'a mut SharedFormulaXml, String> {
    use std::collections::hash_map::Entry;

    let index = formula
        .shared_index
        .ok_or("missing or invalid shared formula index")?;
    let group = match (groups.entry(index), formula.range.as_deref()) {
        (Entry::Vacant(_), None) => {
            return Err("shared formula follower has no preceding anchor".to_owned());
        }
        (Entry::Occupied(_), Some(_)) => {
            return Err("duplicate shared formula anchor".to_owned());
        }
        (Entry::Vacant(entry), Some(range)) => {
            if formula.expression.trim().is_empty() {
                return Err("empty shared formula anchor".to_owned());
            }
            let bounds = cell_range_or_cell(range)
                .map_err(|error| format!("invalid shared formula range: {error}"))?;
            entry.insert(SharedFormulaXml {
                anchor: position,
                bounds,
                expression: formula_expression(std::mem::take(&mut formula.expression)),
                members: Vec::new(),
            })
        }
        (Entry::Occupied(entry), None) => entry.into_mut(),
    };
    let (first_row, first_column, last_row, last_column) = group.bounds;
    let (row, column) = position;
    if !(first_row..=last_row).contains(&row) || !(first_column..=last_column).contains(&column) {
        return Err("shared formula member outside anchor range".to_owned());
    }
    Ok(group)
}

pub fn replace_xml_attribute(tag: &str, name: &str, value: &str) -> String {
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

pub fn relationship_target(xml: &str, id: &str) -> Option<String> {
    event_attribute(&relationship_by_id(xml, id)?, b"Target")
}

fn relationship_by_id<'a>(xml: &'a str, id: &str) -> Option<BytesStart<'a>> {
    let mut reader = NsReader::from_str(xml);
    loop {
        match next_relationship_tag(&mut reader).ok()?.1 {
            Event::Start(tag) | Event::Empty(tag)
                if tag.local_name().as_ref() == b"Relationship"
                    && event_attribute(&tag, b"Id").as_deref() == Some(id) =>
            {
                return Some(tag);
            }
            Event::Eof => return None,
            _ => {}
        }
    }
}

pub fn xml_attribute(tag: &str, name: &str) -> Option<String> {
    let marker = format!("{name}=\"");
    let value = tag.split_once(&marker)?.1.split_once('"')?.0;
    Some(xml_unescape(value))
}

pub fn normalize_part(base: &str, target: &str) -> String {
    let mut parts = if target.starts_with('/') || base.is_empty() {
        Vec::new()
    } else {
        base.split('/').collect()
    };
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

pub(crate) fn part_directory(part: &str) -> &str {
    part.rsplit_once('/').map_or("", |(directory, _)| directory)
}

pub fn relative_part(from: &str, to: &str) -> Result<String, String> {
    if from.is_empty() {
        return Err("invalid worksheet part".to_owned());
    }
    let directory = part_directory(from);
    if directory.is_empty() {
        return Ok(to.to_owned());
    }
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

pub fn part_relationship_part(part: &str) -> Result<String, String> {
    match part.rsplit_once('/') {
        Some((directory, name)) => Ok(format!("{directory}/_rels/{name}.rels")),
        None if !part.is_empty() => Ok(format!("_rels/{part}.rels")),
        None => Err("invalid package part".to_owned()),
    }
}

// workbook_sheets rejects ZIP names that differ only by ASCII case. Keep
// the stored spelling for existing relationships and use the standard path
// when adding the first relationship to a worksheet.
pub(crate) struct RelationshipParts(HashMap<String, String>);

impl RelationshipParts {
    pub(crate) fn new<R: Read + std::io::Seek>(archive: &ZipArchive<R>) -> Self {
        Self(
            archive
                .file_names()
                .filter(|name| {
                    name.rsplit_once('.')
                        .is_some_and(|(_, ext)| ext.eq_ignore_ascii_case("rels"))
                })
                .map(|name| (name.to_ascii_lowercase(), name.to_owned()))
                .collect(),
        )
    }

    pub(crate) fn for_owner(&self, owner: &str) -> Result<String, String> {
        let name = part_relationship_part(owner)?;
        Ok(self
            .0
            .get(&name.to_ascii_lowercase())
            .cloned()
            .unwrap_or(name))
    }
}

pub fn normalize_color(value: &str) -> Result<String, String> {
    if value.len() != 7
        || !value.starts_with('#')
        || !value[1..]
            .chars()
            .all(|character| character.is_ascii_hexdigit())
    {
        return Err("Color: expected #RRGGBB".to_owned());
    }
    Ok(value.to_ascii_uppercase())
}

pub fn cell_range_reference(table: &TableData) -> String {
    table_reference_through(table, table.last_row)
}

fn table_filter_reference(table: &TableData) -> String {
    let last = table
        .last_row
        .saturating_sub(usize::from(table.totals.is_some()));
    table_reference_through(table, last)
}

fn table_reference_through(table: &TableData, last_row: usize) -> String {
    format!(
        "{}:{}",
        cell_reference(table.first_row, table.first_column),
        cell_reference(last_row, table.last_column)
    )
}

pub fn xml_escape(value: &str) -> String {
    value
        .replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
}

pub fn xml_escape_attribute(value: &str) -> String {
    xml_escape(value)
        .replace('"', "&quot;")
        .replace('\n', "&#xA;")
        .replace('\r', "&#xD;")
        .replace('\t', "&#x9;")
}

#[derive(Default)]
pub(crate) struct TableDxfIds(pub HashMap<String, Vec<Option<usize>>>);

impl TableDxfIds {
    pub(crate) fn columns(&self, table: &TableData) -> &[Option<usize>] {
        self.0.get(&table.name).map_or(&[], Vec::as_slice)
    }
}

pub fn table_xml(table: &TableData, id: usize) -> String {
    table_xml_in_namespace(table, id, MAIN_NS, &[])
}

pub(crate) fn table_xml_in_namespace(
    table: &TableData,
    id: usize,
    main_ns: &str,
    dxfs: &[Option<usize>],
) -> String {
    let reference = cell_range_reference(table);
    let filter = table_filter_reference(table);
    let columns = table_columns_with_dxfs(table, dxfs);
    let totals = if table.totals.is_some() {
        " totalsRowShown=\"1\" totalsRowCount=\"1\""
    } else {
        ""
    };
    let style = table
        .style
        .as_ref()
        .map_or_else(String::new, |style| table_style_xml(style, ""));
    format!(
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><table xmlns=\"{main_ns}\" id=\"{id}\" name=\"{}\" displayName=\"{}\" ref=\"{reference}\"{totals}><autoFilter ref=\"{filter}\"/>{columns}{style}</table>",
        xml_escape_attribute(&table.name),
        xml_escape_attribute(&table.name),
    )
}

fn table_style_xml(style: &str, prefix: &str) -> String {
    format!(
        "<{prefix}tableStyleInfo name=\"{}\" showFirstColumn=\"0\" showLastColumn=\"0\" showRowStripes=\"1\" showColumnStripes=\"0\"/>",
        xml_escape_attribute(style)
    )
}

pub fn table_columns_xml(table: &TableData) -> String {
    table_columns_with_dxfs(table, &[])
}

fn table_column_attributes(table: &TableData, header: &str, dxf: Option<usize>) -> String {
    let name = xml_escape_attribute(&encode_xstring(header));
    let mut attributes = format!(r#" name="{name}""#);
    if let Some(id) = dxf {
        attributes.push_str(&format!(r#" dataDxfId="{id}""#));
    }
    if let Some(total) = table.totals.as_ref().and_then(|totals| totals.get(header)) {
        attributes.push_str(&format!(
            r#" totalsRowFunction="{}""#,
            xml_escape_attribute(total)
        ));
    }
    attributes
}

fn table_columns_with_dxfs(table: &TableData, dxfs: &[Option<usize>]) -> String {
    let columns = table
        .headers
        .iter()
        .enumerate()
        .map(|(index, header)| {
            format!(
                "<tableColumn id=\"{}\"{}/>",
                index + 1,
                table_column_attributes(table, header, dxfs.get(index).copied().flatten())
            )
        })
        .collect::<String>();
    format!(
        "<tableColumns count=\"{}\">{columns}</tableColumns>",
        table.headers.len()
    )
}

pub fn patch_table_xml(xml: &mut String, table: &TableData) -> Result<(), String> {
    *xml = TableXml::parse(xml)?.patch(xml, table, &[], 0)?;
    Ok(())
}

// Layout supported both by the scalar serializer and the plain writer.
// Keep this allowlist in sync with write_error_cells and finalize_worksheets.
fn simple_layout(state: &WorkbookState) -> bool {
    state.source_styles.is_empty()
        && state.merges.is_empty()
        && state.tables.is_empty()
        && state.row_heights.is_empty()
        && state.column_widths.is_empty()
        && state.freeze_panes.is_empty()
        && !state.worksheets.is_empty()
        && state
            .worksheets
            .iter()
            .all(|name| !name.contains(['\t', '\r']))
}

fn writer_output_is_final(state: &WorkbookState) -> bool {
    state.styles.is_empty()
        && simple_layout(state)
        && state.values.values().all(|value| match value {
            CellValue::Number(number) => number.is_finite(),
            CellValue::Boolean(_) | CellValue::Blank => true,
            CellValue::Text(text) => !needs_inline_text(text),
            _ => false,
        })
}

pub fn write_merges(
    bytes: Vec<u8>,
    merges: &[ruxcel_domain::workbook::Merge],
) -> Result<Vec<u8>, String> {
    finalize_worksheets(bytes, merges, None)
}

fn finalize_worksheets(
    bytes: Vec<u8>,
    merges: &[ruxcel_domain::workbook::Merge],
    state: Option<&WorkbookState>,
) -> Result<Vec<u8>, String> {
    let tables = state.map_or(&[][..], |state| state.tables.as_slice());
    let (style_ids, styles_xml, dxfs) = match state {
        Some(state) => patch_xlsx_styles(&bytes, state, CellStyleIds::new(), None, &[])?,
        None => (CellStyleIds::new(), None, TableDxfIds::default()),
    };
    // Different URLs can produce the same writer target (e.g. %2F and %252F).
    // Match the source by cell and relationship ID.
    let mut link_sources = HashMap::<String, (String, HashMap<String, &str>)>::new();
    // write_merges can receive arbitrary bytes. Error cells need a prior repack.
    let mut primary_writer = state.is_some();
    if let Some(state) = state {
        for (&(sheet, row, column), value) in &state.values {
            if matches!(value, CellValue::Error(_)) {
                primary_writer = false;
            }
            let CellValue::Link(link) = value else {
                continue;
            };
            if !link.internal && (link.url.contains('%') || link.url.ends_with('#')) {
                let part = format!("xl/worksheets/sheet{}.xml", sheet + 1);
                let (_, refs) = link_sources
                    .entry(part_relationship_part(&part)?)
                    .or_insert_with(|| (part, HashMap::new()));
                refs.insert(cell_reference(row, column), &link.url);
            }
        }
    }
    let mut archive = ZipArchive::new(Cursor::new(bytes)).map_err(|error| error.to_string())?;
    let mut output = ZipWriter::new(ZipBuffer::default());
    for index in 0..archive.len() {
        if primary_writer && copy_writer_strings(&mut archive, index, &mut output)? {
            continue;
        }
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
            if let Some(state) = state {
                write_worksheet_metadata(&mut xml, sheet - 1, state, &style_ids)?;
            }
            patch_merges(&mut xml, sheet - 1, merges)?;
            contents = xml.into_bytes();
        } else if let Some((sheet, refs)) = link_sources.get(&name) {
            let xml = zip_text(&mut archive, sheet)?;
            let relationships =
                std::str::from_utf8(&contents).map_err(|error| error.to_string())?;
            contents = restore_link_targets(&xml, refs, relationships)?.into_bytes();
        } else if name == "xl/workbook.xml" && contents.iter().any(|b| matches!(b, b'\t' | b'\r')) {
            let xml = std::str::from_utf8(&contents).map_err(|error| error.to_string())?;
            contents = preserve_sheet_name_whitespace(xml)?.into_bytes();
        } else if name == STYLES_PART {
            if let Some(styles) = &styles_xml {
                contents = styles.as_bytes().to_vec();
            }
        } else if !tables.is_empty() && name.starts_with("xl/tables/") && name.ends_with(".xml") {
            let xml = String::from_utf8(contents).map_err(|error| error.to_string())?;
            let tags = TableXml::parse(&xml)?;
            let table = tags
                .root
                .attr(b"displayName")
                .and_then(|name| tables.iter().find(|table| table.name == name))
                .ok_or_else(|| format!("unknown table in {name}"))?;
            let xml = tags.patch(&xml, table, dxfs.columns(table), 0)?;
            contents = xml.into_bytes();
        }
        // The writer can strip the entire file URL while separating its fragment.
        // Check the final relationship after any empty fragment was restored.
        if state.is_some() && name.starts_with("xl/worksheets/_rels/") && name.ends_with(".rels") {
            let xml = std::str::from_utf8(&contents).map_err(|error| error.to_string())?;
            if hyperlink_targets(xml)?
                .values()
                .flatten()
                .any(|url| url.trim().is_empty())
            {
                return Err(format!("{name}: empty hyperlink target"));
            }
        }
        classic_zip::write_part(&mut output, &name, &[&contents])?;
    }
    classic_zip::finish(output)
}

// Finalization only edits sheets, relationships, workbook, styles and tables.
// The primary writer has already closed a classic ZIP on immutable bytes.
fn copy_writer_strings<W: Write + std::io::Seek>(
    archive: &mut ZipArchive<Cursor<Vec<u8>>>,
    index: usize,
    output: &mut ZipWriter<W>,
) -> Result<bool, String> {
    if archive.name_for_index(index) != Some(SHARED_STRINGS_PART) {
        return Ok(false);
    }
    // The writer emits consecutive entries in directory order, without descriptors.
    let directory = archive.central_directory_start();
    let end = if index + 1 == archive.len() {
        directory
    } else {
        archive
            .by_index_raw(index + 1)
            .map_err(|error| error.to_string())?
            .header_start()
    };
    let mut file = archive.by_index(index).map_err(|error| error.to_string())?;
    if file.compression() != zip::CompressionMethod::Deflated {
        return Ok(false);
    }
    if end > directory
        || file.size().max(file.compressed_size()) > zip::ZIP64_BYTES_THR
        || file.data_start().checked_add(file.compressed_size()) != Some(end)
    {
        return Err(format!("{SHARED_STRINGS_PART}: invalid classic ZIP sizes"));
    }
    // Raw copying skips CRC verification. Drain the decoder to EOF first.
    let size = std::io::copy(&mut file, &mut std::io::sink())
        .map_err(|error| format!("{SHARED_STRINGS_PART}: {error}"))?;
    if size != file.size() {
        return Err(format!(
            "{SHARED_STRINGS_PART}: incorrect uncompressed size"
        ));
    }
    drop(file);
    let raw = archive
        .by_index_raw(index)
        .map_err(|error| error.to_string())?;
    output
        .raw_copy_file_touch(raw, zip::DateTime::default_for_write(), Some(0o644))
        .map_err(|error| format!("classic ZIP: {error}"))?;
    Ok(true)
}

#[test]
fn writer_strings_retain_deflate_bytes_and_check_crc_and_size() {
    let mut workbook = XlsxWorkbook::new();
    workbook
        .add_worksheet()
        .write_string(0, 0, "A & B ".repeat(2048))
        .unwrap();
    let bytes = workbook.save_to_buffer().unwrap();
    let mut source = ZipArchive::new(Cursor::new(bytes.clone())).unwrap();
    let index = source.index_for_name(SHARED_STRINGS_PART).unwrap();
    let mut original = Vec::new();
    let mut part = source.by_index_raw(index).unwrap();
    let header = usize::try_from(part.central_header_start()).unwrap();
    part.read_to_end(&mut original).unwrap();
    drop(part);

    let mut output = ZipWriter::new(Cursor::new(Vec::new()));
    assert!(copy_writer_strings(&mut source, index, &mut output).unwrap());
    let mut result = ZipArchive::new(output.finish().unwrap()).unwrap();
    let mut copied = Vec::new();
    result
        .by_index_raw(0)
        .unwrap()
        .read_to_end(&mut copied)
        .unwrap();
    assert_eq!(copied, original);

    // Central directory CRC, compressed and uncompressed sizes.
    for field in [16, 20, 24] {
        let mut damaged = bytes.clone();
        damaged[header + field] ^= 1;
        let mut source = ZipArchive::new(Cursor::new(damaged)).unwrap();
        let mut output = ZipWriter::new(Cursor::new(Vec::new()));
        assert!(copy_writer_strings(&mut source, index, &mut output).is_err());
    }
}

// The new workbook writer quotes LF, but XML readers also normalize literal
// tab and CR in sheet names to spaces. Keep these out of the Xstring codec.
fn preserve_sheet_name_whitespace(xml: &str) -> Result<String, String> {
    let mut reader = NsReader::from_str(xml);
    let mut output = String::new();
    let mut copied = 0;
    loop {
        let (start, event) = next_spreadsheet_tag(&mut reader, |name| {
            matches!(name, b"workbook" | b"sheets" | b"sheet")
        })?;
        match event {
            Event::Empty(tag) if tag.local_name().as_ref() == b"sheet" => {
                let name = event_attribute(&tag, b"name").ok_or("missing worksheet name")?;
                if name.contains(['\t', '\r']) {
                    let end = xml_offset(reader.buffer_position());
                    output.push_str(&xml[copied..start]);
                    output.push_str(&replace_xml_attribute(
                        &xml[start..end],
                        "name",
                        &xml_escape_attribute(&name),
                    ));
                    copied = end;
                }
            }
            Event::Eof => break,
            _ => {}
        }
    }
    output.push_str(&xml[copied..]);
    Ok(output)
}

fn restore_link_target(url: &str, target: &str) -> String {
    let (base, fragment) = match url.split_once('#') {
        Some((base, fragment)) if !target.contains('#') => (base, Some(fragment)),
        _ => (url, None),
    };
    let mut restored = String::new();
    let mut copied = 0;
    // rust_xlsxwriter skips escaping the entire target when it recognizes %25.
    // Otherwise undo only the extra "25" in %25HH, keeping literal '%' escaped.
    if !base.contains("%25") {
        for (start, _) in target.match_indices("%25") {
            if target
                .as_bytes()
                .get(start + 3..start + 5)
                .is_some_and(|digits| digits.iter().all(u8::is_ascii_hexdigit))
            {
                restored.push_str(&target[copied..=start]);
                copied = start + 3;
            }
        }
    }
    restored.push_str(&target[copied..]);
    if fragment == Some("") {
        restored.push('#');
    }
    restored
}

fn restore_link_targets(
    sheet: &str,
    refs: &HashMap<String, &str>,
    relationships: &str,
) -> Result<String, String> {
    let mut reader = NsReader::from_str(sheet);
    let mut ids = HashMap::new();
    while let Some((tag, id)) = next_worksheet_hyperlink(&mut reader)? {
        let url = event_attribute(&tag, b"ref").and_then(|reference| refs.get(&reference));
        if let (Some(id), Some(url)) = (id, url) {
            ids.insert(id, *url);
        }
    }
    let mut reader = NsReader::from_str(relationships);
    let mut output = String::new();
    let mut copied = 0;
    while !ids.is_empty() {
        let (start, event) = next_relationship_tag(&mut reader)?;
        let tag = match event {
            Event::Start(tag) | Event::Empty(tag)
                if tag.local_name().as_ref() == b"Relationship" =>
            {
                tag
            }
            Event::Eof => return Err("missing hyperlink relationship".to_owned()),
            _ => continue,
        };
        if let Some(url) = event_attribute(&tag, b"Id").and_then(|id| ids.remove(&id)) {
            let target = event_attribute(&tag, b"Target").ok_or("missing hyperlink target")?;
            let restored = restore_link_target(url, &target);
            if restored != target {
                output.push_str(&relationships[copied..start + 1]);
                output.push_str(&tag_with_attributes(&tag, &[("Target", &restored)])?);
                copied = start + 1 + tag.len();
            }
        }
    }
    output.push_str(&relationships[copied..]);
    Ok(output)
}

// next_spreadsheet_tag also accepts unqualified test workbooks. Do not mix
// unqualified elements with a worksheet in a bound namespace.
fn spreadsheet_namespace<R: std::io::BufRead>(
    reader: &NsReader<R>,
    tag: &BytesStart<'_>,
) -> Option<&'static [u8]> {
    let ResolveResult::Bound(uri) = reader.resolve_element(tag.name()).0 else {
        return None;
    };
    let namespace = namespace_uri(uri.as_ref());
    SPREADSHEET_NAMESPACES
        .iter()
        .copied()
        .find(|ns| *ns == namespace.as_ref())
}

pub(crate) fn worksheet_section<'a>(
    reader: &mut NsReader<&'a [u8]>,
    section: &[u8],
    follows: impl Fn(&[u8]) -> bool,
) -> Result<(String, usize, Event<'a>), String> {
    spreadsheet_section(reader, "worksheet", section, follows)
}

// Skip sheetData and extensions as entire subtrees. Their contents must
// never be treated as direct children of the worksheet or workbook.
pub(crate) fn spreadsheet_section<'a>(
    reader: &mut NsReader<&'a [u8]>,
    root_name: &str,
    section: &[u8],
    follows: impl Fn(&[u8]) -> bool,
) -> Result<(String, usize, Event<'a>), String> {
    let (_, Event::Start(root)) =
        next_spreadsheet_tag(reader, |name| name == root_name.as_bytes())?
    else {
        return Err(format!("invalid {root_name}"));
    };
    let namespace = spreadsheet_namespace(reader, &root);
    let prefix = root
        .name()
        .prefix()
        .map(|name| format!("{}:", String::from_utf8_lossy(name.as_ref())))
        .unwrap_or_default();
    let mut insertion = None;
    loop {
        let (start, event) = next_spreadsheet_tag(reader, |name| name == section || follows(name))?;
        match &event {
            Event::Start(tag) | Event::Empty(tag) => {
                if spreadsheet_namespace(reader, tag) == namespace {
                    if tag.local_name().as_ref() == section {
                        return Ok((prefix, start, event));
                    }
                    insertion.get_or_insert(start);
                }
                if matches!(event, Event::Start(_)) {
                    skip_xml_element(reader)?;
                }
            }
            Event::End(_) => return Ok((prefix, insertion.unwrap_or(start), event)),
            _ => return Err(format!("incomplete {root_name}")),
        }
    }
}

pub(crate) fn worksheet_part_ids(
    xml: &str,
    section: &[u8],
    part: &[u8],
) -> Result<Vec<String>, String> {
    let mut reader = NsReader::from_str(xml);
    reader.config_mut().expand_empty_elements = true;
    let mut ids = Vec::new();
    let (_, _, Event::Start(parent)) = worksheet_section(&mut reader, section, |_| false)? else {
        return Ok(ids);
    };
    visit_worksheet_parts(&mut reader, &parent, part, |_, _, id| {
        ids.extend(id);
        Ok(())
    })?;
    Ok(ids)
}

// Use the same direct children for reading relationship IDs and patching their
// byte ranges. Return the beginning of the closing tag for new references.
pub(crate) fn visit_worksheet_parts(
    reader: &mut NsReader<&[u8]>,
    parent: &BytesStart<'_>,
    part: &[u8],
    mut visit: impl FnMut(std::ops::Range<usize>, &BytesStart<'_>, Option<String>) -> Result<(), String>,
) -> Result<usize, String> {
    let namespace = spreadsheet_namespace(reader, parent);
    loop {
        let (start, event) = next_spreadsheet_tag(reader, |name| name == part)?;
        let tag = match &event {
            Event::Start(tag) | Event::Empty(tag) => tag,
            Event::End(_) => return Ok(start),
            _ => return Err("incomplete worksheet parts".to_owned()),
        };
        let direct = spreadsheet_namespace(reader, tag) == namespace;
        let id = if direct {
            if matches!(part, b"pivotTablePart" | b"pivotCache") {
                check_pivot_attributes(reader, tag)?;
            }
            relationship_id(reader, tag)?
        } else {
            None
        };
        if matches!(event, Event::Start(_)) {
            reader
                .read_to_end(tag.name())
                .map_err(|error| error.to_string())?;
        }
        if direct {
            visit(start..xml_offset(reader.buffer_position()), tag, id)?;
        }
    }
}

pub(crate) fn patch_sheet_dimension(xml: &mut String) -> Result<(), String> {
    let mut reader = NsReader::from_str(xml);
    let (_, start, event) = worksheet_section(&mut reader, b"dimension", |_| false)?;
    let (Event::Start(tag) | Event::Empty(tag)) = event else {
        return Ok(());
    };
    let reference = sheet_data_reference(xml)?;
    if event_attribute(&tag, b"ref").as_deref() != Some(&reference) {
        let updated = tag_with_attributes(&tag, &[("ref", &reference)])?;
        xml.replace_range(start + 1..start + 1 + tag.len(), &updated);
    }
    Ok(())
}

// Only direct worksheet/sheetData/row/c elements describe saved cells.
pub(crate) fn visit_worksheet_cells(
    xml: &str,
    part: &str,
    mut visit: impl FnMut((usize, usize), &BytesStart<'_>, Option<usize>),
) -> Result<(), String> {
    let mut reader = NsReader::from_str(xml);
    let namespace = worksheet_namespace(&mut reader, part)?;
    let (_, Event::Start(_)) =
        next_worksheet_child(&mut reader, namespace, |name| name == b"sheetData")?
    else {
        return Ok(());
    };
    let mut in_row = false;
    let mut row_number = 0;
    let mut next_column = 0;
    loop {
        let child = if in_row { b"c".as_slice() } else { b"row" };
        let (start, event) = next_worksheet_child(&mut reader, namespace, |name| name == child)?;
        let tag = match &event {
            Event::Start(tag) | Event::Empty(tag) => tag,
            Event::End(_) if in_row => {
                in_row = false;
                continue;
            }
            Event::End(_) => break,
            _ => return Err("incomplete sheet data".to_owned()),
        };
        if !in_row {
            worksheet_row_number(tag, &mut row_number)
                .ok_or_else(|| format!("{part}: invalid row or row outside worksheet bounds"))?;
            next_column = 0;
            in_row = matches!(event, Event::Start(_));
            continue;
        }
        // A styled blank may omit r and follow the preceding cell in the row.
        let address = event_attribute(tag, b"r");
        let position = match &address {
            Some(address) => Some(cell_position(address).map_err(|error| error.to_string())?),
            None if matches!(event, Event::Empty(_)) => {
                if next_column >= ruxcel_domain::limits::MAX_COLUMNS {
                    return Err(format!("{part}: column outside worksheet bounds"));
                }
                Some((row_number - 1, next_column))
            }
            None => None,
        };
        if let Some((row, column)) = position {
            next_column = column + 1;
            let implicit = address
                .is_none()
                .then(|| start + 1 + tag.name().as_ref().len());
            visit((row, column), tag, implicit);
        }
        if matches!(event, Event::Start(_)) {
            skip_xml_element(&mut reader)?;
        }
    }
    Ok(())
}

fn sheet_data_reference(xml: &str) -> Result<String, String> {
    let (mut top, mut left) = (usize::MAX, usize::MAX);
    let (mut bottom, mut right) = (0, 0);
    visit_worksheet_cells(xml, "worksheet", |(row, column), _, _| {
        top = top.min(row);
        left = left.min(column);
        bottom = bottom.max(row);
        right = right.max(column);
    })?;
    if top == usize::MAX {
        return Ok("A1".to_owned());
    }
    let first = cell_reference(top, left);
    if (top, left) == (bottom, right) {
        Ok(first)
    } else {
        Ok(format!("{first}:{}", cell_reference(bottom, right)))
    }
}

pub fn patch_merges(
    xml: &mut String,
    worksheet: usize,
    merges: &[ruxcel_domain::workbook::Merge],
) -> Result<(), String> {
    let mut reader = NsReader::from_str(xml);
    let (prefix, start, event) = worksheet_section(&mut reader, b"mergeCells", |name| {
        matches!(
            name,
            b"phoneticPr" | b"conditionalFormatting" | b"dataValidations" | b"hyperlinks"
        ) || crate::patcher::follows_hyperlinks(name)
    })?;
    let end = match event {
        Event::Start(tag) => {
            reader
                .read_to_end(tag.name())
                .map_err(|error| error.to_string())?;
            xml_offset(reader.buffer_position())
        }
        Event::Empty(_) => xml_offset(reader.buffer_position()),
        _ => start,
    };
    let mut cells = String::new();
    let mut count = 0;
    for merge in merges.iter().filter(|merge| merge.sheet == worksheet) {
        let first = cell_reference(merge.first_row, merge.first_column);
        let last = cell_reference(merge.last_row, merge.last_column);
        cells.push_str(&format!(r#"<{prefix}mergeCell ref="{first}:{last}"/>"#));
        count += 1;
    }
    if count > 0 {
        cells = format!(r#"<{prefix}mergeCells count="{count}">{cells}</{prefix}mergeCells>"#);
    }
    xml.replace_range(start..end, &cells);
    Ok(())
}

pub fn read_merges(
    bytes: &[u8],
    worksheet: usize,
    sheet_part: &str,
) -> Result<Vec<ruxcel_domain::workbook::Merge>, String> {
    let mut archive = ZipArchive::new(Cursor::new(bytes)).map_err(|error| error.to_string())?;
    let mut file = archive
        .by_name(sheet_part)
        .map_err(|error| error.to_string())?;
    let mut xml = String::new();
    file.read_to_string(&mut xml)
        .map_err(|error| error.to_string())?;
    parse_merges(&xml, worksheet)
}

pub fn parse_merges(
    xml: &str,
    worksheet: usize,
) -> Result<Vec<ruxcel_domain::workbook::Merge>, String> {
    let mut reader = NsReader::from_str(xml);
    let mut merges = Vec::new();
    let (_, _, Event::Start(parent)) = worksheet_section(&mut reader, b"mergeCells", |_| false)?
    else {
        return Ok(merges);
    };
    let namespace = spreadsheet_namespace(&reader, &parent);
    loop {
        let (_, event) = next_spreadsheet_tag(&mut reader, |name| name == b"mergeCell")?;
        let tag = match &event {
            Event::Start(tag) | Event::Empty(tag) => tag,
            Event::End(_) => break,
            _ => return Err("incomplete mergeCells".to_owned()),
        };
        let range = event_attribute(tag, b"ref")
            .filter(|_| spreadsheet_namespace(&reader, tag) == namespace)
            .and_then(|range| cell_range(&range).ok());
        if let Some((first_row, first_column, last_row, last_column)) = range {
            merges.push(ruxcel_domain::workbook::Merge {
                sheet: worksheet,
                first_row,
                first_column,
                last_row,
                last_column,
            });
        }
        if matches!(event, Event::Start(_)) {
            reader
                .read_to_end(tag.name())
                .map_err(|error| error.to_string())?;
        }
    }
    Ok(merges)
}

type Layout = (Vec<(usize, f64)>, Vec<(usize, f64)>, Option<(usize, usize)>);

pub fn read_layout(bytes: &[u8], sheet_part: &str) -> Result<Layout, String> {
    parse_layout(&layout_xml(bytes, sheet_part)?)
}

fn layout_xml(bytes: &[u8], sheet_part: &str) -> Result<String, String> {
    let mut archive = ZipArchive::new(Cursor::new(bytes)).map_err(|error| error.to_string())?;
    let mut file = archive
        .by_name(sheet_part)
        .map_err(|error| error.to_string())?;
    let mut xml = String::new();
    file.read_to_string(&mut xml)
        .map_err(|error| error.to_string())?;
    Ok(xml)
}

pub(crate) fn hyperlink_bounds(tag: &BytesStart<'_>, sheet: usize) -> Option<BlockBounds> {
    let reference = event_attribute(tag, b"ref")?;
    let (first_row, first_column, last_row, last_column) = cell_range_or_cell(&reference).ok()?;
    Some(BlockBounds {
        sheet,
        first_row,
        first_column,
        last_row,
        last_column,
    })
}

pub fn read_links(
    bytes: &[u8],
    sheet_part: &str,
    sheet: usize,
) -> Result<Vec<(BlockBounds, String)>, String> {
    let mut archive = ZipArchive::new(Cursor::new(bytes)).map_err(|error| error.to_string())?;
    let parts = RelationshipParts::new(&archive);
    let xml = zip_text(&mut archive, sheet_part)?;
    Ok(
        read_sheet_links(&mut archive, &parts, sheet_part, sheet, &xml)?
            .into_iter()
            .map(|(bounds, link)| (bounds, link.url))
            .collect(),
    )
}

fn read_sheet_links(
    archive: &mut ZipArchive<Cursor<&[u8]>>,
    parts: &RelationshipParts,
    sheet_part: &str,
    sheet: usize,
    xml: &str,
) -> Result<Vec<(BlockBounds, LinkData)>, String> {
    let relationships = zip_text(archive, &parts.for_owner(sheet_part)?).unwrap_or_default();
    let targets = hyperlink_targets(&relationships)?;
    let mut links = Vec::new();
    let mut reader = NsReader::from_str(xml);
    while let Some((tag, id)) = next_worksheet_hyperlink(&mut reader)? {
        let Some(target) = hyperlink_target(&tag, id.as_deref(), &targets, sheet_part)? else {
            continue;
        };
        if let Some(bounds) = hyperlink_bounds(&tag, sheet) {
            links.push((bounds, target));
        }
    }
    Ok(links)
}

fn hyperlink_targets(xml: &str) -> Result<HashMap<String, Option<String>>, String> {
    let mut targets = HashMap::new();
    let mut reader = NsReader::from_str(xml);
    loop {
        let tag = match next_relationship_tag(&mut reader)?.1 {
            Event::Start(tag) | Event::Empty(tag)
                if tag.local_name().as_ref() == b"Relationship" =>
            {
                tag
            }
            Event::Eof => return Ok(targets),
            _ => continue,
        };
        let Some(id) = event_attribute(&tag, b"Id").filter(|id| !id.trim().is_empty()) else {
            continue;
        };
        let target = match event_attribute(&tag, b"Type")
            .as_deref()
            .and_then(office_relationship_name)
        {
            Some("hyperlink") => Some(event_attribute(&tag, b"Target").unwrap_or_default()),
            _ => None,
        };
        // IDs are shared across relationship types. Reject an ambiguous ID only
        // when a hyperlink in the requested area actually refers to it.
        targets
            .entry(id)
            .and_modify(|old| *old = None)
            .or_insert(target);
    }
}

fn hyperlink_target(
    tag: &BytesStart<'_>,
    id: Option<&str>,
    targets: &HashMap<String, Option<String>>,
    sheet_part: &str,
) -> Result<Option<LinkData>, String> {
    let location = event_attribute(tag, b"location");
    let Some(id) = id else {
        // A worksheet location is internal even when it has no leading '#'.
        return Ok(location.map(|url| LinkData {
            url,
            display_text: None,
            internal: true,
        }));
    };
    let url = targets
        .get(id)
        .and_then(Option::as_ref)
        .filter(|url| !url.trim().is_empty())
        .ok_or_else(|| format!("{sheet_part}: invalid hyperlink relationship {id}"))?;
    let mut target = LinkData {
        url: url.clone(),
        display_text: None,
        internal: false,
    };
    // External links may store their fragment separately or already in Target.
    if let Some(fragment) = location.filter(|s| !s.is_empty()) {
        match target.url.split_once('#') {
            Some((_, "")) => {}
            Some(_) => return Ok(Some(target)),
            None => target.url.push('#'),
        }
        target
            .url
            .push_str(fragment.strip_prefix('#').unwrap_or(&fragment));
    }
    Ok(Some(target))
}

fn worksheet_link(mut target: LinkData, text: Option<&str>) -> LinkData {
    target.display_text = text.filter(|&text| text != target.url).map(str::to_owned);
    target
}

fn link_cell(target: LinkData, value: Option<&CellValue>) -> CellValue {
    let text = match value {
        Some(CellValue::Text(text)) => Some(text.as_str()),
        _ => None,
    };
    CellValue::Link(worksheet_link(target, text))
}

fn hyperlink_element(name: &[u8]) -> bool {
    matches!(name, b"worksheet" | b"hyperlinks" | b"hyperlink")
}

pub(crate) fn next_worksheet_hyperlink<'a>(
    reader: &mut NsReader<&'a [u8]>,
) -> Result<Option<(BytesStart<'a>, Option<String>)>, String> {
    loop {
        let (_, event) = next_spreadsheet_tag(reader, hyperlink_element)?;
        let tag = match event {
            Event::Start(tag) | Event::Empty(tag) if tag.local_name().as_ref() == b"hyperlink" => {
                tag
            }
            Event::Eof => return Ok(None),
            _ => continue,
        };
        let id = relationship_id(reader, &tag)?;
        return Ok(Some((tag, id)));
    }
}

fn relationship_id<R: std::io::BufRead>(
    reader: &NsReader<R>,
    tag: &BytesStart<'_>,
) -> Result<Option<String>, String> {
    for attribute in tag.attributes() {
        let attribute = attribute.map_err(|error| error.to_string())?;
        let (namespace, name) = reader.resolve_attribute(attribute.key);
        let relationship = match namespace {
            ResolveResult::Bound(uri) => matches!(
                namespace_uri(uri.as_ref()).as_ref(),
                b"http://schemas.openxmlformats.org/officeDocument/2006/relationships"
                    | b"http://purl.oclc.org/ooxml/officeDocument/relationships"
            ),
            ResolveResult::Unknown(_) => attribute.key.as_ref() == b"r:id",
            ResolveResult::Unbound => false,
        };
        if name.as_ref() == b"id" && relationship {
            return attribute
                .decode_and_unescape_value(reader.decoder())
                .map(|value| Some(value.into_owned()))
                .map_err(|error| error.to_string());
        }
    }
    Ok(None)
}

pub(crate) fn column_span(tag: &BytesStart<'_>) -> Option<(usize, usize)> {
    let min = event_attribute(tag, b"min")?.parse::<usize>().ok()?;
    let max = event_attribute(tag, b"max")?.parse::<usize>().ok()?;
    (min > 0 && min <= max && max <= ruxcel_domain::limits::MAX_COLUMNS).then_some((min, max))
}

pub(crate) fn parse_column_widths(xml: &str) -> Vec<(usize, f64)> {
    let mut columns = Vec::new();
    let mut reader = NsReader::from_str(xml);
    while let Ok((_, event)) = next_spreadsheet_tag(&mut reader, |name| {
        matches!(name, b"worksheet" | b"cols" | b"col" | b"sheetData")
    }) {
        let tag = match event {
            Event::Start(tag) | Event::Empty(tag) if tag.local_name().as_ref() == b"col" => tag,
            Event::Start(tag) | Event::Empty(tag) if tag.local_name().as_ref() == b"sheetData" => {
                break
            }
            Event::End(tag) if tag.local_name().as_ref() == b"cols" => break,
            Event::Eof => break,
            _ => continue,
        };
        let (Some((min, max)), Some(width)) = (
            column_span(&tag),
            event_attribute(&tag, b"width").and_then(|value| value.parse::<f64>().ok()),
        ) else {
            continue;
        };
        columns.extend((min..=max).map(|column| (column - 1, width)));
    }
    columns
}

// A missing r follows the preceding row, starting at 1 even when no cells exist.
pub(crate) fn worksheet_row_number(tag: &BytesStart<'_>, previous: &mut usize) -> Option<usize> {
    let row = match event_attribute(tag, b"r") {
        Some(value) => value.parse::<usize>().ok()?,
        None => previous.checked_add(1)?,
    };
    if !(1..=ruxcel_domain::limits::MAX_ROWS).contains(&row) {
        return None;
    }
    *previous = row;
    Some(row)
}

pub(crate) fn row_height(tag: &BytesStart<'_>) -> Option<f64> {
    event_attribute(tag, b"ht")?.trim().parse().ok()
}

pub fn parse_layout(xml: &str) -> Result<Layout, String> {
    parse_layout_rows(xml, |_| {})
}

pub(crate) fn has_row_attributes(tag: &BytesStart<'_>) -> bool {
    tag.attributes().flatten().any(|attr| {
        ROW_ATTRIBUTES
            .iter()
            .any(|key| key.as_bytes() == attr.key.as_ref())
    })
}

fn parse_layout_rows(xml: &str, mut formatted_row: impl FnMut(usize)) -> Result<Layout, String> {
    let columns = parse_column_widths(xml);
    let mut rows = Vec::new();
    let mut previous = 0;
    let mut reader = NsReader::from_str(xml);
    let Ok(namespace) = worksheet_namespace(&mut reader, "worksheet") else {
        return Ok((columns, rows, None));
    };
    while let Ok((_, event)) = next_worksheet_tag(&mut reader, namespace) {
        let tag = match event {
            Event::Start(tag) | Event::Empty(tag) if tag.local_name().as_ref() == b"row" => tag,
            Event::Eof => break,
            _ => continue,
        };
        let Some(row) = worksheet_row_number(&tag, &mut previous) else {
            continue;
        };
        if has_row_attributes(&tag) {
            formatted_row(row - 1);
            if let Some(height) = row_height(&tag) {
                rows.push((row - 1, height));
            }
        }
    }
    Ok((columns, rows, read_frozen_panes(xml)?))
}

fn read_frozen_panes(xml: &str) -> Result<Option<(usize, usize)>, String> {
    let mut reader = NsReader::from_str(xml);
    let view = primary_sheet_view(&mut reader)?;
    if view.empty || view.tag.local_name().as_ref() != b"sheetView" {
        return Ok(None);
    }
    match next_spreadsheet_tag(&mut reader, |name| name == b"pane")?.1 {
        Event::Start(tag) | Event::Empty(tag) => frozen_pane_counts(&tag),
        _ => Ok(None),
    }
}

// For a missing view, keep the parent and insertion point for the patcher.
pub(crate) struct SheetViewLocation<'a> {
    pub tag: BytesStart<'a>,
    pub offset: usize,
    pub empty: bool,
}

pub(crate) fn primary_sheet_view<'a>(
    reader: &mut NsReader<&'a [u8]>,
) -> Result<SheetViewLocation<'a>, String> {
    let mut parent = None;
    loop {
        let (start, event) = next_spreadsheet_tag(reader, |name| {
            matches!(
                name,
                b"worksheet"
                    | b"sheetViews"
                    | b"sheetView"
                    | b"sheetFormatPr"
                    | b"cols"
                    | b"sheetData"
            )
        })?;
        let empty = matches!(event, Event::Empty(_));
        let tag = match event {
            Event::Start(tag) | Event::Empty(tag) => tag,
            Event::End(tag) if tag.local_name().as_ref() == b"sheetViews" => break,
            Event::Eof => break,
            _ => continue,
        };
        let location = SheetViewLocation {
            tag,
            offset: xml_offset(reader.buffer_position()),
            empty,
        };
        match location.tag.local_name().as_ref() {
            b"worksheet" | b"sheetViews" => {
                parent = Some(location);
                if empty {
                    break;
                }
            }
            b"sheetView" => {
                // Use the primary workbook window even when a secondary one appears first.
                if event_attribute(&location.tag, b"workbookViewId")
                    .and_then(|id| id.trim().parse::<u32>().ok())
                    == Some(0)
                {
                    return Ok(location);
                }
                if !empty {
                    reader
                        .read_to_end(location.tag.name())
                        .map_err(|error| error.to_string())?;
                }
            }
            _ => {
                // CT_Worksheet puts sheetViews before sheetFormatPr, cols and sheetData.
                if let Some(parent) = &mut parent {
                    parent.offset = start;
                }
                break;
            }
        }
    }
    parent.ok_or_else(|| "missing worksheet".to_owned())
}

pub(crate) fn frozen_pane_counts(tag: &BytesStart<'_>) -> Result<Option<(usize, usize)>, String> {
    // A split window uses distances, not frozen row and column counts.
    if !matches!(
        event_attribute(tag, b"state").as_deref(),
        Some("frozen" | "frozenSplit")
    ) {
        return Ok(None);
    }
    let split = |name: &str, limit: usize| -> Result<usize, String> {
        let Some(value) = event_attribute(tag, name.as_bytes()) else {
            // OOXML defaults the omitted axis to zero.
            return Ok(0);
        };
        let invalid = || format!("invalid frozen pane {name}: {value}");
        let count = value.trim().parse::<f64>().map_err(|_| invalid())?;
        let bound = u32::try_from(limit).map_err(|_| invalid())?;
        if !(0.0..f64::from(bound)).contains(&count) || count.fract() != 0.0 {
            return Err(invalid());
        }
        #[expect(
            clippy::cast_possible_truncation,
            clippy::cast_sign_loss,
            reason = "validated whole, nonnegative count below the Excel axis limit"
        )]
        let cells = count as usize;
        Ok(cells)
    };
    Ok(Some((
        split("ySplit", ruxcel_domain::limits::MAX_ROWS)?,
        split("xSplit", ruxcel_domain::limits::MAX_COLUMNS)?,
    )))
}

pub(crate) fn worksheet_namespace(
    reader: &mut NsReader<&[u8]>,
    part: &str,
) -> Result<Option<&'static [u8]>, String> {
    loop {
        let event = reader.read_event().map_err(|error| error.to_string())?;
        if worksheet_root(reader, &event, part)? {
            if let Event::Start(tag) | Event::Empty(tag) = event {
                return Ok(spreadsheet_namespace(reader, &tag));
            }
        }
    }
}

// Strict, Transitional and unqualified worksheets are accepted individually.
// In one worksheet only the root namespace identifies its rows and cells.
pub(crate) fn next_worksheet_child<'a>(
    reader: &mut NsReader<&'a [u8]>,
    namespace: Option<&[u8]>,
    include: impl Fn(&[u8]) -> bool,
) -> Result<(usize, Event<'a>), String> {
    loop {
        let (start, event) = next_spreadsheet_tag(reader, &include)?;
        match &event {
            Event::Start(tag) | Event::Empty(tag)
                if spreadsheet_namespace(reader, tag) != namespace =>
            {
                if matches!(event, Event::Start(_)) {
                    skip_xml_element(reader)?;
                }
            }
            _ => return Ok((start, event)),
        }
    }
}

pub(crate) fn next_worksheet_tag<'a>(
    reader: &mut NsReader<&'a [u8]>,
    namespace: Option<&[u8]>,
) -> Result<(usize, Event<'a>), String> {
    next_worksheet_child(reader, namespace, |name| {
        matches!(
            name,
            b"sheetData" | b"row" | b"c" | b"hyperlinks" | b"hyperlink"
        )
    })
}

pub(crate) const MAIN_NS: &str = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
pub(crate) const STRICT_MAIN_NS: &str = "http://purl.oclc.org/ooxml/spreadsheetml/main";
const SPREADSHEET_NAMESPACES: &[&[u8]] = &[MAIN_NS.as_bytes(), STRICT_MAIN_NS.as_bytes()];

pub(crate) fn next_spreadsheet_tag<'a>(
    reader: &mut NsReader<&'a [u8]>,
    include: impl Fn(&[u8]) -> bool,
) -> Result<(usize, Event<'a>), String> {
    next_xml_tag(reader, SPREADSHEET_NAMESPACES, include)
}

const RELATIONSHIP_NAMESPACES: &[&[u8]] =
    &[b"http://schemas.openxmlformats.org/package/2006/relationships"];

pub(crate) fn next_relationship_tag<'a>(
    reader: &mut NsReader<&'a [u8]>,
) -> Result<(usize, Event<'a>), String> {
    next_xml_tag(reader, RELATIONSHIP_NAMESPACES, |name| {
        matches!(name, b"Relationships" | b"Relationship")
    })
}

pub(crate) fn next_content_type_tag<'a>(
    reader: &mut NsReader<&'a [u8]>,
) -> Result<(usize, Event<'a>), String> {
    next_xml_tag(
        reader,
        &[b"http://schemas.openxmlformats.org/package/2006/content-types"],
        |name| matches!(name, b"Types" | b"Default" | b"Override"),
    )
}

// NsReader returns the raw xmlns value. Character references affect URI
// equality, but the original declaration must survive an edit unchanged.
pub(crate) fn namespace_uri(uri: &[u8]) -> Cow<'_, [u8]> {
    if uri.contains(&b'&') {
        return Cow::Owned(xml_unescape(&String::from_utf8_lossy(uri)).into_bytes());
    }
    Cow::Borrowed(uri)
}

fn matches_namespace<R: std::io::BufRead>(
    reader: &NsReader<R>,
    tag: &BytesStart<'_>,
    namespaces: &[&[u8]],
) -> bool {
    match reader.resolve_element(tag.name()).0 {
        ResolveResult::Bound(uri) => namespaces.contains(&namespace_uri(uri.as_ref()).as_ref()),
        ResolveResult::Unbound => true,
        ResolveResult::Unknown(_) => false,
    }
}

// Return the inner byte range and consume the matching End through NsReader so
// local declarations expire before the next sibling. read_to_end bypasses its namespace stack.
pub(crate) fn skip_xml_element(
    reader: &mut NsReader<&[u8]>,
) -> Result<std::ops::Range<usize>, String> {
    let start = xml_offset(reader.buffer_position());
    let mut depth = 0usize;
    loop {
        let end = xml_offset(reader.buffer_position());
        match reader.read_event().map_err(|error| error.to_string())? {
            Event::Start(_) => depth += 1,
            Event::End(_) if depth == 0 => return Ok(start..end),
            Event::End(_) => depth -= 1,
            Event::Eof => return Err("incomplete XML element".to_owned()),
            _ => {}
        }
    }
}

fn next_xml_tag<'a>(
    reader: &mut NsReader<&'a [u8]>,
    namespaces: &[&[u8]],
    include: impl Fn(&[u8]) -> bool,
) -> Result<(usize, Event<'a>), String> {
    loop {
        let start = xml_offset(reader.buffer_position());
        let event = reader.read_event().map_err(|error| error.to_string())?;
        match &event {
            Event::Start(tag) | Event::Empty(tag) => {
                if matches_namespace(reader, tag, namespaces) && include(tag.local_name().as_ref())
                {
                    return Ok((start, event));
                }
                if matches!(event, Event::Start(_)) {
                    skip_xml_element(reader)?;
                }
            }
            Event::End(_) | Event::Eof => return Ok((start, event)),
            _ => {}
        }
    }
}

fn read_formula_groups(
    bytes: &[u8],
    parts: &[String],
    worksheets: &[String],
) -> Result<Vec<FormulaGroup>, String> {
    let mut archive = ZipArchive::new(Cursor::new(bytes)).map_err(|error| error.to_string())?;
    let mut groups = Vec::new();
    for (sheet, part) in parts.iter().enumerate() {
        let xml = zip_text(&mut archive, part)?;
        read_sheet_formulas(&xml, sheet, worksheets, FormulaTarget::Groups(&mut groups))?;
    }
    Ok(groups)
}

enum FormulaTarget<'a> {
    Expressions(&'a mut HashMap<(usize, usize, usize), CellValue>),
    Groups(&'a mut Vec<FormulaGroup>),
}

// Only direct cell children hold formulas and cached values. Inline strings use
// is/t or is/r/t. Extensions and phonetic runs can have unrelated f and t tags.
#[derive(Default)]
struct SheetDataPath {
    depth: usize,
    matched: usize,
    namespace: Option<&'static [u8]>,
}

impl SheetDataPath {
    // Calamine recognizes these local names even within unrelated extensions.
    // Only the worksheet/sheetData/row/c path contributes cell values.
    fn skip_element<R: std::io::BufRead>(
        &mut self,
        reader: &NsReader<R>,
        tag: &BytesStart<'_>,
        shared_string: bool,
    ) -> bool {
        match (self.matched, self.depth, tag.local_name().as_ref()) {
            (0, 0, b"worksheet") => {
                self.namespace = spreadsheet_namespace(reader, tag);
                false
            }
            (4, 4, b"is") if shared_string => true,
            (1, 1, b"sheetData") | (2, 2, b"row") | (3, 3, b"c") | (4, 4, b"v" | b"f" | b"is") => {
                !matches_namespace(reader, tag, SPREADSHEET_NAMESPACES)
                    || spreadsheet_namespace(reader, tag) != self.namespace
            }
            (_, _, b"sheetData") | (2, 2, _) | (3, 3, _) | (4, 4, _) => true,
            _ => false,
        }
    }

    fn includes(&mut self, event: &Event<'_>) -> bool {
        const PATH: [&[u8]; 6] = [b"worksheet", b"sheetData", b"row", b"c", b"is", b"r"];
        match event {
            Event::Start(tag) => {
                if self.depth == self.matched
                    && PATH
                        .get(self.depth)
                        .is_some_and(|&name| tag.local_name().as_ref() == name)
                {
                    self.matched += 1;
                }
                self.depth += 1;
                self.includes_tag(tag.local_name().as_ref())
            }
            Event::End(tag) => {
                let included = self.includes_tag(tag.local_name().as_ref());
                self.depth = self.depth.saturating_sub(1);
                self.matched = self.matched.min(self.depth);
                included
            }
            Event::Empty(tag) => {
                self.matched == self.depth
                    && (self.depth == 4 || (self.depth == 3 && tag.local_name().as_ref() == b"c"))
            }
            Event::Eof => true,
            _ => self.matched >= 4 && self.depth == self.matched + 1,
        }
    }

    fn includes_tag(&self, name: &[u8]) -> bool {
        match (self.matched, self.depth) {
            (3, 3) | (4, 4) => true,
            (4, 5) => matches!(name, b"f" | b"v"),
            (5, 6) | (6, 7) => name == b"t",
            _ => false,
        }
    }
}

fn read_sheet_formulas(
    xml: &str,
    sheet: usize,
    worksheets: &[String],
    mut target: FormulaTarget<'_>,
) -> Result<(), String> {
    let name = &worksheets[sheet];
    let mut shared = HashMap::new();
    let mut reader = NsReader::from_str(xml);
    let mut cell = None;
    let mut formula = None;
    let mut path = SheetDataPath::default();
    let mut record = |cell: &FormulaXmlCell, formula| {
        record_formula(sheet, cell, formula, &mut target, &mut shared)
            .map_err(|error| format!("{name}!{}: {error}", cell_reference(cell.row, cell.column)))
    };
    loop {
        let event = reader.read_event().map_err(|error| error.to_string())?;
        // Lazy formula groups come from the original XML, before Calamine normalization.
        if let Event::Start(tag) | Event::Empty(tag) = &event {
            if path.skip_element(&reader, tag, false) {
                if matches!(event, Event::Start(_)) {
                    skip_xml_element(&mut reader)?;
                }
                continue;
            }
        }
        if !path.includes(&event) {
            continue;
        }
        match event {
            Event::Start(event) if xml_name(event.name().as_ref(), b"c") => {
                let reference = event_attribute(&event, b"r")
                    .ok_or_else(|| "formula group: cell has no reference".to_owned())?;
                let (row, column) = cell_position(&reference).map_err(|error| error.to_string())?;
                cell = Some(FormulaXmlCell {
                    row,
                    column,
                    dynamic: event_attribute(&event, b"cm").as_deref() == Some("1"),
                });
            }
            Event::Start(event) if xml_name(event.name().as_ref(), b"f") => {
                if cell.is_none() {
                    return Err("formula group: formula is outside a cell".to_owned());
                }
                formula = Some(formula_xml(&event));
            }
            Event::Empty(event) if xml_name(event.name().as_ref(), b"f") => {
                let cell = cell
                    .as_ref()
                    .ok_or_else(|| "formula group: formula is outside a cell".to_owned())?;
                record(cell, formula_xml(&event))?;
            }
            Event::Text(event) => {
                let Some(formula) = &mut formula else {
                    continue;
                };
                formula
                    .expression
                    .push_str(&xml_unescape(&String::from_utf8_lossy(event.as_ref())));
            }
            Event::CData(event) => {
                let Some(formula) = &mut formula else {
                    continue;
                };
                formula
                    .expression
                    .push_str(&String::from_utf8_lossy(event.as_ref()));
            }
            Event::End(event) if xml_name(event.name().as_ref(), b"f") => {
                let formula = formula
                    .take()
                    .ok_or_else(|| "formula group: formula end without start".to_owned())?;
                let cell = cell
                    .as_ref()
                    .ok_or_else(|| "formula group: formula is outside a cell".to_owned())?;
                record(cell, formula)?;
            }
            Event::End(event) if xml_name(event.name().as_ref(), b"c") => cell = None,
            Event::Eof => {
                if cell.is_some() || formula.is_some() {
                    return Err("formula group: unterminated cell".to_owned());
                }
                break;
            }
            _ => {}
        }
    }
    for group in shared.into_values() {
        match &mut target {
            FormulaTarget::Expressions(values) => {
                for &(row, column) in &group.members {
                    let expression =
                        group
                            .expression_at((row, column), worksheets)
                            .map_err(|error| {
                                format!("{name}!{}: {error}", cell_reference(row, column))
                            })?;
                    values.insert((sheet, row, column), CellValue::Formula(expression));
                }
            }
            FormulaTarget::Groups(groups) => {
                let (first_row, first_column, last_row, last_column) = group.bounds;
                groups.push(FormulaGroup {
                    sheet,
                    first_row,
                    first_column,
                    last_row,
                    last_column,
                    anchor: group.anchor,
                    kind: FormulaGroupKind::Shared(group.members),
                });
            }
        }
    }
    Ok(())
}

fn formula_expression(mut expression: String) -> String {
    if !expression.starts_with('=') {
        expression.insert(0, '=');
    }
    expression
}

fn xml_boolean(text: &str) -> Result<Option<bool>, &'static str> {
    let text = text.trim_matches([' ', '\t', '\r', '\n']);
    if text.is_empty() {
        Ok(None)
    } else if text == "0" || text.eq_ignore_ascii_case("false") {
        Ok(Some(false))
    } else if text == "1" || text.eq_ignore_ascii_case("true") {
        Ok(Some(true))
    } else {
        Err("invalid boolean value")
    }
}

// Calamine infers numbers for t="str" and treats every t="b" except 0 as true.
// Recover these values from the same XML pass that reads formula caches.
#[derive(Default)]
struct FormulaPresence {
    any: bool,
    shared: bool,
}

fn read_source_values(
    xml: &str,
    sheet: usize,
    name: &str,
    values: &mut HashMap<Position, CellValue>,
    caches: &mut HashMap<Position, CachedValue>,
    mut record_unmapped: impl FnMut(Position),
) -> Result<FormulaPresence, String> {
    let mut formulas = FormulaPresence::default();
    let mut reader = XmlReader::from_str(xml);
    reader.config_mut().trim_text(false);
    let mut cell = None;
    let mut formula = false;
    let mut read_value = false;
    let mut has_value = false;
    let mut in_value = false;
    let mut text = String::new();
    let mut path = SheetDataPath::default();
    loop {
        // The entire XML is already in memory. Borrow even large events outside sheetData.
        let event = reader.read_event().map_err(|error| error.to_string())?;
        if !path.includes(&event) {
            continue;
        }
        match event {
            Event::Empty(event) if xml_name(event.name().as_ref(), b"c") => {
                if let Some((row, column)) =
                    event_attribute(&event, b"r").and_then(|value| cell_position(&value).ok())
                {
                    let position = (sheet, row, column);
                    if !values.contains_key(&position) {
                        record_unmapped(position);
                    }
                }
            }
            Event::Start(event) if xml_name(event.name().as_ref(), b"c") => {
                let reference = event_attribute(&event, b"r")
                    .ok_or_else(|| "formula cache: cell has no reference".to_owned())?;
                let position = cell_position(&reference).map_err(|error| error.to_string())?;
                let kind = event_attribute(&event, b"t");
                read_value = matches!(kind.as_deref(), Some("b" | "str"));
                cell = Some((position, kind));
                formula = false;
                has_value = false;
                in_value = false;
                text.clear();
            }
            Event::Start(event) | Event::Empty(event) if xml_name(event.name().as_ref(), b"f") => {
                formula = true;
                read_value = true;
                formulas.any = true;
                formulas.shared |= event_attribute(&event, b"t").as_deref() == Some("shared");
            }
            Event::Start(event) if read_value && xml_name(event.name().as_ref(), b"v") => {
                has_value = true;
                in_value = true;
            }
            Event::Empty(event) if read_value && xml_name(event.name().as_ref(), b"v") => {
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
                let ((row, column), kind) = cell
                    .take()
                    .ok_or_else(|| format!("{name}: cell end without start"))?;
                let position = (sheet, row, column);
                let boolean = || {
                    xml_boolean(&text)
                        .map_err(|error| format!("{name}!{}: {error}", cell_reference(row, column)))
                };
                if formula && has_value {
                    let value = match kind.as_deref() {
                        Some("str") | Some("inlineStr") => CachedValue::Text(decode_xstring(&text)),
                        Some("b") => match boolean()? {
                            Some(flag) => CachedValue::Boolean(flag),
                            None => CachedValue::Text(String::new()),
                        },
                        Some("e") => CachedValue::Error(
                            excel_error_from_code(&text)
                                .ok_or_else(|| "formula cache: invalid error".to_owned())?,
                        ),
                        _ if text.is_empty() => CachedValue::Text(text.clone()),
                        _ => CachedValue::Number(
                            text.parse::<f64>()
                                .map_err(|_| "formula cache: invalid number".to_owned())?,
                        ),
                    };
                    caches.insert(position, value);
                } else if !formula && read_value {
                    let value = match kind.as_deref() {
                        Some("str") if has_value => Some(CellValue::Text(decode_xstring(&text))),
                        Some("b") => boolean()?.map(CellValue::Boolean),
                        _ => None,
                    };
                    if let Some(value) = value {
                        values.insert(position, value);
                    } else {
                        values.remove(&position);
                    }
                }
                if !values.contains_key(&position) {
                    record_unmapped(position);
                }
            }
            Event::Eof => break,
            _ => {}
        }
    }
    Ok(formulas)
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

pub fn zip_text<R: Read + std::io::Seek>(
    archive: &mut ZipArchive<R>,
    name: &str,
) -> Result<String, String> {
    let mut file = archive.by_name(name).map_err(|error| error.to_string())?;
    let mut bytes = Vec::new();
    file.read_to_end(&mut bytes)
        .map_err(|error| error.to_string())?;
    String::from_utf8(bytes).map_err(|error| error.to_string())
}

fn formula_xml(event: &BytesStart<'_>) -> FormulaXml {
    FormulaXml {
        kind: event_attribute(event, b"t").unwrap_or_default(),
        range: event_attribute(event, b"ref"),
        shared_index: event_attribute(event, b"si")
            .and_then(|index| index.parse::<u32>().ok())
            .map(|index| index as usize),
        expression: String::new(),
    }
}

fn record_formula(
    sheet: usize,
    cell: &FormulaXmlCell,
    mut formula: FormulaXml,
    target: &mut FormulaTarget<'_>,
    shared: &mut HashMap<usize, SharedFormulaXml>,
) -> Result<(), String> {
    if formula.kind == "shared" {
        let position = (cell.row, cell.column);
        shared_formula(shared, position, &mut formula)?
            .members
            .push(position);
        return Ok(());
    }
    let groups = match target {
        FormulaTarget::Expressions(values) => {
            if !formula.expression.is_empty() {
                values.insert(
                    (sheet, cell.row, cell.column),
                    CellValue::Formula(formula_expression(formula.expression)),
                );
            }
            return Ok(());
        }
        FormulaTarget::Groups(groups) => groups,
    };
    if formula.kind != "array" {
        return Ok(());
    }
    let range = formula
        .range
        .ok_or_else(|| "formula group: array formula has no range".to_owned())?;
    let (first_row, first_column, last_row, last_column) =
        cell_range_or_cell(&range).map_err(|error| error.to_string())?;
    if (first_row, first_column) != (cell.row, cell.column) {
        return Err("formula group: array formula anchor is not the first cell".to_owned());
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

pub(crate) fn event_attribute(event: &BytesStart<'_>, name: &[u8]) -> Option<String> {
    event
        .attributes()
        .filter_map(Result::ok)
        .find(|attribute| attribute.key.as_ref() == name)
        .map(|attribute| xml_unescape(&String::from_utf8_lossy(attribute.value.as_ref())))
}

fn xml_name(name: &[u8], expected: &[u8]) -> bool {
    name.rsplit(|byte| *byte == b':').next() == Some(expected)
}

pub fn validate_load_limits(
    bytes: &[u8],
    max_compressed_bytes: u64,
    max_uncompressed_bytes: u64,
    max_compression_ratio: u64,
    max_xml_depth: usize,
) -> Result<(), String> {
    if bytes.len() as u64 > max_compressed_bytes {
        return Err("XLSX exceeds compressed size limit".to_owned());
    }
    let mut archive =
        ZipArchive::new(Cursor::new(bytes)).map_err(|error| format!("invalid XLSX: {error}"))?;
    let budget = ZipBudget::check(&mut archive, max_uncompressed_bytes, max_compression_ratio)?;
    for index in 0..archive.len() {
        let file = archive
            .by_index(index)
            .map_err(|error| format!("invalid XLSX: {error}"))?;
        let mut reader = budget.reader(file, ZipSource::Bytes(bytes))?;
        std::io::copy(&mut reader, &mut std::io::sink()).map_err(|error| error.to_string())?;
    }
    // Validate the parts used to resolve content types and relationships first.
    let mut other_parts = Vec::new();
    let mut related = HashSet::new();
    for index in 0..archive.len() {
        let file = archive
            .by_index(index)
            .map_err(|error| format!("invalid XLSX: {error}"))?;
        let name = file.name().to_ascii_lowercase();
        if name == "_rels/.rels" {
            validate_package_relationship_depth(file, max_xml_depth, &mut related)?;
        } else if name.ends_with(".rels")
            && part_directory(&name).rsplit('/').next() == Some("_rels")
        {
            // Use the entry as stored. Targets are relative to the owning part's directory.
            let base = part_directory(part_directory(&name));
            validate_xml_depth(file, max_xml_depth, Some((base, &mut related)))?;
        } else if matches!(
            name.as_str(),
            "[content_types].xml"
                | "xl/workbook.xml"
                | "xl/theme/theme1.xml"
                | "xl/styles.xml"
                | "xl/sharedstrings.xml"
        ) {
            validate_xml_depth(file, max_xml_depth, None)?;
        } else if !file.is_dir() {
            other_parts.push(file.name().to_owned());
        }
    }
    // Resolve unusual names only after checking the workbook and its relationships.
    if !other_parts.is_empty() {
        let invalid = |error: String| format!("invalid XLSX: {error}");
        let workbook = zip_text(&mut archive, "xl/workbook.xml").map_err(invalid)?;
        let sheets = workbook_sheets(&mut archive, &workbook).map_err(invalid)?;
        let types = zip_text(&mut archive, "[Content_Types].xml").map_err(invalid)?;
        related.extend(
            sheets
                .parts
                .into_iter()
                .chain(sheets.styles_part)
                .map(|name| name.to_ascii_lowercase()),
        );
        for part in additional_xml_parts(&types, other_parts, &related).map_err(invalid)? {
            let file = archive
                .by_name(&part)
                .map_err(|error| invalid(error.to_string()))?;
            validate_xml_depth(file, max_xml_depth, None)?;
        }
    }
    Ok(())
}

fn internal_target(tag: &BytesStart<'_>) -> Option<String> {
    if matches!(
        event_attribute(tag, b"TargetMode").as_deref(),
        None | Some("Internal")
    ) {
        event_attribute(tag, b"Target")
    } else {
        None
    }
}

// Check the targets of known XML relationships even if their MIME type is wrong.
fn related_xml_target(tag: &BytesStart<'_>) -> Option<String> {
    let kind = event_attribute(tag, b"Type")?;
    if kind.trim()
        == "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties"
    {
        return internal_target(tag);
    }
    match office_relationship_name(&kind)? {
        "worksheet"
        | "styles"
        | "sharedStrings"
        | "sheetMetadata"
        | "extended-properties"
        | "theme"
        | "table"
        | "drawing"
        | "vmlDrawing"
        | "pivotTable"
        | "pivotCacheDefinition"
        | "pivotCacheRecords"
        | "comments"
        | "chartsheet"
        | "externalLink"
        | "connections"
        | "calcChain" => internal_target(tag),
        _ => None,
    }
}

pub(crate) fn office_relationship_name(kind: &str) -> Option<&str> {
    let (namespace, name) = kind.trim().rsplit_once('/')?;
    match namespace {
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        | "http://purl.oclc.org/ooxml/officeDocument/relationships" => Some(name),
        _ => None,
    }
}

fn additional_xml_parts(
    xml: &str,
    mut parts: Vec<String>,
    related: &HashSet<String>,
) -> Result<Vec<String>, String> {
    let mut defaults = HashMap::new();
    let mut overrides = HashMap::new();
    let mut reader = NsReader::from_str(xml);
    loop {
        let tag = match next_content_type_tag(&mut reader)?.1 {
            Event::Start(tag) | Event::Empty(tag) => tag,
            Event::Eof => break,
            _ => continue,
        };
        let (entries, key) = match tag.local_name().as_ref() {
            b"Default" => (&mut defaults, event_attribute(&tag, b"Extension")),
            b"Override" => (
                &mut overrides,
                event_attribute(&tag, b"PartName").map(|name| normalize_part("", &name)),
            ),
            _ => continue,
        };
        let Some(key) = key else { continue };
        let is_xml = event_attribute(&tag, b"ContentType").map(|mime| {
            let mime = mime
                .split(';')
                .next()
                .unwrap_or_default()
                .trim()
                .to_ascii_lowercase();
            mime.ends_with("+xml")
                || matches!(
                    mime.as_str(),
                    "application/xml"
                        | "text/xml"
                        | "application/vnd.openxmlformats-officedocument.vmldrawing"
                )
        });
        if entries.insert(key.to_ascii_lowercase(), is_xml).is_some() {
            return Err(format!("duplicate content type: {key}"));
        }
    }
    parts.retain(|name| {
        let name = name.to_ascii_lowercase();
        if related.contains(&name) {
            return true;
        }
        let ext = name
            .rsplit('/')
            .next()
            .and_then(|base| base.rsplit_once('.'))
            .map(|(_, ext)| ext);
        overrides
            .get(&name)
            .or_else(|| ext.and_then(|key| defaults.get(key)))
            .copied()
            .flatten()
            .unwrap_or(matches!(ext, Some("xml" | "vml" | "rels")))
    });
    Ok(parts)
}

fn validate_package_relationship_depth(
    mut source: impl Read,
    limit: usize,
    related: &mut HashSet<String>,
) -> Result<(), String> {
    let invalid = |error| format!("invalid XLSX: {error}");
    let mut bytes = Vec::new();
    source
        .by_ref()
        .take(2)
        .read_to_end(&mut bytes)
        .map_err(invalid)?;
    if !matches!(bytes.as_slice(), [0xff, 0xfe] | [0xfe, 0xff]) {
        return validate_xml_depth(bytes.as_slice().chain(source), limit, Some(("", related)));
    }
    // Only the unchanged package relationships support UTF-16. Keep their original bytes.
    source.read_to_end(&mut bytes).map_err(invalid)?;
    let xml =
        relationship_xml_for_check(&bytes).map_err(|error| format!("invalid XML: {error}"))?;
    validate_xml_depth(xml.as_bytes(), limit, Some(("", related)))
}

fn validate_xml_depth(
    source: impl Read,
    limit: usize,
    mut relationships: Option<(&str, &mut HashSet<String>)>,
) -> Result<(), String> {
    let mut reader = NsReader::from_reader(BufReader::new(source));
    let mut depth = 0_usize;
    let mut relationship_root = false;
    let mut buffer = Vec::new();
    loop {
        let event = reader
            .read_event_into(&mut buffer)
            .map_err(|error| format!("invalid XML: {error}"))?;
        match &event {
            Event::Start(tag) | Event::Empty(tag) => {
                if depth >= limit {
                    return Err("XML exceeds nesting depth limit".to_owned());
                }
                if let Some((base, parts)) = relationships.as_mut() {
                    if depth == 0 {
                        relationship_root = tag.local_name().as_ref() == b"Relationships"
                            && matches_namespace(&reader, tag, RELATIONSHIP_NAMESPACES);
                    } else if depth == 1
                        && relationship_root
                        && tag.local_name().as_ref() == b"Relationship"
                        && matches_namespace(&reader, tag, RELATIONSHIP_NAMESPACES)
                    {
                        if let Some(target) = related_xml_target(tag) {
                            parts.insert(normalize_part(base, &target).to_ascii_lowercase());
                        }
                    }
                }
                depth += usize::from(matches!(event, Event::Start(_)));
            }
            Event::End(_) => depth = depth.saturating_sub(1),
            Event::Eof => return Ok(()),
            _ => {}
        }
        buffer.clear();
    }
}

pub fn worksheet_part_paths(bytes: &[u8], worksheets: &[String]) -> Result<Vec<String>, String> {
    let mut archive = ZipArchive::new(Cursor::new(bytes)).map_err(|error| error.to_string())?;
    let workbook = zip_text(&mut archive, "xl/workbook.xml")?;
    let sheets = workbook_sheets(&mut archive, &workbook)?;
    worksheets
        .iter()
        .map(|worksheet| sheets.part(worksheet))
        .collect()
}

pub fn workbook_date_1904(bytes: &[u8]) -> Result<bool, String> {
    let mut archive = ZipArchive::new(Cursor::new(bytes)).map_err(|error| error.to_string())?;
    let workbook = zip_text(&mut archive, "xl/workbook.xml")?;
    Ok(workbook_sheets(&mut archive, &workbook)?.date_1904)
}

#[derive(Default)]
struct WorkbookSheets {
    names: Vec<String>,
    parts: Vec<String>,
    styles_part: Option<String>,
    shared_strings_part: Option<String>,
    sheet_ids: HashSet<u32>,
    strict: bool,
    date_1904: bool,
    needs_aliases: bool,
}

impl WorkbookSheets {
    fn part(&self, worksheet: &str) -> Result<String, String> {
        self.names
            .iter()
            .position(|name| name == worksheet)
            .map(|index| self.parts[index].clone())
            .ok_or_else(|| format!("scan_batches: worksheet not found: {worksheet}"))
    }
}

enum WorkbookTarget {
    Worksheet(String),
    Styles(String),
    Connections(String),
    Other,
}

fn workbook_target(tag: &BytesStart<'_>) -> Result<WorkbookTarget, String> {
    let target = internal_target(tag);
    let kind = event_attribute(tag, b"Type").ok_or("missing relationship Type")?;
    if kind.trim().is_empty() {
        return Err("empty relationship Type".to_owned());
    }
    match office_relationship_name(&kind) {
        Some("worksheet") => Ok(target.map_or(WorkbookTarget::Other, WorkbookTarget::Worksheet)),
        Some("connections") => {
            Ok(target.map_or(WorkbookTarget::Other, WorkbookTarget::Connections))
        }
        Some("styles") => {
            let target = target
                .filter(|target| valid_part_target("xl", target))
                .ok_or("invalid styles relationship")?;
            Ok(WorkbookTarget::Styles(normalize_part("xl", &target)))
        }
        _ => Ok(WorkbookTarget::Other),
    }
}

fn workbook_targets(
    xml: &str,
    sheets: &mut WorkbookSheets,
) -> Result<HashMap<String, WorkbookTarget>, String> {
    let mut targets = HashMap::new();
    let mut reader = NsReader::from_str(xml);
    let mut depth = 0_usize;
    loop {
        let event = reader.read_event().map_err(|error| error.to_string())?;
        match &event {
            Event::Start(tag) | Event::Empty(tag) => {
                let namespace = matches_namespace(&reader, tag, RELATIONSHIP_NAMESPACES);
                match (depth, tag.local_name().as_ref()) {
                    (0, b"Relationships") if namespace => {}
                    (0, _) => return Err("invalid workbook relationships".to_owned()),
                    (1, b"Relationship") if namespace => {
                        // Calamine compares raw attribute bytes and accepts foreign elements.
                        sheets.needs_aliases |= tag.as_ref().contains(&b'&');
                        let id = event_attribute(tag, b"Id")
                            .filter(|value| !value.trim().is_empty())
                            .ok_or("missing relationship Id")?;
                        if targets.insert(id, workbook_target(tag)?).is_some() {
                            return Err("duplicate relationship Id".to_owned());
                        }
                    }
                    _ => sheets.needs_aliases = true,
                }
                depth += usize::from(matches!(event, Event::Start(_)));
            }
            Event::End(_) => depth = depth.saturating_sub(1),
            Event::Eof => return Ok(targets),
            _ => {}
        }
    }
}

fn valid_part_target(directory: &str, target: &str) -> bool {
    // Relative targets start in the owner's directory, absolute ones at the package root.
    let (path, mut depth) = match target.strip_prefix('/') {
        Some(path) => (path, 0_usize),
        None => (
            target,
            directory.split('/').filter(|part| !part.is_empty()).count(),
        ),
    };
    let mut parts = path.split('/');
    if matches!(parts.next_back(), Some("" | "." | "..")) {
        return false;
    }
    for part in parts {
        match part {
            "" => return false,
            "." => {}
            ".." if depth == 0 => return false,
            ".." => depth -= 1,
            _ => depth += 1,
        }
    }
    true
}

fn workbook_sheets<R: Read + std::io::Seek>(
    archive: &mut ZipArchive<R>,
    xml: &str,
) -> Result<WorkbookSheets, String> {
    let relationships = zip_text(archive, "xl/_rels/workbook.xml.rels")?;
    let content_types = zip_text(archive, "[Content_Types].xml")?;
    parse_workbook_sheets(archive.file_names(), xml, &relationships, &content_types)
}

fn parse_workbook_sheets<'a>(
    file_names: impl Iterator<Item = &'a str>,
    xml: &str,
    relationships: &str,
    content_types: &str,
) -> Result<WorkbookSheets, String> {
    let mut reader = NsReader::from_str(xml);
    let mut sheets = WorkbookSheets::default();
    // Calamine locates ZIP entries case-insensitively. A second spelling
    // would let it read a different part from the one we validated.
    let mut parts = HashSet::new();
    for part in file_names {
        if !parts.insert(part.to_ascii_lowercase()) {
            return Err(format!("duplicate package part: {part}"));
        }
        if part.eq_ignore_ascii_case(SHARED_STRINGS_PART) {
            sheets.shared_strings_part = Some(part.to_owned());
            sheets.needs_aliases |= part != SHARED_STRINGS_PART;
        }
    }
    let targets = workbook_targets(relationships, &mut sheets)?;
    let mut names = HashSet::new();
    let mut parents = Vec::new();
    loop {
        let event = reader.read_event().map_err(|error| error.to_string())?;
        match &event {
            Event::Start(tag) | Event::Empty(tag) => {
                let local = tag.local_name();
                if parents.is_empty() {
                    sheets.strict =
                        spreadsheet_namespace(&reader, tag) == Some(STRICT_MAIN_NS.as_bytes());
                }
                if parents.as_slice() == [true]
                    && local.as_ref() == b"workbookPr"
                    && matches_namespace(&reader, tag, SPREADSHEET_NAMESPACES)
                {
                    sheets.date_1904 = event_attribute(tag, b"date1904").is_some_and(|value| {
                        let value = value.trim();
                        value == "1" || value.eq_ignore_ascii_case("true")
                    });
                }
                let on_path = parents.last().copied().unwrap_or(true)
                    && matches!(
                        (parents.len(), local.as_ref()),
                        (0, b"workbook") | (1, b"sheets") | (2, b"sheet")
                    )
                    && matches_namespace(&reader, tag, SPREADSHEET_NAMESPACES);
                if local.as_ref() == b"sheet" {
                    // Calamine sees every local "sheet" and requires a literal r:id.
                    if on_path {
                        let name = event_attribute(tag, b"name").ok_or("missing worksheet name")?;
                        if !names.insert(name.to_lowercase()) {
                            return Err("duplicate worksheet name".to_owned());
                        }
                        let sheet_id = event_attribute(tag, b"sheetId")
                            .and_then(|id| id.trim().parse::<u32>().ok())
                            .filter(|&id| id > 0)
                            .ok_or("invalid sheetId")?;
                        if !sheets.sheet_ids.insert(sheet_id) {
                            return Err("duplicate sheetId".to_owned());
                        }
                        let id = relationship_id(&reader, tag)?
                            .ok_or("missing worksheet relationship")?;
                        let Some(WorkbookTarget::Worksheet(target)) = targets.get(&id) else {
                            return Err("invalid worksheet relationship".to_owned());
                        };
                        if !valid_part_target("xl", target) {
                            return Err("invalid worksheet target".to_owned());
                        }
                        let part = normalize_part("xl", target);
                        sheets.needs_aliases |= tag.as_ref().contains(&b'&')
                            || event_attribute(tag, b"r:id").as_ref() != Some(&id)
                            || !part.starts_with("xl/worksheets/")
                            || !(target.strip_prefix('/') == Some(&part)
                                || part.strip_prefix("xl/") == Some(target));
                        sheets.names.push(name);
                        sheets.parts.push(part);
                    } else {
                        sheets.needs_aliases = true;
                    }
                }
                if matches!(event, Event::Start(_)) {
                    parents.push(on_path);
                }
            }
            Event::End(_) => {
                parents.pop();
            }
            Event::Eof => break,
            _ => {}
        }
    }
    let mut seen = HashSet::new();
    if sheets.parts.iter().any(|part| !seen.insert(part)) {
        return Err("duplicate worksheet part".to_owned());
    }
    for target in targets.into_values() {
        if let WorkbookTarget::Styles(part) = target {
            if sheets.styles_part.replace(part).is_some() {
                return Err("duplicate styles relationship".to_owned());
            }
        }
    }
    validate_styles_content_type(content_types, sheets.styles_part.as_deref(), &parts)?;
    // Calamine always reads xl/styles.xml, even when it is an unrelated part.
    sheets.needs_aliases |= match &sheets.styles_part {
        Some(path) => path != STYLES_PART,
        None => parts.contains(STYLES_PART),
    };
    Ok(sheets)
}

fn validate_styles_content_type(
    xml: &str,
    styles_part: Option<&str>,
    package_parts: &HashSet<String>,
) -> Result<(), String> {
    // The first direct style may add STYLES_PART to a workbook without one.
    let extension = styles_part
        .unwrap_or(STYLES_PART)
        .rsplit('/')
        .next()
        .and_then(|name| name.rsplit_once('.'))
        .map(|(_, ext)| ext);
    let mut reader = NsReader::from_str(xml);
    let mut by_extension = None;
    let mut by_name = None;
    loop {
        let tag = match next_content_type_tag(&mut reader)?.1 {
            Event::Start(tag) | Event::Empty(tag) => tag,
            Event::Eof => break,
            _ => continue,
        };
        let is_styles = event_attribute(&tag, b"ContentType")
            .is_some_and(|mime| mime.eq_ignore_ascii_case(STYLES_MIME));
        match tag.local_name().as_ref() {
            b"Default" => {
                if event_attribute(&tag, b"Extension").is_some_and(|value| {
                    extension.is_some_and(|ext| value.eq_ignore_ascii_case(ext))
                }) && by_extension.replace(is_styles).is_some()
                {
                    return Err("duplicate styles content type default".to_owned());
                }
            }
            b"Override" => {
                let name = event_attribute(&tag, b"PartName").unwrap_or_default();
                let part = normalize_part("", &name);
                let linked = styles_part.is_some_and(|path| path.eq_ignore_ascii_case(&part));
                if (linked || is_styles) && !name.starts_with('/') {
                    return Err(format!("invalid styles content type PartName: {name}"));
                }
                if is_styles && !package_parts.contains(&part.to_ascii_lowercase()) {
                    return Err(format!(
                        "[Content_Types].xml references missing styles part {part}"
                    ));
                }
                if linked && by_name.replace(is_styles).is_some() {
                    return Err(format!("duplicate styles content type: {part}"));
                }
            }
            _ => {}
        }
    }
    if let Some(part) = styles_part {
        if by_name.or(by_extension) != Some(true) {
            return Err(format!("invalid styles content type: {part}"));
        }
    }
    Ok(())
}

fn xml_unescape(value: &str) -> String {
    quick_xml::escape::unescape(value)
        .unwrap_or_else(|_| value.into())
        .into_owned()
}

pub fn has_unsupported_artifacts(bytes: &[u8]) -> Result<bool, String> {
    let mut archive = ZipArchive::new(Cursor::new(bytes)).map_err(|error| error.to_string())?;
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
        return Ok(true);
    }

    // The connections part has no fixed path. Only inspect the workbook relationship.
    let xml = zip_text(&mut archive, "xl/_rels/workbook.xml.rels")?;
    let targets = workbook_targets(&xml, &mut WorkbookSheets::default())?;
    let connections = targets
        .into_values()
        .filter_map(|target| match target {
            WorkbookTarget::Connections(path) if valid_part_target("xl", &path) => {
                Some(normalize_part("xl", &path).to_ascii_lowercase())
            }
            _ => None,
        })
        .collect::<HashSet<_>>();
    Ok(!connections.is_empty()
        && archive
            .file_names()
            .any(|name| connections.contains(&name.to_ascii_lowercase())))
}

pub fn read_theme_colors(bytes: &[u8]) -> Result<Vec<Option<String>>, String> {
    let mut archive = ZipArchive::new(Cursor::new(bytes)).map_err(|error| error.to_string())?;
    let mut xml = String::new();
    if let Ok(mut part) = archive.by_name("xl/theme/theme1.xml") {
        part.read_to_string(&mut xml)
            .map_err(|error| error.to_string())?;
    }
    const DRAWING_NAMESPACES: &[&[u8]] = &[
        b"http://schemas.openxmlformats.org/drawingml/2006/main",
        b"http://purl.oclc.org/ooxml/drawingml/main",
    ];
    const ROLES: &[&[u8]] = &[
        b"lt1",
        b"dk1",
        b"lt2",
        b"dk2",
        b"accent1",
        b"accent2",
        b"accent3",
        b"accent4",
        b"accent5",
        b"accent6",
        b"hlink",
        b"folHlink",
    ];
    let mut reader = NsReader::from_str(&xml);
    reader.config_mut().expand_empty_elements = true;
    for element in [b"theme".as_slice(), b"themeElements", b"clrScheme"] {
        let (_, event) = next_xml_tag(&mut reader, DRAWING_NAMESPACES, |name| name == element)?;
        if !matches!(event, Event::Start(_)) {
            return Ok(Vec::new());
        }
    }

    let mut colors = HashMap::new();
    while let Event::Start(role) = next_xml_tag(&mut reader, DRAWING_NAMESPACES, |name| {
        ROLES.contains(&name)
    })?
    .1
    {
        while let Event::Start(tag) = next_xml_tag(&mut reader, DRAWING_NAMESPACES, |name| {
            matches!(name, b"sysClr" | b"srgbClr")
        })?
        .1
        {
            if let Some(color) = event_attribute(&tag, b"lastClr")
                .or_else(|| event_attribute(&tag, b"val"))
                .and_then(|value| normalize_color(&format!("#{value}")).ok())
            {
                colors.insert(role.local_name().as_ref().to_vec(), color);
            }
            reader
                .read_to_end(tag.name())
                .map_err(|error| error.to_string())?;
        }
    }
    Ok(ROLES.iter().map(|name| colors.remove(*name)).collect())
}

fn worksheet_root<R: std::io::BufRead>(
    reader: &NsReader<R>,
    event: &Event<'_>,
    part: &str,
) -> Result<bool, String> {
    match event {
        Event::Start(tag) | Event::Empty(tag)
            if tag.local_name().as_ref() == b"worksheet"
                && matches_namespace(reader, tag, SPREADSHEET_NAMESPACES) =>
        {
            Ok(true)
        }
        Event::Start(_) | Event::Empty(_) | Event::Eof => {
            Err(format!("invalid worksheet part: {part}"))
        }
        _ => Ok(false),
    }
}

fn cell_style_id(tag: &BytesStart<'_>) -> Option<usize> {
    event_attribute(tag, b"s")?.trim().parse().ok()
}

pub fn read_cell_style_ids(bytes: &[u8], parts: &[String]) -> Result<CellStyleIds, String> {
    read_cell_metadata(bytes, parts, |_| {})
}

fn read_cell_metadata(
    bytes: &[u8],
    parts: &[String],
    mut record_implicit_blank: impl FnMut(Position),
) -> Result<CellStyleIds, String> {
    let mut archive = ZipArchive::new(Cursor::new(bytes)).map_err(|error| error.to_string())?;
    let mut ids = HashMap::new();
    for (sheet, part) in parts.iter().enumerate() {
        let xml = zip_text(&mut archive, part)?;
        visit_worksheet_cells(&xml, part, |(row, column), tag, implicit| {
            let position = (sheet, row, column);
            if implicit.is_some() {
                record_implicit_blank(position);
            }
            if let Some(style_id) = cell_style_id(tag) {
                ids.insert(position, style_id);
            }
        })?;
    }
    Ok(ids)
}

pub fn read_styles_xml(bytes: &[u8]) -> Result<String, String> {
    let mut archive = ZipArchive::new(Cursor::new(bytes)).map_err(|error| error.to_string())?;
    read_styles_part(&mut archive, STYLES_PART)
}

pub(crate) fn read_styles_part<R: Read + std::io::Seek>(
    archive: &mut ZipArchive<R>,
    part: &str,
) -> Result<String, String> {
    let xml =
        zip_text(archive, part).map_err(|error| format!("invalid styles part {part}: {error}"))?;
    validate_styles_root(xml, part)
}

fn validate_styles_root(xml: String, part: &str) -> Result<String, String> {
    let mut reader = NsReader::from_str(&xml);
    match next_spreadsheet_tag(&mut reader, |name| name == b"styleSheet")?.1 {
        Event::Start(_) | Event::Empty(_) => Ok(xml),
        _ => Err(format!("invalid styles part: {part}")),
    }
}

pub(crate) fn default_style() -> StyleData {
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

pub(crate) fn default_font() -> FontData {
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

pub(crate) fn default_fill() -> FillData {
    FillData {
        pattern: None,
        color: None,
        source_color: None,
    }
}

pub(crate) fn default_alignment() -> AlignmentData {
    AlignmentData {
        horizontal: None,
        vertical: None,
        wrap: false,
        shrink: false,
        indent: 0,
        rotation: 0,
    }
}

pub(crate) fn number_format_attributes(id: u32, code: &str) -> String {
    let code = xml_escape_attribute(&encode_xstring(code));
    format!(r#"numFmtId="{id}" formatCode="{code}""#)
}

pub(crate) fn read_number_formats(xml: &str) -> Result<HashMap<u32, String>, String> {
    let mut reader = NsReader::from_str(xml);
    let mut formats = HashMap::new();
    loop {
        let (_, event) = next_spreadsheet_tag(&mut reader, |name| {
            matches!(name, b"styleSheet" | b"numFmts" | b"numFmt")
        })?;
        match event {
            Event::Start(tag) | Event::Empty(tag) if tag.local_name().as_ref() == b"numFmt" => {
                let id = event_attribute(&tag, b"numFmtId")
                    .and_then(|id| id.trim().parse().ok())
                    .ok_or("invalid styles.xml: invalid numFmtId")?;
                let code = event_attribute(&tag, b"formatCode")
                    .ok_or("invalid styles.xml: missing formatCode")?;
                formats.insert(id, decode_xstring(&code));
            }
            Event::Eof => return Ok(formats),
            _ => {}
        }
    }
}

// Keep the namespace context of the stylesheet while reading each record.
// The deepest supported properties are patternFill/fgColor and border side/color.
struct StyleElement<'a> {
    tag: BytesStart<'a>,
    children: Vec<StyleElement<'a>>,
}

impl<'a> StyleElement<'a> {
    fn read(
        reader: &mut NsReader<&'a [u8]>,
        tag: BytesStart<'a>,
        levels: u8,
    ) -> Result<Self, String> {
        let mut children = Vec::new();
        while let Event::Start(child) = next_spreadsheet_tag(reader, |_| levels > 0)?.1 {
            children.push(Self::read(reader, child, levels - 1)?);
        }
        Ok(Self { tag, children })
    }

    fn child(&self, name: &[u8]) -> Option<&Self> {
        self.children
            .iter()
            .find(|child| child.tag.local_name().as_ref() == name)
    }

    fn attr(&self, name: &[u8]) -> Option<String> {
        event_attribute(&self.tag, name)
    }

    fn attributes(&self) -> BTreeMap<String, String> {
        self.tag
            .attributes()
            .filter_map(Result::ok)
            .filter(|attr| attr.key.prefix().is_none() && attr.key.as_ref() != b"xmlns")
            .map(|attr| {
                (
                    String::from_utf8_lossy(attr.key.as_ref()).into_owned(),
                    xml_unescape(&String::from_utf8_lossy(&attr.value)),
                )
            })
            .collect()
    }

    fn flag(&self, name: &[u8]) -> Option<bool> {
        match self.attr(name)?.trim() {
            "1" | "true" => Some(true),
            "0" | "false" => Some(false),
            _ => None,
        }
    }

    fn index(&self, name: &[u8]) -> Option<usize> {
        self.attr(name)?.trim().parse().ok()
    }

    fn number_format<'f>(&self, formats: &'f HashMap<u32, String>) -> &'f str {
        self.attr(b"numFmtId")
            .and_then(|value| value.trim().parse::<u32>().ok())
            .and_then(|id| {
                formats
                    .get(&id)
                    .map(String::as_str)
                    .or_else(|| builtin_number_format(id))
            })
            .unwrap_or("General")
    }
}

fn read_style_records<T>(
    reader: &mut NsReader<&[u8]>,
    record: &[u8],
    mut parse: impl FnMut(&StyleElement<'_>) -> T,
) -> Result<Vec<T>, String> {
    let mut records = Vec::new();
    while let Event::Start(tag) = next_spreadsheet_tag(reader, |name| name == record)?.1 {
        records.push(parse(&StyleElement::read(reader, tag, 2)?));
    }
    Ok(records)
}

#[derive(Clone, Default)]
pub(crate) struct SourceXf {
    pub attributes: BTreeMap<String, String>,
    pub alignment: Option<BTreeMap<String, String>>,
    pub protection: Option<BTreeMap<String, String>>,
}

#[derive(Clone, Default)]
pub(crate) struct StyleComponents {
    pub count: usize,
    pub unbound: HashSet<usize>,
}

#[derive(Clone, Default)]
pub(crate) struct SourceXfs {
    pub dxf_formats: Vec<DifferentialFormat>,
    pub records: Vec<SourceXf>,
    pub base_count: Option<usize>,
    pub referenced_formats: HashSet<u32>,
    pub fonts: StyleComponents,
    pub fills: StyleComponents,
    pub borders: StyleComponents,
}

impl SourceXfs {
    fn reserve_references(&mut self, xf: &StyleElement<'_>) {
        if let Some(id) = xf.index(b"numFmtId").and_then(|id| u32::try_from(id).ok()) {
            self.referenced_formats.insert(id);
        }
        for (attr, parts) in [
            (b"fontId".as_slice(), &mut self.fonts),
            (b"fillId", &mut self.fills),
            (b"borderId", &mut self.borders),
        ] {
            if let Some(id) = xf.index(attr).filter(|id| *id >= parts.count) {
                parts.unbound.insert(id);
            }
        }
    }

    fn validate(&self) -> Result<(), String> {
        for xf in &self.records {
            let Some(value) = xf.attributes.get("xfId") else {
                continue;
            };
            let id = value
                .trim()
                .parse::<usize>()
                .map_err(|_| "invalid styles.xml: invalid xfId")?;
            // Some producers omit cellStyleXfs and refer to the implicit default.
            if id >= self.base_count.unwrap_or(1) {
                return Err(format!(
                    "invalid styles.xml: xfId {id} outside cellStyleXfs"
                ));
            }
        }
        Ok(())
    }
}

struct StyleColors<'a> {
    theme: &'a [Option<String>],
    indexed: Vec<Option<String>>,
}

fn read_indexed_colors(xml: &str) -> Result<Vec<Option<String>>, String> {
    let mut reader = NsReader::from_str(xml);
    reader.config_mut().expand_empty_elements = true;
    for section in [b"styleSheet".as_slice(), b"colors", b"indexedColors"] {
        let (_, event) = next_spreadsheet_tag(&mut reader, |name| name == section)?;
        if !matches!(event, Event::Start(_)) {
            return Ok(Vec::new());
        }
    }
    read_style_records(&mut reader, b"rgbColor", |item| {
        item.attr(b"rgb").and_then(|value| style_rgb(&value))
    })
}

fn read_style_definitions(
    xml: &str,
    theme: &[Option<String>],
) -> Result<(Vec<StyleData>, SourceXfs), String> {
    let number_formats = read_number_formats(xml)?;
    let colors = StyleColors {
        theme,
        indexed: read_indexed_colors(xml)?,
    };
    let mut reader = NsReader::from_str(xml);
    reader.config_mut().expand_empty_elements = true;
    let mut fonts = Vec::new();
    let mut fills = Vec::new();
    let mut borders = Vec::new();
    let mut source = SourceXfs {
        dxf_formats: read_dxf_formats(xml, &number_formats)?,
        ..Default::default()
    };
    source.referenced_formats.extend(
        source
            .dxf_formats
            .iter()
            .filter_map(|record| record.number_id),
    );
    loop {
        let (_, event) = next_spreadsheet_tag(&mut reader, |name| {
            matches!(
                name,
                b"styleSheet" | b"fonts" | b"fills" | b"borders" | b"cellStyleXfs" | b"cellXfs"
            )
        })?;
        let section = match event {
            Event::Start(tag) => tag,
            Event::Eof => return Ok((vec![default_style()], source)),
            _ => continue,
        };
        match section.local_name().as_ref() {
            b"fonts" => {
                fonts = read_style_records(&mut reader, b"font", |item| read_font(item, &colors))?;
                source.fonts.count = fonts.len();
            }
            b"fills" => {
                fills = read_style_records(&mut reader, b"fill", |item| read_fill(item, &colors))?;
                source.fills.count = fills.len();
            }
            b"borders" => {
                borders = read_style_records(&mut reader, b"border", |item| {
                    Arc::new(read_border(item, &colors))
                })?;
                source.borders.count = borders.len();
            }
            b"cellStyleXfs" => {
                let base =
                    read_style_records(&mut reader, b"xf", |item| source.reserve_references(item))?;
                source.base_count = Some(base.len());
            }
            b"cellXfs" => {
                let styles = read_style_records(&mut reader, b"xf", |item| {
                    source.reserve_references(item);
                    let id = source.records.len();
                    source.records.push(SourceXf {
                        attributes: item.attributes(),
                        alignment: item.child(b"alignment").map(StyleElement::attributes),
                        protection: item.child(b"protection").map(StyleElement::attributes),
                    });
                    let number_format = item.number_format(&number_formats);
                    StyleData {
                        number_format: number_format.to_owned(),
                        // Only General can hide a distinct source format behind the same code.
                        number_format_origin: if number_format == "General"
                            && item.index(b"numFmtId").is_some_and(|id| id != 0)
                        {
                            NumberFormatOrigin::Explicit
                        } else {
                            NumberFormatOrigin::Automatic
                        },
                        source: Some(SourceStyle {
                            id,
                            ..Default::default()
                        }),
                        font: item
                            .index(b"fontId")
                            .and_then(|id| fonts.get(id))
                            .cloned()
                            .unwrap_or_else(default_font),
                        fill: item
                            .index(b"fillId")
                            .and_then(|id| fills.get(id))
                            .cloned()
                            .unwrap_or_else(default_fill),
                        border: item
                            .index(b"borderId")
                            .and_then(|id| borders.get(id))
                            .cloned()
                            .unwrap_or_else(default_border),
                        alignment: item
                            .child(b"alignment")
                            .map(read_alignment)
                            .unwrap_or_else(default_alignment),
                    }
                })?;
                source.validate()?;
                return Ok((styles, source));
            }
            _ => {}
        }
    }
}

fn builtin_number_format(id: u32) -> Option<&'static str> {
    match id {
        0 => Some("General"),
        1 => Some("0"),
        2 => Some("0.00"),
        3 => Some("#,##0"),
        4 => Some("#,##0.00"),
        9 => Some("0%"),
        10 => Some("0.00%"),
        14 => Some("m/d/yy"),
        15 => Some("d-mmm-yy"),
        16 => Some("d-mmm"),
        17 => Some("mmm-yy"),
        22 => Some("m/d/yy h:mm"),
        _ => None,
    }
}

fn read_font(element: &StyleElement<'_>, colors: &StyleColors<'_>) -> FontData {
    let name = element
        .child(b"name")
        .and_then(|item| item.attr(b"val"))
        .unwrap_or_else(|| default_font().name);
    let size = element
        .child(b"sz")
        .and_then(|item| item.attr(b"val"))
        .and_then(|value| value.parse().ok())
        .unwrap_or(11.0);
    let underline = element
        .child(b"u")
        .map(|item| item.attr(b"val").unwrap_or_else(|| "single".to_owned()));
    let (color, source_color) = read_color(element.child(b"color"), colors);
    let enabled = |name| {
        element
            .child(name)
            .is_some_and(|item| item.flag(b"val").unwrap_or(true))
    };
    FontData {
        name,
        size,
        bold: enabled(b"b"),
        italic: enabled(b"i"),
        underline,
        strike: enabled(b"strike"),
        color,
        source_color,
    }
}

fn read_fill(element: &StyleElement<'_>, colors: &StyleColors<'_>) -> FillData {
    let Some(fill) = element.child(b"patternFill") else {
        return default_fill();
    };
    let pattern = fill
        .attr(b"patternType")
        .filter(|pattern| pattern != "none");
    let (color, source_color) = read_color(fill.child(b"fgColor"), colors);
    FillData {
        color,
        pattern,
        source_color,
    }
}

fn read_border(element: &StyleElement<'_>, colors: &StyleColors<'_>) -> BorderData {
    let side = |name| {
        let Some(side) = element.child(name) else {
            return BorderSideData::default();
        };
        let (color, source_color) = read_color(side.child(b"color"), colors);
        BorderSideData {
            style: side.attr(b"style"),
            color,
            source_color,
        }
    };
    BorderData {
        left: side(b"left"),
        right: side(b"right"),
        top: side(b"top"),
        bottom: side(b"bottom"),
        diagonal: side(b"diagonal"),
    }
}

fn read_alignment(item: &StyleElement<'_>) -> AlignmentData {
    AlignmentData {
        horizontal: item.attr(b"horizontal"),
        vertical: item.attr(b"vertical"),
        wrap: item.flag(b"wrapText").unwrap_or(false),
        shrink: item.flag(b"shrinkToFit").unwrap_or(false),
        indent: item
            .attr(b"indent")
            .and_then(|value| value.parse().ok())
            .unwrap_or(0),
        rotation: item
            .attr(b"textRotation")
            .and_then(|value| value.parse().ok())
            .map(|angle| match angle {
                91..=180 => 90 - angle,
                _ => angle,
            })
            .unwrap_or(0),
    }
}

fn style_rgb(rgb: &str) -> Option<String> {
    let value = rgb.get(rgb.len().saturating_sub(6)..)?;
    normalize_color(&format!("#{value}")).ok()
}

fn read_color(
    item: Option<&StyleElement<'_>>,
    colors: &StyleColors<'_>,
) -> (Option<String>, Option<SourceColor>) {
    let Some(item) = item else {
        return (None, None);
    };
    let value = if let Some(rgb) = item.attr(b"rgb") {
        ColorValue::Rgb(rgb)
    } else if let Some(index) = item.index(b"theme") {
        ColorValue::Theme(index)
    } else if let Some(index) = item.index(b"indexed") {
        ColorValue::Indexed(index)
    } else {
        return (None, None);
    };
    let tint = item
        .attr(b"tint")
        .and_then(|value| value.trim().parse().ok());
    let mut color = match &value {
        ColorValue::Rgb(rgb) => style_rgb(rgb),
        ColorValue::Theme(index) => colors.theme.get(*index).cloned().flatten(),
        ColorValue::Indexed(index) => colors
            .indexed
            .get(*index)
            .cloned()
            .unwrap_or_else(|| indexed_color(*index)),
    };
    if let Some(tint) = tint {
        color = color.and_then(|rgb| tint_color(&rgb, tint));
    }
    (color, Some(SourceColor { value, tint }))
}

fn indexed_color(index: usize) -> Option<String> {
    const COLORS: [&str; 64] = [
        "000000", "FFFFFF", "FF0000", "00FF00", "0000FF", "FFFF00", "FF00FF", "00FFFF", "000000",
        "FFFFFF", "FF0000", "00FF00", "0000FF", "FFFF00", "FF00FF", "00FFFF", "800000", "008000",
        "000080", "808000", "800080", "008080", "C0C0C0", "808080", "9999FF", "993366", "FFFFCC",
        "CCFFFF", "660066", "FF8080", "0066CC", "CCCCFF", "000080", "FF00FF", "FFFF00", "00FFFF",
        "800080", "800000", "008080", "000000", "0000FF", "00CCFF", "CCFFFF", "CCFFCC", "FFFF99",
        "99CCFF", "FF99CC", "CC99FF", "FFCC99", "3366FF", "33CCCC", "99CC00", "FFCC00", "FF9900",
        "FF6600", "666699", "969696", "003366", "339966", "003300", "333300", "993300", "993366",
        "333399",
    ];
    COLORS.get(index).map(|color| format!("#{color}"))
}

fn tint_color(color: &str, tint: f64) -> Option<String> {
    let tint = tint.clamp(-1.0, 1.0);
    let channel = |i| Some(f64::from(u8::from_str_radix(color.get(i..i + 2)?, 16).ok()?) / 255.0);
    let channels = [channel(1)?, channel(3)?, channel(5)?];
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
    #[expect(
        clippy::cast_possible_truncation,
        clippy::cast_sign_loss,
        reason = "RGB channels are rounded and saturated to bytes"
    )]
    let byte = |offset| (component(offset) * 255.0).round() as u8;
    Some(format!(
        "#{:02X}{:02X}{:02X}",
        byte(1.0 / 3.0),
        byte(0.0),
        byte(-1.0 / 3.0)
    ))
}

pub(crate) fn table_relationship_target(tag: &BytesStart<'_>) -> Option<String> {
    if !matches!(
        event_attribute(tag, b"Type").as_deref(),
        Some(
            "http://schemas.openxmlformats.org/officeDocument/2006/relationships/table"
                | "http://purl.oclc.org/ooxml/officeDocument/relationships/table"
        )
    ) || !matches!(
        event_attribute(tag, b"TargetMode").as_deref(),
        None | Some("Internal")
    ) {
        return None;
    }
    event_attribute(tag, b"Target")
}

type ParsedTables = (Vec<TableData>, HashMap<(usize, String), TableMetadata>);

fn read_tables(
    bytes: &[u8],
    sheet_parts: &[String],
    parts: &RelationshipParts,
    dxf_formats: &[DifferentialFormat],
) -> Result<ParsedTables, String> {
    let mut archive = ZipArchive::new(Cursor::new(bytes)).map_err(|error| error.to_string())?;
    let mut tables = Vec::new();
    let mut metadata = HashMap::new();
    for (sheet, sheet_part) in sheet_parts.iter().enumerate() {
        let worksheet = zip_text(&mut archive, sheet_part)?;
        let relationships =
            zip_text(&mut archive, &parts.for_owner(sheet_part)?).unwrap_or_default();
        for id in worksheet_part_ids(&worksheet, b"tableParts", b"tablePart")? {
            let target = relationship_by_id(&relationships, &id)
                .and_then(|tag| table_relationship_target(&tag))
                .ok_or_else(|| format!("{sheet_part}: invalid table relationship {id}"))?;
            let directory = part_directory(sheet_part);
            let table_xml = zip_text(&mut archive, &normalize_part(directory, &target))?;
            let tags = TableXml::parse(&table_xml)?;
            let (name, range) = match (tags.root.attr(b"displayName"), tags.root.attr(b"ref")) {
                (Some(name), Some(range)) => (name, range),
                _ => continue,
            };
            let (first_row, first_column, last_row, last_column) =
                cell_range_or_cell(&range).map_err(|error| error.to_string())?;
            let has_header_row = tags
                .root
                .attr(b"headerRowCount")
                .and_then(|count| count.trim().parse::<u32>().ok())
                != Some(0);
            let has_totals_row = if let Some(shown) = tags.root.attr(b"totalsRowShown") {
                let shown = shown.trim();
                shown == "1" || shown.eq_ignore_ascii_case("true")
            } else {
                tags.root
                    .attr(b"totalsRowCount")
                    .and_then(|count| count.trim().parse::<u32>().ok())
                    == Some(1)
            };
            let mut headers = Vec::new();
            let mut columns = Vec::new();
            let mut column_formats = HashMap::new();
            let mut totals = has_totals_row.then(HashMap::new);
            for column in &tags.columns {
                // Appending a new dxf must never make a dangling source ID valid.
                let dxf_id = column
                    .attr(b"dataDxfId")
                    .map(|raw| {
                        raw.trim()
                            .parse::<u32>()
                            .ok()
                            .map(|id| id as usize)
                            .filter(|&id| id < dxf_formats.len())
                            .ok_or_else(|| format!("table {name}: invalid dataDxfId {raw:?}"))
                    })
                    .transpose()?;
                let Some(header) = column.attr(b"name").map(|s| decode_xstring(&s)) else {
                    continue;
                };
                if let Some(code) = dxf_id.and_then(|id| dxf_formats[id].code.as_ref()) {
                    column_formats.insert(header.clone(), code.clone());
                }
                if let (Some(totals), Some(total)) =
                    (&mut totals, column.attr(b"totalsRowFunction"))
                {
                    totals.insert(header.clone(), total);
                }
                columns.push((header.clone(), dxf_id));
                headers.push(header);
            }
            let table = TableData {
                id: Default::default(),
                sheet,
                first_row,
                first_column,
                last_row,
                last_column,
                has_header_row,
                headers,
                name,
                style: tags.style.as_ref().and_then(|tag| tag.attr(b"name")),
                totals,
                column_formats,
                sort_by: Vec::new(),
            };
            metadata.insert(
                (table.sheet, table.name.clone()),
                TableMetadata {
                    columns,
                    part: Some(normalize_part(directory, &target)),
                    dirty: false,
                    resize_row_delta: 0,
                },
            );
            tables.push(table);
        }
    }
    Ok((tables, metadata))
}
#[cfg(test)]
mod tests {
    use super::{
        normalize_part, parse_layout, parse_merges, part_relationship_part, patch_table_xml,
        read_links, relationship_target, relative_part, replace_xml_attribute, table_xml,
        write_merges,
    };
    use ruxcel_domain::workbook::Merge;
    use ruxcel_domain::workbook::TableData;
    use std::io::{Cursor, Read, Write};
    use zip::write::SimpleFileOptions;
    use zip::ZipWriter;

    #[test]
    fn edits_relationship_attributes_and_parts() {
        assert_eq!(
            relationship_target(r#"<Relationship Id="rId1" Target="sheet1.xml"/>"#, "rId1"),
            Some("sheet1.xml".to_owned())
        );
        assert_eq!(
            replace_xml_attribute("<x count=\"1\"/>", "count", "2"),
            "<x count=\"2\"/>"
        );
        assert_eq!(
            normalize_part("xl/worksheets", "../tables/table1.xml"),
            "xl/tables/table1.xml"
        );
        assert_eq!(
            relative_part("xl/worksheets/sheet1.xml", "xl/tables/table1.xml").unwrap(),
            "../tables/table1.xml"
        );
        assert_eq!(
            part_relationship_part("xl/worksheets/sheet1.xml").unwrap(),
            "xl/worksheets/_rels/sheet1.xml.rels"
        );
    }

    #[test]
    fn writes_and_updates_table_xml() {
        let table = TableData {
            id: Default::default(),
            sheet: 0,
            first_row: 0,
            first_column: 0,
            last_row: 2,
            last_column: 1,
            has_header_row: true,
            headers: vec!["Name".to_owned(), "Count".to_owned()],
            name: "Sales".to_owned(),
            style: Some("TableStyleLight1".to_owned()),
            totals: None,
            column_formats: Default::default(),
            sort_by: Vec::new(),
        };
        let mut xml = table_xml(&table, 1);
        assert!(xml.contains("ref=\"A1:B3\""));
        patch_table_xml(
            &mut xml,
            &TableData {
                name: "Revenue".to_owned(),
                ..table
            },
        )
        .unwrap();
        assert!(xml.contains("name=\"Revenue\""));
    }

    #[test]
    fn parses_merge_ranges_without_python() {
        let xml = r#"<worksheet><sheetData/><mergeCells>
            <mergeCell ref="A1:B2"/><mergeCell ref="C3:D3"/>
            </mergeCells></worksheet>"#;
        let merges = parse_merges(xml, 1).unwrap();
        assert_eq!(merges.len(), 2);
        assert_eq!(
            (merges[0].sheet, merges[0].last_row, merges[1].first_column),
            (1, 1, 2)
        );
    }

    #[test]
    fn parses_layout_without_python() {
        let (columns, rows, panes) = parse_layout(
            r#"<worksheet><sheetViews><sheetView workbookViewId="0">
            <pane ySplit="1" xSplit="2" state="frozen"/></sheetView></sheetViews>
            <cols><col min="1" max="2" width="12"/></cols>
            <sheetData><row r="3" ht="20"/></sheetData></worksheet>"#,
        )
        .unwrap();
        assert_eq!(columns, vec![(0, 12.0), (1, 12.0)]);
        assert_eq!(rows, vec![(2, 20.0)]);
        assert_eq!(panes, Some((1, 2)));
    }

    #[test]
    fn ignores_zero_row_height_index() {
        let (_, rows, _) = parse_layout(
            r#"<m:row xmlns:m="http://schemas.openxmlformats.org/spreadsheetml/2006/main" r="0" ht="23"/>"#,
        ).unwrap();
        assert!(rows.is_empty());
    }

    #[test]
    fn reads_hyperlinks_without_python() {
        let mut archive = ZipWriter::new(Cursor::new(Vec::new()));
        archive
            .start_file("xl/worksheets/sheet1.xml", SimpleFileOptions::default())
            .unwrap();
        archive.write_all(br#"<worksheet><hyperlinks><hyperlink ref="B2" r:id="rId1"/></hyperlinks></worksheet>"#).unwrap();
        archive
            .start_file(
                "xl/worksheets/_rels/sheet1.xml.rels",
                SimpleFileOptions::default(),
            )
            .unwrap();
        archive
            .write_all(
                br#"<Relationships><Relationship Id="rId1" Target="https://example.com"
                    Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink"
                    TargetMode="External"/></Relationships>"#,
            )
            .unwrap();
        let bytes = archive.finish().unwrap().into_inner();
        assert_eq!(
            read_links(&bytes, "xl/worksheets/sheet1.xml", 0).unwrap(),
            vec![(
                super::BlockBounds {
                    sheet: 0,
                    first_row: 1,
                    first_column: 1,
                    last_row: 1,
                    last_column: 1,
                },
                "https://example.com".to_owned()
            )]
        );
    }

    #[test]
    fn normalized_cell_text_keeps_worksheet_links_layout_and_merges() {
        let mut workbook = super::XlsxWorkbook::new();
        workbook.add_worksheet().set_name("Data").unwrap();
        let bytes = workbook.save_to_buffer().unwrap();
        let mut source = zip::ZipArchive::new(Cursor::new(&bytes)).unwrap();
        let mut archive = ZipWriter::new(Cursor::new(Vec::new()));
        for index in 0..source.len() {
            let file = source.by_index(index).unwrap();
            if file.name() == "xl/worksheets/sheet1.xml" {
                archive
                    .start_file(file.name(), SimpleFileOptions::default())
                    .unwrap();
                archive.write_all(br#"<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
                    <sheetData><row r="1" ht="24" customHeight="1">
                        <c r="A1" t="inlineStr"><is><t><![CDATA[A&B]]></t></is></c>
                    </row></sheetData>
                    <mergeCells count="1"><mergeCell ref="A1:B1"/></mergeCells>
                    <hyperlinks><hyperlink ref="A1" location="Data!A2"/></hyperlinks>
                </worksheet>"#).unwrap();
            } else {
                archive.raw_copy_file(file).unwrap();
            }
        }
        let bytes = archive.finish().unwrap().into_inner();

        let state = super::read_workbook(&bytes).unwrap().state;

        assert_eq!(state.row_heights[&(0, 0)], 24.0);
        assert_eq!(state.merges[0].last_column, 1);
        assert!(
            matches!(&state.values[&(0, 0, 0)], super::CellValue::Link(link)
            if link.url == "Data!A2" && link.display_text.as_deref() == Some("A&B"))
        );
    }

    #[test]
    fn reads_shared_formula_groups_without_python() {
        let mut archive = ZipWriter::new(Cursor::new(Vec::new()));
        archive
            .start_file("xl/worksheets/sheet1.xml", SimpleFileOptions::default())
            .unwrap();
        archive.write_all(br#"<worksheet><sheetData><row r="1"><c r="A1"><f t="shared" ref="A1:A2" si="0">B1</f></c></row><row r="2"><c r="A2"><f t="shared" si="0"/></c></row></sheetData></worksheet>"#).unwrap();
        let bytes = archive.finish().unwrap().into_inner();
        let mut values = Default::default();
        let parts = ["xl/worksheets/sheet1.xml".to_owned()];
        let groups = super::read_formula_groups(&bytes, &parts, &["Report".into()]).unwrap();
        let mut archive = zip::ZipArchive::new(Cursor::new(bytes)).unwrap();
        let xml = super::zip_text(&mut archive, &parts[0]).unwrap();
        super::read_sheet_formulas(
            &xml,
            0,
            &["Report".into()],
            super::FormulaTarget::Expressions(&mut values),
        )
        .unwrap();
        assert_eq!(groups.len(), 1);
        assert!(
            matches!(values.get(&(0, 0, 0)), Some(ruxcel_domain::values::CellValue::Formula(value)) if value == "=B1")
        );
        assert!(
            matches!(values.get(&(0, 1, 0)), Some(ruxcel_domain::values::CellValue::Formula(value)) if value == "=B2")
        );
    }

    #[test]
    fn reads_source_text_and_caches_after_a_large_whitespace_event() {
        use super::{CachedValue, CellValue};

        let xml = format!(
            r#"<worksheet>{}<sheetData><row r="1">
                <c r="A1" t="str"><v> 001&amp;<![CDATA[<a>]]> </v></c>
                <c r="B1" t="str"><f>A1</f><v> 001&amp;&lt;a&gt; </v></c>
            </row></sheetData></worksheet>"#,
            " ".repeat(65_536)
        );
        let mut values = Default::default();
        let mut caches = Default::default();

        super::read_source_values(&xml, 0, "Report", &mut values, &mut caches, |_| {}).unwrap();

        assert!(matches!(values.get(&(0, 0, 0)), Some(CellValue::Text(s)) if s == " 001&<a> "));
        assert!(matches!(caches.get(&(0, 0, 1)), Some(CachedValue::Text(s)) if s == " 001&<a> "));
    }

    #[test]
    fn reads_formula_caches_without_python() {
        let xml = r#"<worksheet><sheetData><row r="1"><c r="A1"><f>1+1</f><v>2</v></c><c r="B1" t="b"><f>TRUE</f><v>1</v></c></row></sheetData></worksheet>"#;
        let mut caches = Default::default();
        let mut values = Default::default();
        assert!(
            !super::read_source_values(xml, 0, "Report", &mut values, &mut caches, |_| {})
                .unwrap()
                .shared
        );
        assert!(
            matches!(caches.get(&(0, 0, 0)), Some(ruxcel_domain::values::CachedValue::Number(value)) if *value == 2.0)
        );
        assert!(matches!(
            caches.get(&(0, 0, 1)),
            Some(ruxcel_domain::values::CachedValue::Boolean(true))
        ));
    }

    #[test]
    fn reads_style_parts_without_python() {
        let mut archive = ZipWriter::new(Cursor::new(Vec::new()));
        archive
            .start_file("xl/styles.xml", SimpleFileOptions::default())
            .unwrap();
        archive.write_all(b"<styleSheet/>").unwrap();
        archive
            .start_file("xl/worksheets/sheet1.xml", SimpleFileOptions::default())
            .unwrap();
        archive.write_all(b"<worksheet><sheetData><row r=\"2\"><c r=\"C2\" s=\"7\"/></row></sheetData></worksheet>").unwrap();
        let bytes = archive.finish().unwrap().into_inner();
        assert_eq!(super::read_styles_xml(&bytes).unwrap(), "<styleSheet/>");
        let (styles, _) = super::read_style_definitions(
            "<styleSheet><fonts><font><name val=\"Arial\"/><b/></font></fonts><fills><fill/></fills><borders><border/></borders><cellXfs><xf fontId=\"0\" fillId=\"0\" borderId=\"0\"/></cellXfs></styleSheet>",
            &[],
        )
        .unwrap();
        assert_eq!(styles[0].font.name, "Arial");
        assert!(styles[0].font.bold);
        assert_eq!(
            super::read_cell_style_ids(&bytes, &["xl/worksheets/sheet1.xml".to_owned()])
                .unwrap()
                .get(&(0, 1, 2)),
            Some(&7),
        );
    }

    #[test]
    fn writes_merges_without_python() {
        let mut archive = ZipWriter::new(Cursor::new(Vec::new()));
        archive
            .start_file("xl/worksheets/sheet1.xml", SimpleFileOptions::default())
            .unwrap();
        archive
            .write_all(b"<worksheet><sheetData/></worksheet>")
            .unwrap();
        let bytes = archive.finish().unwrap().into_inner();
        let bytes = write_merges(
            bytes,
            &[Merge {
                sheet: 0,
                first_row: 0,
                first_column: 0,
                last_row: 1,
                last_column: 1,
            }],
        )
        .unwrap();
        let mut archive = zip::ZipArchive::new(Cursor::new(bytes)).unwrap();
        let mut xml = String::new();
        archive
            .by_name("xl/worksheets/sheet1.xml")
            .unwrap()
            .read_to_string(&mut xml)
            .unwrap();
        assert!(xml.contains("<mergeCell ref=\"A1:B2\"/>"));
    }
}

fn check_pivot_attributes(reader: &NsReader<&[u8]>, tag: &BytesStart<'_>) -> Result<(), String> {
    // quick-xml catches repeated literal names. Distinct prefixes can also
    // resolve to the same attribute while this tag's namespace bindings are in scope.
    let mut names = HashSet::new();
    for attribute in tag.attributes() {
        let attribute = attribute.map_err(|error| format!("invalid Pivot package: {error}"))?;
        let (namespace, name) = reader.resolve_attribute(attribute.key);
        if let ResolveResult::Bound(uri) = namespace {
            if !names.insert((
                namespace_uri(uri.as_ref()).into_owned(),
                name.as_ref().to_vec(),
            )) {
                return Err("invalid Pivot package: duplicate attribute".to_owned());
            }
        }
    }
    Ok(())
}

// Outside the document element we must not skip unrelated subtrees as we do
// when searching for a child inside a Pivot definition.
fn next_pivot_document_event<'a>(
    reader: &mut NsReader<&'a [u8]>,
) -> Result<(usize, Event<'a>), String> {
    loop {
        let start = xml_offset(reader.buffer_position());
        match reader.read_event().map_err(|error| error.to_string())? {
            Event::Decl(_) if start == 0 => {}
            Event::Comment(_) | Event::PI(_) => {}
            Event::Text(text) if text.iter().all(u8::is_ascii_whitespace) => {}
            event => return Ok((start, event)),
        }
    }
}

fn pivot_root<'a>(
    reader: &mut NsReader<&'a [u8]>,
    expected: &str,
    namespaces: &[&[u8]],
) -> Result<(usize, BytesStart<'a>), String> {
    reader.config_mut().expand_empty_elements = true;
    match next_pivot_document_event(reader)? {
        (start, Event::Start(tag))
            if tag.local_name().as_ref() == expected.as_bytes()
                && matches_namespace(reader, &tag, namespaces) =>
        {
            check_pivot_attributes(reader, &tag)?;
            Ok((start, tag))
        }
        _ => Err(format!("invalid Pivot package: expected {expected} root")),
    }
}

fn check_pivot_eof(reader: &mut NsReader<&[u8]>) -> Result<(), String> {
    match next_pivot_document_event(reader)?.1 {
        Event::Eof => Ok(()),
        _ => Err("invalid Pivot package: content after XML root".to_owned()),
    }
}

// After reading a required child, skip unrelated siblings up to the parent's end.
fn finish_pivot_parent(reader: &mut NsReader<&[u8]>, child: &str) -> Result<(), String> {
    match next_spreadsheet_tag(reader, |name| name == child.as_bytes())?.1 {
        Event::End(_) => Ok(()),
        _ => Err(format!(
            "invalid Pivot package: duplicate or incomplete {child}"
        )),
    }
}

pub(crate) struct PivotCacheTags<'a> {
    pub definition: BytesStart<'a>,
    pub definition_start: usize,
    records_id: Option<String>,
    pub source: BytesStart<'a>,
    pub source_start: usize,
}

pub(crate) fn pivot_cache_tags(xml: &str) -> Result<PivotCacheTags<'_>, String> {
    let mut reader = NsReader::from_str(xml);
    let invalid = || "invalid Pivot package: worksheet source".to_owned();
    let (definition_start, definition) =
        pivot_root(&mut reader, "pivotCacheDefinition", SPREADSHEET_NAMESPACES)?;
    let records_id = relationship_id(&reader, &definition)?;
    let (_, Event::Start(cache_source)) =
        next_spreadsheet_tag(&mut reader, |name| name == b"cacheSource")?
    else {
        return Err(invalid());
    };
    check_pivot_attributes(&reader, &cache_source)?;
    let (source_start, Event::Start(source)) =
        next_spreadsheet_tag(&mut reader, |name| name == b"worksheetSource")?
    else {
        return Err(invalid());
    };
    check_pivot_attributes(&reader, &source)?;
    reader.read_to_end(source.name()).map_err(|_| invalid())?;
    finish_pivot_parent(&mut reader, "worksheetSource")?;
    finish_pivot_parent(&mut reader, "cacheSource")?;
    check_pivot_eof(&mut reader)?;
    Ok(PivotCacheTags {
        definition,
        definition_start: definition_start + 1,
        records_id,
        source,
        source_start: source_start + 1,
    })
}

fn pivot_relationships(
    archive: &mut ZipArchive<Cursor<&[u8]>>,
    parts: &RelationshipParts,
    owner: &str,
    kind: &str,
) -> Result<Option<BTreeMap<String, String>>, String> {
    let rels = parts.for_owner(owner)?;
    if archive.index_for_name(&rels).is_none() {
        return Ok(None);
    }
    let xml = zip_text(archive, &rels)?;
    let mut reader = NsReader::from_str(&xml);
    let directory = part_directory(owner);
    let invalid = || format!("invalid Pivot package: {kind} relationship in {rels}");
    pivot_root(&mut reader, "Relationships", RELATIONSHIP_NAMESPACES)?;
    let mut targets = BTreeMap::new();
    let mut ids = HashSet::new();
    loop {
        let tag = match next_relationship_tag(&mut reader)?.1 {
            Event::Start(tag) => tag,
            Event::End(_) => {
                check_pivot_eof(&mut reader)?;
                return Ok(Some(targets));
            }
            _ => return Err(invalid()),
        };
        check_pivot_attributes(&reader, &tag)?;
        reader
            .read_to_end(tag.name())
            .map_err(|error| error.to_string())?;
        if tag.local_name().as_ref() != b"Relationship" {
            continue;
        }
        let matches_kind = event_attribute(&tag, b"Type")
            .as_deref()
            .and_then(office_relationship_name)
            == Some(kind);
        let id = event_attribute(&tag, b"Id").unwrap_or_default();
        if !ids.insert(id.clone()) && (matches_kind || targets.contains_key(&id)) {
            return Err(invalid());
        }
        if !matches_kind {
            continue;
        }
        let target = internal_target(&tag)
            .filter(|target| valid_part_target(directory, target))
            .ok_or_else(invalid)?;
        let part = normalize_part(directory, &target);
        if id.trim().is_empty() || archive.index_for_name(&part).is_none() {
            return Err(invalid());
        }
        targets.insert(id, part);
    }
}

// The worksheet relationship owns the Pivot. Some producers also list the
// relationship IDs in the worksheet, which must agree with the package.
fn validate_pivot_declarations(
    xml: &str,
    outputs: &BTreeMap<String, String>,
) -> Result<(), String> {
    let mut reader = NsReader::from_str(xml);
    reader.config_mut().expand_empty_elements = true;
    let (_, _, Event::Start(parent)) =
        worksheet_section(&mut reader, b"pivotTableParts", |_| false)?
    else {
        return Ok(());
    };
    check_pivot_attributes(&reader, &parent)?;
    let mut declared = HashSet::new();
    visit_worksheet_parts(&mut reader, &parent, b"pivotTablePart", |_, _, id| {
        if !id.is_some_and(|id| outputs.contains_key(&id) && declared.insert(id)) {
            return Err("invalid Pivot package: output relationship".to_owned());
        }
        Ok(())
    })?;
    let wrong_count = event_attribute(&parent, b"count")
        .is_some_and(|count| count.parse::<usize>().ok() != Some(declared.len()));
    let duplicate = matches!(
        next_spreadsheet_tag(&mut reader, |name| name == b"pivotTableParts")?.1,
        Event::Start(_)
    );
    if wrong_count || duplicate || (declared.is_empty() && !outputs.is_empty()) {
        return Err("invalid Pivot package: output relationship".to_owned());
    }
    Ok(())
}

fn pivot_cache_parts(
    workbook: &str,
    mut relationships: BTreeMap<String, String>,
) -> Result<BTreeMap<String, String>, String> {
    let mut reader = NsReader::from_str(workbook);
    reader.config_mut().expand_empty_elements = true;
    let mut parts = BTreeMap::new();
    let invalid = "invalid Pivot package: cache relationship";
    if let (_, _, Event::Start(parent)) =
        spreadsheet_section(&mut reader, "workbook", b"pivotCaches", |_| false)?
    {
        check_pivot_attributes(&reader, &parent)?;
        visit_worksheet_parts(&mut reader, &parent, b"pivotCache", |_, tag, id| {
            let id = id.ok_or(invalid)?;
            let part = relationships.remove(&id).ok_or(invalid)?;
            let cache_id = event_attribute(tag, b"cacheId")
                .filter(|id| !id.is_empty())
                .ok_or("invalid Pivot package: cache id")?;
            if parts.insert(cache_id, part).is_some() {
                return Err("invalid Pivot package: duplicate cache id".to_owned());
            }
            Ok(())
        })?;
        finish_pivot_parent(&mut reader, "pivotCaches")?;
    }
    if !relationships.is_empty() {
        return Err(invalid.to_owned());
    }
    Ok(parts)
}

pub(crate) struct PivotDefinition<'a> {
    cache_id: String,
    pub output_range: BlockBounds,
    pub location: BytesStart<'a>,
    pub location_start: usize,
}

fn pivot_bounds(sheet: usize, range: &str) -> Result<BlockBounds, String> {
    let (first_row, first_column, last_row, last_column) =
        cell_range(range).map_err(|error| error.to_string())?;
    Ok(BlockBounds {
        sheet,
        first_row,
        first_column,
        last_row,
        last_column,
    })
}

pub(crate) fn pivot_definition(xml: &str, sheet: usize) -> Result<PivotDefinition<'_>, String> {
    let mut reader = NsReader::from_str(xml);
    let (_, root) = pivot_root(&mut reader, "pivotTableDefinition", SPREADSHEET_NAMESPACES)?;
    let cache_id =
        event_attribute(&root, b"cacheId").ok_or("invalid Pivot package: table cache")?;
    let (start, Event::Start(location)) =
        next_spreadsheet_tag(&mut reader, |name| name == b"location")?
    else {
        return Err("invalid Pivot package: output range".to_owned());
    };
    let range = event_attribute(&location, b"ref").ok_or("invalid Pivot package: output range")?;
    check_pivot_attributes(&reader, &location)?;
    reader
        .read_to_end(location.name())
        .map_err(|_| "invalid Pivot package: incomplete table definition")?;
    finish_pivot_parent(&mut reader, "location")?;
    check_pivot_eof(&mut reader)?;
    Ok(PivotDefinition {
        cache_id,
        output_range: pivot_bounds(sheet, &range)?,
        location,
        location_start: start + 1,
    })
}

pub fn read_pivots(
    bytes: &[u8],
    worksheets: &[String],
    sheet_parts: &[String],
) -> Result<Vec<PivotData>, String> {
    let mut archive = ZipArchive::new(Cursor::new(bytes)).map_err(|error| error.to_string())?;
    let content_types = zip_text(&mut archive, "[Content_Types].xml")?;
    let workbook_xml = zip_text(&mut archive, "xl/workbook.xml")?;
    let parts = RelationshipParts::new(&archive);
    let relationships = pivot_relationships(
        &mut archive,
        &parts,
        "xl/workbook.xml",
        "pivotCacheDefinition",
    )?
    .unwrap_or_default();
    // A definition has one owner. Multiple tables may use the same cache ID,
    // and different caches may reference the same records part.
    let mut definitions = HashSet::new();
    let mut caches = HashMap::new();
    for (cache_id, cache_part) in pivot_cache_parts(&workbook_xml, relationships)? {
        if !definitions.insert(cache_part.clone()) {
            return Err("invalid Pivot package: duplicate cache definition".to_owned());
        }
        if !has_content_type(
            &content_types,
            &cache_part,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.pivotCacheDefinition+xml",
        )? {
            return Err(String::from("invalid Pivot package: cache content type"));
        }
        let cache_xml = zip_text(&mut archive, &cache_part)?;
        let tags = pivot_cache_tags(&cache_xml)?;
        let source = tags.source;
        let source_table = event_attribute(&source, b"name");
        let source_range = match (
            event_attribute(&source, b"sheet"),
            event_attribute(&source, b"ref"),
        ) {
            (Some(sheet), Some(range)) => {
                let sheet = worksheets
                    .iter()
                    .position(|name| name == &sheet)
                    .ok_or_else(|| String::from("invalid Pivot package: source sheet"))?;
                Some(pivot_bounds(sheet, &range)?)
            }
            _ => None,
        };
        if source_table.is_none() && source_range.is_none() {
            return Err(String::from("invalid Pivot package: worksheet source"));
        }
        let records = pivot_relationships(&mut archive, &parts, &cache_part, "pivotCacheRecords")?
            .unwrap_or_default();
        if tags.records_id.is_some_and(|id| !records.contains_key(&id)) {
            return Err("invalid Pivot package: records relationship".to_owned());
        }
        let cache_records = records.into_values().collect::<Vec<_>>();
        for records_part in &cache_records {
            if !has_content_type(
                &content_types,
                records_part,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.pivotCacheRecords+xml",
            )? {
                return Err(String::from("invalid Pivot package: records content type"));
            }
            zip_text(&mut archive, records_part)?;
        }
        caches.insert(
            cache_id,
            (source_table, source_range, cache_part, cache_records),
        );
    }
    let mut pivots = Vec::new();
    let mut used_caches = HashSet::new();
    for (output_sheet, sheet_part) in sheet_parts.iter().enumerate() {
        let sheet_xml = zip_text(&mut archive, sheet_part)?;
        let outputs = pivot_relationships(&mut archive, &parts, sheet_part, "pivotTable")?
            .unwrap_or_default();
        validate_pivot_declarations(&sheet_xml, &outputs)?;
        for table_part in outputs.into_values() {
            if !definitions.insert(table_part.clone()) {
                return Err("invalid Pivot package: duplicate table definition".to_owned());
            }
            let table_xml = zip_text(&mut archive, &table_part)?;
            if !has_content_type(
                &content_types,
                &table_part,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.pivotTable+xml",
            )? {
                return Err(String::from("invalid Pivot package: table content type"));
            }
            let PivotDefinition {
                cache_id,
                output_range,
                ..
            } = pivot_definition(&table_xml, output_sheet)?;
            let (source_table, source_range, cache_part, cache_records) = caches
                .get(&cache_id)
                .ok_or_else(|| String::from("invalid Pivot package: table cache"))?;
            if let Some(linked) =
                pivot_relationships(&mut archive, &parts, &table_part, "pivotCacheDefinition")?
            {
                if linked.len() != 1 || linked.values().next() != Some(cache_part) {
                    return Err("invalid Pivot package: table cache relationship".to_owned());
                }
            }
            used_caches.insert(cache_id);
            pivots.push(PivotData {
                source_table: source_table.clone(),
                source_renamed: false,
                source_range: *source_range,
                output_range,
                cache_part: cache_part.clone(),
                cache_records: cache_records.clone(),
                table_part,
            });
        }
    }
    if used_caches.len() != caches.len() {
        return Err(String::from("invalid Pivot package: missing output"));
    }
    Ok(pivots)
}

fn has_content_type(xml: &str, part: &str, content_type: &str) -> Result<bool, String> {
    let mut reader = NsReader::from_str(xml);
    let expected = format!("/{part}");
    let extension = part
        .rsplit('/')
        .next()
        .and_then(|name| name.rsplit_once('.'))
        .map(|(_, ext)| ext);
    let mut by_extension = false;
    loop {
        let tag = match next_content_type_tag(&mut reader)?.1 {
            Event::Start(tag) | Event::Empty(tag) => tag,
            Event::Eof => return Ok(by_extension),
            _ => continue,
        };
        let matches_mime = || {
            check_pivot_attributes(&reader, &tag)?;
            Ok(event_attribute(&tag, b"ContentType")
                .is_some_and(|mime| mime.eq_ignore_ascii_case(content_type)))
        };
        match tag.local_name().as_ref() {
            b"Override"
                if event_attribute(&tag, b"PartName")
                    .is_some_and(|name| name.eq_ignore_ascii_case(&expected)) =>
            {
                return matches_mime();
            }
            b"Default"
                if event_attribute(&tag, b"Extension").is_some_and(|value| {
                    extension.is_some_and(|ext| value.eq_ignore_ascii_case(ext))
                }) =>
            {
                by_extension = matches_mime()?;
            }
            _ => {}
        }
    }
}

#[cfg(test)]
mod pivot_tests {
    use std::io::{Cursor, Write};

    use zip::write::SimpleFileOptions;
    use zip::ZipWriter;

    fn package() -> Vec<u8> {
        let mut archive = ZipWriter::new(Cursor::new(Vec::new()));
        let files = [
            ("[Content_Types].xml", "<Types><Override PartName=\"/xl/pivotCache/pivotCacheDefinition1.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.pivotCacheDefinition+xml\"/><Override PartName=\"/xl/pivotCache/pivotCacheRecords1.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.pivotCacheRecords+xml\"/><Override PartName=\"/xl/pivotTables/pivotTable1.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.pivotTable+xml\"/></Types>") ,
            ("xl/workbook.xml", "<workbook><pivotCaches><pivotCache cacheId=\"1\" r:id=\"rCache\"/></pivotCaches></workbook>") ,
            ("xl/_rels/workbook.xml.rels", "<Relationships><Relationship Id=\"rCache\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/pivotCacheDefinition\" Target=\"pivotCache/pivotCacheDefinition1.xml\"/></Relationships>") ,
            ("xl/pivotCache/pivotCacheDefinition1.xml", "<pivotCacheDefinition><cacheSource><worksheetSource sheet=\"Input\" ref=\"A1:B2\"/></cacheSource></pivotCacheDefinition>") ,
            ("xl/pivotCache/_rels/pivotCacheDefinition1.xml.rels", "<Relationships><Relationship Id=\"rRecords\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/pivotCacheRecords\" Target=\"pivotCacheRecords1.xml\"/></Relationships>") ,
            ("xl/pivotCache/pivotCacheRecords1.xml", "<pivotCacheRecords/>") ,
            ("xl/worksheets/sheet1.xml", "<worksheet/>") ,
            ("xl/worksheets/sheet2.xml", "<worksheet><pivotTableParts><pivotTablePart r:id=\"rPivot\"/></pivotTableParts></worksheet>") ,
            ("xl/worksheets/_rels/sheet2.xml.rels", "<Relationships><Relationship Id=\"rPivot\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/pivotTable\" Target=\"../pivotTables/pivotTable1.xml\"/></Relationships>") ,
            ("xl/pivotTables/pivotTable1.xml", "<pivotTableDefinition cacheId=\"1\"><location ref=\"D4:F8\"/></pivotTableDefinition>") ,
        ];
        for (name, content) in files {
            archive
                .start_file(name, SimpleFileOptions::default())
                .unwrap();
            archive.write_all(content.as_bytes()).unwrap();
        }
        archive.finish().unwrap().into_inner()
    }

    #[test]
    fn reads_pivot_metadata_without_python() {
        let sheets = ["Input".to_owned(), "Summary".to_owned()];
        let parts = [
            "xl/worksheets/sheet1.xml".to_owned(),
            "xl/worksheets/sheet2.xml".to_owned(),
        ];
        let pivots = super::read_pivots(&package(), &sheets, &parts).unwrap();
        assert_eq!(pivots.len(), 1);
        assert_eq!(
            pivots[0].source_range,
            Some(super::BlockBounds {
                sheet: 0,
                first_row: 0,
                first_column: 0,
                last_row: 1,
                last_column: 1,
            })
        );
        assert_eq!(
            pivots[0].output_range,
            super::BlockBounds {
                sheet: 1,
                first_row: 3,
                first_column: 3,
                last_row: 7,
                last_column: 5,
            }
        );
        assert_eq!(
            pivots[0].cache_records,
            ["xl/pivotCache/pivotCacheRecords1.xml"]
        );
    }
}

pub fn write_error_cells(
    bytes: Vec<u8>,
    errors: &[(usize, usize, usize, &str)],
) -> Result<Vec<u8>, String> {
    if errors.is_empty() {
        return Ok(bytes);
    }

    let mut archive = ZipArchive::new(Cursor::new(bytes)).map_err(|error| error.to_string())?;
    let mut output = ZipWriter::new(ZipBuffer::default());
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
        classic_zip::write_part(&mut output, &name, &[&contents])?;
    }
    classic_zip::finish(output)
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

#[cfg(test)]
mod error_writer_tests {
    use std::io::{Cursor, Read, Write};

    use zip::write::SimpleFileOptions;
    use zip::{ZipArchive, ZipWriter};

    #[test]
    fn writes_excel_error_cell_without_python() {
        let mut archive = ZipWriter::new(Cursor::new(Vec::new()));
        archive
            .start_file("xl/worksheets/sheet1.xml", SimpleFileOptions::default())
            .unwrap();
        archive.write_all(b"<worksheet><sheetData><row r=\"1\"><c r=\"A1\" s=\"3\"><v>1</v></c></row></sheetData></worksheet>").unwrap();
        let bytes = archive.finish().unwrap().into_inner();
        let bytes = super::write_error_cells(bytes, &[(0, 0, 0, "#REF!")]).unwrap();
        let mut archive = ZipArchive::new(Cursor::new(bytes)).unwrap();
        let mut xml = String::new();
        archive
            .by_name("xl/worksheets/sheet1.xml")
            .unwrap()
            .read_to_string(&mut xml)
            .unwrap();
        assert!(xml.contains("<c r=\"A1\" s=\"3\" t=\"e\"><v>#REF!</v></c>"));
    }
}

pub(crate) const STYLES_PART: &str = "xl/styles.xml";
pub(crate) const STYLES_MIME: &str =
    "application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml";
const SHARED_STRINGS_PART: &str = "xl/sharedStrings.xml";

#[derive(Default)]
struct SharedStrings {
    values: Vec<String>,
    needs_normalization: bool,
}

fn read_shared_strings<R: Read + std::io::Seek>(
    archive: &mut ZipArchive<R>,
    part: Option<&str>,
) -> Result<SharedStrings, String> {
    let Some(part) = part else {
        return Ok(SharedStrings::default());
    };
    // Ordinary open has already checked XML depth for the entire package.
    parse_shared_strings(&zip_text(archive, part)?, usize::MAX)
}

fn parse_shared_strings(xml: &str, max_depth: usize) -> Result<SharedStrings, String> {
    let mut table = SharedStrings::default();
    let mut reader = NsReader::from_str(xml);
    reader.config_mut().expand_empty_elements = true;
    let mut value = String::new();
    let mut run = String::new();
    let mut depth = 0usize;
    let mut ignored_depth = 0usize;
    let mut root_seen = false;
    let mut in_text = false;
    loop {
        match reader.read_event().map_err(|error| error.to_string())? {
            // Ignore phonetic hints and extensions as values, but still check
            // their XML text because edits preserve the original part.
            Event::End(_) if ignored_depth != 0 => ignored_depth -= 1,
            Event::Start(tag) => {
                // Empty elements expand to Start/End. Count every level before
                // filtering out phonetic hints, extensions or unknown namespaces.
                if depth + ignored_depth >= max_depth {
                    return Err("XML exceeds nesting depth limit".to_owned());
                }
                for attribute in tag.attributes() {
                    attribute
                        .map_err(|error| format!("sharedStrings: {error}"))?
                        .decode_and_unescape_value(reader.decoder())
                        .map_err(|error| format!("sharedStrings: {error}"))?;
                }
                if ignored_depth != 0 {
                    ignored_depth += 1;
                    continue;
                }
                let name = tag.local_name();
                let spreadsheet = matches_namespace(&reader, &tag, SPREADSHEET_NAMESPACES);
                if depth == 0 {
                    if root_seen || !spreadsheet || name.as_ref() != b"sst" {
                        return Err("invalid sharedStrings root".to_owned());
                    }
                    root_seen = true;
                }
                if spreadsheet
                    && matches!(
                        (depth, name.as_ref()),
                        (0, b"sst") | (1, b"si") | (2, b"r") | (2 | 3, b"t")
                    )
                {
                    table.needs_normalization |=
                        tag.name().as_ref() != name.as_ref() || name.as_ref() == b"r";
                    depth += 1;
                    in_text = name.as_ref() == b"t";
                } else {
                    table.needs_normalization = true;
                    ignored_depth = 1;
                }
            }
            Event::Text(event) => {
                let text = event
                    .unescape()
                    .map_err(|error| format!("sharedStrings: {error}"))?;
                if in_text && ignored_depth == 0 {
                    run.push_str(&text);
                } else if depth == 0 && !text.trim().is_empty() {
                    return Err("invalid text outside sharedStrings".to_owned());
                }
            }
            Event::CData(_) if depth == 0 => {
                return Err("invalid CDATA outside sharedStrings".to_owned());
            }
            Event::CData(event) if in_text && ignored_depth == 0 => {
                table.needs_normalization = true;
                run.push_str(&String::from_utf8_lossy(event.as_ref()))
            }
            Event::End(event) => {
                depth -= 1;
                if in_text {
                    value.push_str(&decode_xstring(&run));
                    run.clear();
                }
                in_text = false;
                if event.local_name().as_ref() == b"si" {
                    table.needs_normalization |= value.is_empty();
                    table.values.push(std::mem::take(&mut value));
                }
            }
            Event::Eof if root_seen && depth == 0 => return Ok(table),
            Event::Eof => return Err("incomplete sharedStrings root".to_owned()),
            _ => {}
        }
    }
}

fn shared_string_index(value: &str, count: usize) -> Result<usize, &'static str> {
    let index = value
        .parse::<usize>()
        .map_err(|_| "invalid shared string index")?;
    if index >= count {
        return Err("shared string index out of range");
    }
    Ok(index)
}

fn read_shared_index<R: std::io::BufRead>(
    reader: &mut NsReader<R>,
    buffer: &mut Vec<u8>,
    depth: &mut XmlDepth,
    has_index: bool,
) -> Result<(usize, String), BatchScanError> {
    if has_index {
        return Err("duplicate shared string index".to_owned().into());
    }
    let mut text = String::new();
    loop {
        let start = xml_offset(reader.buffer_position());
        match depth.next(reader, buffer)? {
            Event::Text(event) => {
                text.push_str(&event.unescape().map_err(|error| error.to_string())?)
            }
            Event::CData(event) => text.push_str(&String::from_utf8_lossy(event.as_ref())),
            Event::Comment(_) | Event::PI(_) => {}
            Event::End(_) => return Ok((start, text)),
            _ => return Err("invalid shared string index".to_owned().into()),
        }
    }
}

// One SpreadsheetML escape can span XML text and CDATA in a single t,
// but two runs must never complete one another's escapes.
#[derive(Default)]
struct InlineString {
    value: String,
    needs_normalization: bool,
}

fn read_inline_string<R: std::io::BufRead>(
    reader: &mut NsReader<R>,
    buffer: &mut Vec<u8>,
    depth: &mut XmlDepth,
) -> Result<InlineString, BatchScanError> {
    let mut inline = InlineString::default();
    let mut run = String::new();
    let mut in_text = false;
    let mut in_run = false;
    loop {
        match depth.next(reader, buffer)? {
            Event::Start(tag) => {
                let spreadsheet = matches_namespace(reader, &tag, SPREADSHEET_NAMESPACES);
                match tag.local_name().as_ref() {
                    b"r" if spreadsheet && !in_text && !in_run => {
                        in_run = true;
                        inline.needs_normalization = true;
                    }
                    b"t" if spreadsheet && !in_text => in_text = true,
                    _ => {
                        depth.skip(reader, buffer)?;
                    }
                }
            }
            Event::Text(text) if in_text => {
                run.push_str(&text.unescape().map_err(|error| error.to_string())?);
            }
            Event::CData(text) if in_text => {
                inline.needs_normalization = true;
                run.push_str(&String::from_utf8_lossy(text.as_ref()));
            }
            Event::End(tag) => match tag.local_name().as_ref() {
                b"t" => {
                    inline.value.push_str(&decode_xstring(&run));
                    run.clear();
                    in_text = false;
                }
                b"r" => in_run = false,
                b"is" => return Ok(inline),
                _ => {}
            },
            Event::Eof => return Err("incomplete inline string".to_owned().into()),
            _ => {}
        }
    }
}

// Calamine indexes the shared string table directly and ignores CDATA in f and v.
// Exclude extensions and normalize cell content only in the reader's copy.
fn calamine_worksheet(xml: &str, sheet: &str, count: usize) -> Result<Option<String>, String> {
    // quick-xml reports offsets after the BOM.
    let xml = xml.strip_prefix('\u{feff}').unwrap_or(xml);
    let mut reader = NsReader::from_str(xml);
    reader.config_mut().expand_empty_elements = true;
    // This pass runs only after full package validation.
    let mut depth = XmlDepth::new(usize::MAX);
    let message = |error| match error {
        BatchScanError::Io(message) | BatchScanError::Value(message) => message,
    };
    let mut output = String::new();
    let mut copied = 0;
    let mut path = SheetDataPath::default();
    let mut shared_cell: Option<BytesStart<'_>> = None;
    let mut has_index = false;
    let mut buffer = Vec::new();
    loop {
        let start = xml_offset(reader.buffer_position());
        let event = reader.read_event().map_err(|error| error.to_string())?;
        if let Event::Start(tag) = &event {
            if path.skip_element(&reader, tag, shared_cell.is_some()) {
                skip_xml_element(&mut reader)?;
                output.push_str(&xml[copied..start]);
                copied = xml_offset(reader.buffer_position());
                continue;
            }
            if path.depth == 4 && path.matched == 4 && tag.local_name().as_ref() == b"is" {
                let inline =
                    read_inline_string(&mut reader, &mut buffer, &mut depth).map_err(message)?;
                if inline.needs_normalization {
                    output.push_str(&xml[copied..start]);
                    output.push_str("<is>");
                    output.push_str(&inline_text(&inline.value));
                    output.push_str("</is>");
                    copied = xml_offset(reader.buffer_position());
                }
                continue;
            }
            if let Some(cell) = &shared_cell {
                if path.depth == 4 && tag.local_name().as_ref() == b"v" {
                    let start = xml_offset(reader.buffer_position());
                    let failure = |error: &str| {
                        let address = event_attribute(cell, b"r").unwrap_or_default();
                        format!("{sheet}!{address}: {error}")
                    };
                    let (end, text) =
                        read_shared_index(&mut reader, &mut buffer, &mut depth, has_index)
                            .map_err(|error| failure(&message(error)))?;
                    shared_string_index(&text, count).map_err(failure)?;
                    if xml[start..end] != text {
                        output.push_str(&xml[copied..start]);
                        output.push_str(&text);
                        copied = end;
                    }
                    has_index = true;
                    continue;
                }
            }
        }
        if !path.includes(&event) {
            continue;
        }
        match event {
            Event::Start(tag)
                if tag.local_name().as_ref() == b"c"
                    && event_attribute(&tag, b"t").as_deref() == Some("s") =>
            {
                shared_cell = Some(tag);
                has_index = false;
            }
            Event::End(tag) if tag.local_name().as_ref() == b"c" => {
                if let Some(cell) = shared_cell.take().filter(|_| !has_index) {
                    let address = event_attribute(&cell, b"r").unwrap_or_default();
                    return Err(format!("{sheet}!{address}: missing shared string index"));
                }
            }
            Event::CData(text) => {
                output.push_str(&xml[copied..start]);
                output.push_str(&xml_escape(&String::from_utf8_lossy(text.as_ref())));
                copied = xml_offset(reader.buffer_position());
            }
            Event::Eof => break,
            _ => {}
        }
    }
    if copied == 0 {
        return Ok(None);
    }
    output.push_str(&xml[copied..]);
    Ok(Some(output))
}

// Calamine infers the sheet type from its ZIP directory. Give it conventional
// names only for reading values, keeping the original parts for metadata and edits.
fn calamine_package(
    archive: &mut ZipArchive<Cursor<&[u8]>>,
    sheets: &WorkbookSheets,
    shared_strings: &[String],
    normalized_sheets: &HashMap<usize, String>,
) -> zip::result::ZipResult<Vec<u8>> {
    let mut output = ZipWriter::new(Cursor::new(Vec::new()));
    if let Some(path) = &sheets.styles_part {
        output.raw_copy_file_rename(archive.by_name(path)?, STYLES_PART)?;
    }
    // Calamine skips empty si and loses CDATA. Give it one plain t per index.
    if !shared_strings.is_empty() {
        output.start_file(SHARED_STRINGS_PART, SimpleFileOptions::default())?;
        write!(output, r#"<sst xmlns="{MAIN_NS}">"#)?;
        for value in shared_strings {
            write!(output, "<si>{}</si>", inline_text(value))?;
        }
        output.write_all(b"</sst>")?;
    }
    let mut workbook = format!(
        r#"<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><workbookPr date1904="{}"/><sheets>"#,
        u8::from(sheets.date_1904)
    );
    let mut relationships = String::from(
        r#"<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">"#,
    );
    for (index, (name, part)) in sheets.names.iter().zip(&sheets.parts).enumerate() {
        let id = index + 1;
        let alias = format!("xl/worksheets/sheet{id}.xml");
        if let Some(xml) = normalized_sheets.get(&index) {
            output.start_file(alias, SimpleFileOptions::default())?;
            output.write_all(xml.as_bytes())?;
        } else {
            output.raw_copy_file_rename(archive.by_name(part)?, alias)?;
        }
        workbook.push_str(&format!(
            r#"<sheet name="{}" sheetId="{id}" r:id="rId{id}"/>"#,
            xml_escape_attribute(name)
        ));
        relationships.push_str(&format!(
            r#"<Relationship Id="rId{id}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{id}.xml"/>"#
        ));
    }
    workbook.push_str("</sheets></workbook>");
    relationships.push_str("</Relationships>");
    output.start_file("xl/workbook.xml", SimpleFileOptions::default())?;
    output.write_all(workbook.as_bytes())?;
    output.start_file("xl/_rels/workbook.xml.rels", SimpleFileOptions::default())?;
    output.write_all(relationships.as_bytes())?;
    Ok(output.finish()?.into_inner())
}

#[derive(Clone, Copy)]
enum DateFormat {
    Date,
    DateTime,
}

#[derive(Clone, Copy, Default)]
struct DateFormats {
    positive: Option<DateFormat>,
    zero: Option<DateFormat>,
}

fn date_formats(code: &str) -> DateFormats {
    let mut sections = [(false, false); 3];
    let mut section = 0;
    let mut chars = code.chars().peekable();
    while let Some(token) = chars.next() {
        match token {
            // Conditions override Excel's positional sections. Keep the raw
            // number rather than guessing which condition applies.
            '[' if matches!(chars.peek(), Some('<' | '>' | '=')) => return DateFormats::default(),
            '"' | '[' => {
                let end = if token == '"' { '"' } else { ']' };
                chars.find(|&ch| ch == end);
            }
            '\\' | '_' | '*' => {
                chars.next();
            }
            ';' if section == 2 => break,
            ';' => section += 1,
            'y' | 'Y' | 'd' | 'D' => sections[section].0 = true,
            'h' | 'H' | 's' | 'S' => sections[section].1 = true,
            _ => {}
        }
    }
    let classify = |(has_date, has_time)| match (has_date, has_time) {
        (true, true) => Some(DateFormat::DateTime),
        (true, false) => Some(DateFormat::Date),
        _ => None,
    };
    let positive = classify(sections[0]);
    DateFormats {
        positive,
        zero: if section == 2 {
            classify(sections[2])
        } else {
            positive
        },
    }
}

fn calamine_cell_value(
    cell: &DataRef<'_>,
    date_1904: bool,
    style: Option<&StyleData>,
) -> Option<CellValue> {
    // Calamine can expose the same serial as a float or a datetime depending
    // on how the number format was encoded in styles.xml.
    let serial = match cell {
        #[expect(
            clippy::cast_precision_loss,
            reason = "Excel numeric cells and serial dates use double precision"
        )]
        DataRef::Int(value) => *value as f64,
        DataRef::Float(value) => *value,
        DataRef::DateTime(value) => value.as_f64(),
        DataRef::String(value) => return Some(CellValue::Text(decode_xstring(value))),
        DataRef::SharedString(value) => return Some(CellValue::Text(decode_xstring(value))),
        DataRef::Bool(value) => return Some(CellValue::Boolean(*value)),
        DataRef::Error(value) => {
            return excel_error_from_code(&value.to_string()).map(CellValue::Error)
        }
        DataRef::Empty | DataRef::DateTimeIso(_) | DataRef::DurationIso(_) => return None,
    };
    let formats = style
        .map(|style| date_formats(&style.number_format))
        .unwrap_or_default();
    Some(match formatted_datetime(serial, date_1904, formats) {
        Some((DateFormat::Date, datetime)) => CellValue::Date(datetime.date),
        Some((DateFormat::DateTime, datetime)) => CellValue::DateTime(datetime),
        None => CellValue::Number(serial),
    })
}

fn read_workbook(bytes: &[u8]) -> Result<OpenedWorkbook<OoxmlMetadata>, String> {
    let mut archive = ZipArchive::new(Cursor::new(bytes)).map_err(|error| error.to_string())?;
    let workbook_xml = zip_text(&mut archive, "xl/workbook.xml")?;
    let sheets = workbook_sheets(&mut archive, &workbook_xml)?;
    let date_1904 = sheets.date_1904;
    let shared_strings = read_shared_strings(&mut archive, sheets.shared_strings_part.as_deref())?;
    let string_count = shared_strings.values.len();
    let mut normalized_sheets = HashMap::new();
    for (index, (name, part)) in sheets.names.iter().zip(&sheets.parts).enumerate() {
        let xml = zip_text(&mut archive, part)?;
        if let Some(checked) = calamine_worksheet(&xml, name, string_count)? {
            normalized_sheets.insert(index, checked);
        }
    }
    let mut unmapped_cells = HashMap::new();
    let blank = |position: Position| UnmappedCell {
        source_row: position.1,
        has_value: false,
    };
    let ids = read_cell_metadata(bytes, &sheets.parts, |position| {
        unmapped_cells.insert(position, blank(position));
    })?;
    let (source_styles, source_style_ids, source_xfs) =
        read_direct_styles(bytes, &mut archive, &sheets, ids)?;
    let aliases;
    let source = if sheets.needs_aliases
        || shared_strings.needs_normalization
        || !normalized_sheets.is_empty()
    {
        aliases = calamine_package(
            &mut archive,
            &sheets,
            &shared_strings.values,
            &normalized_sheets,
        )
        .map_err(|error| error.to_string())?;
        aliases.as_slice()
    } else {
        bytes
    };
    drop(shared_strings);
    let worksheets = sheets.names;
    let parts = sheets.parts;
    let mut workbook = Xlsx::new(Cursor::new(source)).map_err(|error| error.to_string())?;
    let mut values = HashMap::new();
    let mut column_widths = HashMap::new();
    let mut row_heights = HashMap::new();
    let mut row_attribute_sources = HashMap::new();
    let mut freeze_panes = HashMap::new();
    let mut merges = Vec::new();

    let mut formula_caches = HashMap::new();
    let mut formula_groups_pending = false;
    let mut grouped_links = HashMap::new();
    let relationship_parts = RelationshipParts::new(&archive);
    for (worksheet, name) in worksheets.iter().enumerate() {
        // Calamine's range APIs allocate the whole rectangle between occupied cells.
        let has_sheet_data = match workbook.worksheet_cells_reader(name) {
            Ok(mut cells) => {
                while let Some(cell) = cells.next_cell().map_err(|error| error.to_string())? {
                    let (row, column) = cell.get_position();
                    let position = (worksheet, row as usize, column as usize);
                    let style = source_styles.get(&position);
                    if let Some(value) = calamine_cell_value(cell.get_value(), date_1904, style) {
                        values.insert(position, value);
                    } else if let DataRef::DateTimeIso(text) | DataRef::DurationIso(text) =
                        cell.get_value()
                    {
                        unmapped_cells.insert(
                            position,
                            UnmappedCell {
                                source_row: position.1,
                                has_value: !text.is_empty(),
                            },
                        );
                    }
                }
                true
            }
            Err(calamine::XlsxError::NotAWorksheet(_)) => false,
            Err(error) => return Err(error.to_string()),
        };

        let part = &parts[worksheet];
        let (mut xml, normalized) = match normalized_sheets.remove(&worksheet) {
            Some(xml) => (xml, true),
            None => (zip_text(&mut archive, part)?, false),
        };
        let formulas = read_source_values(
            &xml,
            worksheet,
            name,
            &mut values,
            &mut formula_caches,
            |position| {
                unmapped_cells
                    .entry(position)
                    .or_insert_with(|| blank(position));
            },
        )?;
        formula_groups_pending |= formulas.any;
        if formulas.shared {
            // calamine expands shared references before we can validate their bounds.
            // Read all expressions on this sheet together, leaving group metadata lazy.
            read_sheet_formulas(
                &xml,
                worksheet,
                &worksheets,
                FormulaTarget::Expressions(&mut values),
            )?;
        } else if has_sheet_data && formulas.any {
            let mut cells = workbook
                .worksheet_cells_reader(name)
                .map_err(|error| error.to_string())?;
            while let Some(cell) = cells.next_formula().map_err(|error| error.to_string())? {
                let formula = cell.get_value();
                if !formula.is_empty() {
                    let (row, column) = cell.get_position();
                    values.insert(
                        (worksheet, row as usize, column as usize),
                        CellValue::Formula(formula_expression(formula.clone())),
                    );
                }
            }
        }

        // Metadata always comes from the original part. Release Calamine's
        // temporary XML before inflating the original if normalization was needed.
        if normalized {
            drop(xml);
            xml = zip_text(&mut archive, part)?;
        }
        for (bounds, target) in
            read_sheet_links(&mut archive, &relationship_parts, part, worksheet, &xml)?
        {
            let position = (worksheet, bounds.first_row, bounds.first_column);
            // A link can cover a formula or a value only present in the source XML.
            // Keep the underlying content separate, even for a single-cell link.
            let keep_value = matches!(values.get(&position), Some(CellValue::Formula(_)))
                || unmapped_cells
                    .get(&position)
                    .is_some_and(|cell| cell.has_value);
            if keep_value
                || bounds.first_row != bounds.last_row
                || bounds.first_column != bounds.last_column
            {
                grouped_links.insert(
                    position,
                    GroupedLink {
                        target: target.clone(),
                        areas: vec![bounds],
                    },
                );
            }
            if !keep_value {
                values.insert(position, link_cell(target, values.get(&position)));
            }
        }
        let (columns, rows, panes) = parse_layout_rows(&xml, |row| {
            row_attribute_sources.insert((worksheet, row), row);
        })?;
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
        merges.extend(parse_merges(&xml, worksheet)?);
    }

    // Formulas and hyperlinks were resolved after the XML cell scan.
    unmapped_cells.retain(|position, _| !values.contains_key(position));
    let (tables, table_metadata) =
        read_tables(bytes, &parts, &relationship_parts, &source_xfs.dxf_formats)?;
    let mut pivots = read_pivots(bytes, &worksheets, &parts)?;
    // Match Worksheet.table() while leaving the source XML spelling intact until a rename.
    for source in pivots
        .iter_mut()
        .filter_map(|pivot| pivot.source_table.as_mut())
    {
        if let Some(table) = tables
            .iter()
            .find(|table| table.name.eq_ignore_ascii_case(source))
        {
            source.clone_from(&table.name);
        }
    }
    let pivot_sources = pivots
        .iter()
        .filter_map(|pivot| pivot.source_table.clone())
        .collect();
    Ok(OpenedWorkbook {
        state: WorkbookState {
            dense: Default::default(),
            worksheets,
            date_1904,
            values,
            styles: HashMap::new(),
            source_styles,
            named_styles: HashMap::new(),
            column_widths,
            row_heights,
            freeze_panes,
            merges,
            tables,
            pivot_sources,
            formula_groups: Vec::new(),
            formula_caches,
            read_only: false,
            requires_commit: false,
            defaults: WorkbookDefaults::default(),
        },
        metadata: OoxmlMetadata {
            source_sheet_parts: parts,
            source_sheet_ids: sheets.sheet_ids,
            styles_part: sheets.styles_part,
            strict: sheets.strict,
            source_style_ids,
            source_xfs,
            unmapped_cells,
            grouped_links,
            row_attribute_sources,
            pivots,
            formula_groups_pending,
            tables: table_metadata,
            ..OoxmlMetadata::default()
        },
    })
}

fn read_direct_styles(
    bytes: &[u8],
    archive: &mut ZipArchive<Cursor<&[u8]>>,
    sheets: &WorkbookSheets,
    ids: CellStyleIds,
) -> Result<(DirectStyles, CellStyleIds, SourceXfs), String> {
    let Some(part) = &sheets.styles_part else {
        return Ok(Default::default());
    };
    let xml = read_styles_part(archive, part)?;
    let theme = read_theme_colors(bytes)?;
    let (styles, source_xfs) = read_style_definitions(&xml, &theme)?;
    let values = ids
        .iter()
        .filter_map(|(position, style_id)| {
            styles
                .get(*style_id)
                .cloned()
                .map(|style| (*position, style))
        })
        .collect();
    Ok((values, ids, source_xfs))
}

fn formatted_datetime(
    serial: f64,
    date_1904: bool,
    formats: DateFormats,
) -> Option<(DateFormat, DateTimeValue)> {
    let format = if serial == 0.0 {
        formats.zero
    } else {
        formats.positive
    }?;
    let datetime = serial_to_datetime(serial, date_1904)?;
    // A date-only format can hide a time that must survive edits.
    let kind = if datetime.hour == 0
        && datetime.minute == 0
        && datetime.second == 0
        && datetime.microsecond == 0
    {
        format
    } else {
        DateFormat::DateTime
    };
    Some((kind, datetime))
}

fn serial_to_datetime(serial: f64, date_1904: bool) -> Option<DateTimeValue> {
    if !serial.is_finite() {
        return None;
    }
    #[expect(
        clippy::cast_possible_truncation,
        reason = "floor separates days from time, the supported date range is checked below"
    )]
    let whole_days = serial.floor() as i64;
    if (!date_1904 && (whole_days == 60 || whole_days < 1)) || (date_1904 && whole_days < 0) {
        return None;
    }
    #[expect(
        clippy::cast_possible_truncation,
        reason = "a rounded fraction of a day fits in i64 microseconds"
    )]
    let microseconds = ((serial - serial.floor()) * 86_400_000_000.0).round() as i64;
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
        hour: u8::try_from(microseconds / 3_600_000_000).ok()?,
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

#[cfg(test)]
mod codec_tests {
    use std::borrow::Cow;
    use std::sync::Arc;

    use rust_xlsxwriter::{Formula, Workbook};
    use ruxcel_application::workbook_service::{OpenedWorkbook, WorkbookCodec};
    use ruxcel_domain::values::CellValue;

    use super::OoxmlCodec;

    #[test]
    fn reads_xlsx_into_domain_without_python() {
        let mut workbook = Workbook::new();
        workbook
            .add_worksheet()
            .set_name("Report")
            .unwrap()
            .write_string(0, 0, "Hello")
            .unwrap()
            .write_number(0, 1, 7.0)
            .unwrap();
        let bytes = workbook.save_to_buffer().unwrap();

        let opened = OoxmlCodec.read(Cow::Borrowed(&bytes)).unwrap();

        assert!(!opened.metadata.formula_groups_pending);
        assert_eq!(opened.state.worksheets, ["Report"]);
        assert!(matches!(
            opened.state.values.get(&(0, 0, 0)),
            Some(CellValue::Text(value)) if value == "Hello"
        ));
        assert!(matches!(
            opened.state.values.get(&(0, 0, 1)),
            Some(CellValue::Number(value)) if *value == 7.0
        ));
    }

    #[test]
    fn read_only_releases_the_shared_source_after_successful_hydration() {
        let mut workbook = Workbook::new();
        workbook
            .add_worksheet()
            .write_formula(0, 0, Formula::new("=1+1"))
            .unwrap();
        let bytes = workbook.save_to_buffer().unwrap();
        let pointer = bytes.as_ptr();
        let mut opened = OoxmlCodec.read(Cow::Owned(bytes)).unwrap();
        let mut read = OpenedWorkbook {
            state: opened.state.clone(),
            metadata: opened.metadata.clone(),
        };
        read.state.read_only = true;

        let origin = opened.metadata.origin.as_ref().unwrap();
        assert_eq!(origin.as_slice().as_ptr(), pointer);
        assert!(Arc::ptr_eq(origin, read.metadata.origin.as_ref().unwrap()));
        let part = std::mem::take(&mut read.metadata.source_sheet_parts[0]);
        assert!(OoxmlCodec
            .hydrate_formula_groups(&mut read.state, &mut read.metadata)
            .is_err());
        assert!(Arc::ptr_eq(origin, read.metadata.origin.as_ref().unwrap()));
        assert!(read.metadata.formula_groups_pending);
        read.metadata.source_sheet_parts[0] = part;
        OoxmlCodec
            .hydrate_formula_groups(&mut read.state, &mut read.metadata)
            .unwrap();
        assert!(read.metadata.origin.is_none());
        assert!(!read.metadata.formula_groups_pending);
        OoxmlCodec
            .hydrate_formula_groups(&mut read.state, &mut read.metadata)
            .unwrap();

        assert!(opened.metadata.formula_groups_pending);
        OoxmlCodec
            .hydrate_formula_groups(&mut opened.state, &mut opened.metadata)
            .unwrap();
        let retained = opened.metadata.origin.as_ref().unwrap();
        assert_eq!(retained.as_slice().as_ptr(), pointer);
        assert!(!opened.metadata.formula_groups_pending);
    }
}

pub fn validate_external_link(link: &LinkData) -> Result<(), DomainError> {
    if link.internal {
        return Ok(());
    }
    if link.url.contains(invalid_xml_character) {
        return Err(DomainError::new(
            "external link contains an invalid XML character",
        ));
    }
    if link.url.trim().is_empty() {
        return Err(DomainError::new("external link target is empty"));
    }
    Ok(())
}

fn validate_cell_values(
    state: &WorkbookState,
    metadata: &OoxmlMetadata,
) -> Result<(), DomainError> {
    for (pos @ (sheet, row, column), value) in state.dense.cells() {
        if let ruxcel_domain::dense::Scalar::Text(text) = value {
            if text.len() > 32_767
                && text.chars().count() > 32_767
                && !state.values.contains_key(&pos)
            {
                let name = &state.worksheets[sheet];
                let address = cell_reference(row, column);
                return Err(DomainError::new(format!(
                    "{name}!{address}: text exceeds 32,767 characters"
                )));
            }
        }
    }
    // Leave unmodified values in the source package untouched.
    let values = if metadata.origin.is_some() {
        &metadata.patches
    } else {
        &state.values
    };
    for (&(sheet, row, column), value) in values {
        let error = |message: &str| {
            let name = &state.worksheets[sheet];
            let address = cell_reference(row, column);
            DomainError::new(format!("{name}!{address}: {message}"))
        };
        let text = match value {
            CellValue::Text(text) => text,
            CellValue::Formula(expression) if expression.contains(invalid_xml_character) => {
                return Err(error("formula contains an invalid XML character"));
            }
            CellValue::Link(link) => {
                if link.internal && link.url.contains(invalid_xml_character) {
                    return Err(error("internal link contains an invalid XML character"));
                }
                // New internal locations include '#'. For external URLs the writer counts
                // the fragment separately and normalizes file paths.
                if link.url.chars().count() > 2_080
                    && (link.internal
                        || matches!(
                            rust_xlsxwriter::Worksheet::new().write_url(0, 0, link.url.as_str()),
                            Err(XlsxError::MaxUrlLengthExceeded)
                        ))
                {
                    return Err(error("URL exceeds 2,080 characters"));
                }
                link.display_text.as_ref().unwrap_or(&link.url)
            }
            _ => continue,
        };
        if text.chars().count() > 32_767 {
            return Err(error("text exceeds 32,767 characters"));
        }
    }
    Ok(())
}

fn writer_formula(value: &str) -> Formula {
    // rust_xlsxwriter strips leading '{' and trailing '}' independently.
    // Give it an outer pair to strip, leaving legacy {=...} syntax alone.
    let value = if !value.starts_with("{=") && (value.starts_with('{') || value.ends_with('}')) {
        Cow::Owned(format!("{{{value}}}"))
    } else {
        Cow::Borrowed(value)
    };
    // rust_xlsxwriter turns CR into a literal _x000D_.
    // Keep one LF per line break until the final XML pass.
    if value.contains('\r') {
        Formula::new(value.replace('\r', "\n"))
    } else {
        Formula::new(value.as_ref())
    }
}

fn xlsx_column(column: usize) -> Result<u16, DomainError> {
    u16::try_from(column).map_err(|_| DomainError::new("column exceeds worksheet bounds"))
}

fn xlsx_row(row: usize) -> Result<u32, DomainError> {
    u32::try_from(row).map_err(|_| DomainError::new("row exceeds worksheet bounds"))
}

fn build_xlsx(state: &WorkbookState) -> Result<XlsxWorkbook, DomainError> {
    let mut workbook = XlsxWorkbook::new();

    for (index, name) in state.worksheets.iter().enumerate() {
        let worksheet = workbook.add_worksheet();
        let sheet_error = |error: XlsxError| DomainError::new(format!("{name}: {error}"));
        let cell_error = |row, column, error: XlsxError| {
            DomainError::new(format!("{name}!{}: {error}", cell_reference(row, column)))
        };
        worksheet.set_name(name).map_err(sheet_error)?;
        for (&(sheet, column), &width) in &state.column_widths {
            if sheet == index {
                worksheet
                    .set_column_width(xlsx_column(column)?, width)
                    .map_err(sheet_error)?;
            }
        }
        for (&(sheet, row), &height) in &state.row_heights {
            if sheet == index {
                worksheet
                    .set_row_height(xlsx_row(row)?, height)
                    .map_err(sheet_error)?;
            }
        }
        if let Some(&(rows, columns)) = state.freeze_panes.get(&index) {
            worksheet
                .set_freeze_panes(xlsx_row(rows)?, xlsx_column(columns)?)
                .map_err(sheet_error)?;
        }
        // The writer omits blanks with Format::new(). Give them an explicit
        // format so write_worksheet_metadata can attach the final direct style.
        let blank_format = Format::new().set_num_format("General");
        let link_format = Format::new().set_hyperlink();
        for &(sheet, row, column) in state.styles.keys() {
            if sheet == index
                && matches!(
                    state.values.get(&(sheet, row, column)),
                    None | Some(CellValue::Blank)
                )
            {
                worksheet
                    .write_blank(xlsx_row(row)?, xlsx_column(column)?, &blank_format)
                    .map_err(|error| cell_error(row, column, error))?;
            }
        }
        for (&(worksheet_index, row, column), value) in &state.values {
            if worksheet_index == index {
                let styled = state.styles.contains_key(&(index, row, column));
                let invalid_cell = |error| cell_error(row, column, error);
                let (row, column) = (xlsx_row(row)?, xlsx_column(column)?);
                match value {
                    CellValue::Text(value) => worksheet.write_string(row, column, value),
                    CellValue::Number(value) => worksheet.write_number(row, column, *value),
                    CellValue::Boolean(value) => worksheet.write_boolean(row, column, *value),
                    CellValue::Blank => continue,
                    CellValue::Date(value) => {
                        let serial = date_to_serial(value, state.date_1904);
                        if styled {
                            worksheet.write_number(row, column, serial)
                        } else {
                            worksheet.write_with_format(
                                row,
                                column,
                                serial,
                                &Format::new().set_num_format("yyyy-mm-dd"),
                            )
                        }
                    }
                    CellValue::DateTime(value) => {
                        let serial = datetime_to_serial(value, state.date_1904);
                        if styled {
                            worksheet.write_number(row, column, serial)
                        } else {
                            worksheet.write_with_format(
                                row,
                                column,
                                serial,
                                &Format::new().set_num_format("yyyy-mm-dd hh:mm:ss"),
                            )
                        }
                    }
                    CellValue::Formula(value) => {
                        worksheet.write_formula(row, column, writer_formula(value))
                    }
                    CellValue::Link(value) => {
                        let url = if value.internal {
                            // Reserve the hyperlink without counting "internal:" against
                            // the limit. write_worksheet_metadata sets the real location.
                            Url::new("internal:A1")
                        } else {
                            Url::new(value.url.as_str())
                        };
                        let url = url.set_text(value.display_text.as_deref().unwrap_or(&value.url));
                        worksheet.write_url(row, column, url)
                    }
                    CellValue::Error(value) => worksheet.write_string(row, column, *value),
                }
                .map_err(invalid_cell)?;
                if inline_cell_text(value).is_some() {
                    let format = if matches!(value, CellValue::Link(_)) {
                        &link_format
                    } else {
                        &blank_format
                    };
                    worksheet
                        .write_blank(row, column, format)
                        .map_err(invalid_cell)?;
                }
            }
        }
        for table_data in state.tables.iter().filter(|table| table.sheet == index) {
            let columns = table_data
                .headers
                .iter()
                .map(|header| TableColumn::new().set_header(header))
                .collect::<Vec<_>>();
            let table = Table::new()
                .set_name(&table_data.name)
                .set_total_row(table_data.totals.is_some())
                .set_columns(&columns);
            worksheet
                .add_table(
                    xlsx_row(table_data.first_row)?,
                    xlsx_column(table_data.first_column)?,
                    xlsx_row(table_data.last_row)?,
                    xlsx_column(table_data.last_column)?,
                    &table,
                )
                .map_err(|error| {
                    DomainError::new(format!(
                        "{name}!{}: {error}",
                        cell_range_reference(table_data)
                    ))
                })?;
        }
        // add_table writes its own headers after the ordinary cells.
        for ((row, column), _) in inline_headers(state, index) {
            worksheet
                .write_blank(xlsx_row(row)?, xlsx_column(column)?, &blank_format)
                .map_err(|error| cell_error(row, column, error))?;
        }
    }

    Ok(workbook)
}

#[expect(
    clippy::cast_precision_loss,
    reason = "day counts over the entire i32 year range fit in the f64 significand"
)]
pub(crate) fn date_to_serial(date: &DateValue, date_1904: bool) -> f64 {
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

pub(crate) fn datetime_to_serial(datetime: &DateTimeValue, date_1904: bool) -> f64 {
    date_to_serial(&datetime.date, date_1904)
        + (f64::from(datetime.hour) * 3_600.0
            + f64::from(datetime.minute) * 60.0
            + f64::from(datetime.second)
            + f64::from(datetime.microsecond) / 1_000_000.0)
            / 86_400.0
}

#[test]
fn plain_writer_output_matches_every_repacked_part() {
    let mut state = WorkbookState::empty(Default::default(), WorkbookDefaults::default());
    state.worksheets = vec!["Data".into(), "More".into()];
    state.values.extend([
        ((0, 0, 0), CellValue::Number(-12.5)),
        ((0, 0, 1), CellValue::Boolean(true)),
        ((0, 1, 0), CellValue::Blank),
        ((0, 1, 1), CellValue::Text("report & data".into())),
        ((1, 0, 0), CellValue::Text("report & data".into())),
        ((1, 1, 0), CellValue::Text(" sheet 2 ".into())),
    ]);
    assert!(writer_output_is_final(&state));
    let mut output = ZipBuffer::default();
    build_xlsx(&state)
        .unwrap()
        .save_to_writer(&mut output)
        .unwrap();
    let original = output.into_bytes().unwrap();
    let repacked = finalize_worksheets(original.clone(), &state.merges, Some(&state)).unwrap();

    assert_eq!(original.len(), repacked.len());
    let mut before = ZipArchive::new(Cursor::new(original)).unwrap();
    let mut after = ZipArchive::new(Cursor::new(repacked)).unwrap();
    assert_eq!(before.len(), after.len());
    for index in 0..before.len() {
        let mut left = before.by_index(index).unwrap();
        let mut right = after.by_index(index).unwrap();
        assert_eq!(left.name(), right.name());
        assert_eq!(left.compression(), zip::CompressionMethod::Deflated);
        assert_eq!(left.compression(), right.compression());
        assert_eq!(left.compressed_size(), right.compressed_size());
        assert_eq!(left.size(), right.size());
        assert_eq!(left.crc32(), right.crc32());
        assert!(left.extra_data().is_none_or(|extra| extra.is_empty()));
        let mut original = Vec::new();
        let mut repacked = Vec::new();
        left.read_to_end(&mut original).unwrap();
        right.read_to_end(&mut repacked).unwrap();
        assert_eq!(original, repacked, "{}", left.name());
    }
}

#[test]
fn special_cells_and_sheet_metadata_require_finalization() {
    let mut state = WorkbookState::empty(Default::default(), WorkbookDefaults::default());
    state.worksheets.push("Data".into());
    let cell = (0, 0, 0);
    for value in [
        CellValue::Text(String::new()),
        CellValue::Text("\u{ffff}".into()),
        CellValue::Formula("=1+1".into()),
        CellValue::Error("#N/A"),
        CellValue::Link(LinkData::from_url("#A1".into(), None)),
        CellValue::Date(DateValue {
            year: 2020,
            month: 1,
            day: 2,
        }),
    ] {
        state.values.insert(cell, value);
        assert!(!writer_output_is_final(&state));
    }
    state.values.insert(cell, CellValue::Number(12.5));
    state.styles.insert(cell, default_style());
    assert!(!writer_output_is_final(&state));
    state.styles.clear();
    state.row_heights.insert((0, 0), 15.0);
    assert!(!writer_output_is_final(&state));
    state.row_heights.clear();
    state.worksheets[0].push('\t');
    assert!(!writer_output_is_final(&state));
}

#[test]
fn writes_new_domain_workbook_without_python() {
    let mut workbook = XlsxWorkbook::new();
    workbook
        .add_worksheet()
        .set_name("Report")
        .unwrap()
        .write_string(0, 0, "Hello")
        .unwrap();
    let bytes = workbook.save_to_buffer().unwrap();
    let opened = OoxmlCodec.read(Cow::Owned(bytes)).unwrap();
    let fresh = ruxcel_application::workbook_service::OpenedWorkbook {
        state: opened.state,
        metadata: OoxmlMetadata::default(),
    };

    let bytes = OoxmlCodec.write(&fresh.state, &fresh.metadata).unwrap();
    let reopened = OoxmlCodec.read(Cow::Owned(bytes)).unwrap();

    assert_eq!(reopened.state.worksheets, ["Report"]);
    assert!(
        matches!(reopened.state.values.get(&(0, 0, 0)), Some(CellValue::Text(value)) if value == "Hello")
    );
}

#[test]
fn patches_opened_workbook_without_python() {
    let mut workbook = XlsxWorkbook::new();
    workbook
        .add_worksheet()
        .set_name("Report")
        .unwrap()
        .write_string(0, 0, "Before")
        .unwrap();
    let bytes = workbook.save_to_buffer().unwrap();
    let mut opened = OoxmlCodec.read(Cow::Owned(bytes)).unwrap();
    OoxmlCodec
        .hydrate_formula_groups(&mut opened.state, &mut opened.metadata)
        .unwrap();
    let value = CellValue::Text("After".to_owned());
    opened.state.values.insert((0, 0, 0), value.clone());
    opened.metadata.patches.insert((0, 0, 0), value);

    let bytes = OoxmlCodec.write(&opened.state, &opened.metadata).unwrap();
    let reopened = OoxmlCodec.read(Cow::Owned(bytes)).unwrap();

    assert!(matches!(
        reopened.state.values.get(&(0, 0, 0)),
        Some(CellValue::Text(value)) if value == "After"
    ));
}

fn inline_cell_text(value: &CellValue) -> Option<&str> {
    let text = match value {
        CellValue::Text(text) => text.as_str(),
        CellValue::Link(link) => link.display_text.as_deref().unwrap_or(&link.url),
        _ => return None,
    };
    needs_inline_text(text).then_some(text)
}

fn needs_inline_text(text: &str) -> bool {
    // rust_xlsxwriter drops empty strings, leaves U+FFFE/U+FFFF in XML,
    // and slices potential _xHHHH_ codes at byte 6, even inside UTF-8.
    text.is_empty()
        || text.contains(['\u{fffe}', '\u{ffff}'])
        || text
            .match_indices("_x")
            .any(|(i, _)| i + 6 < text.len() && !text.is_char_boundary(i + 6))
}

fn inline_headers(
    state: &WorkbookState,
    sheet: usize,
) -> impl Iterator<Item = ((usize, usize), &str)> {
    state
        .tables
        .iter()
        .filter(move |table| table.sheet == sheet)
        .flat_map(|table| {
            table
                .headers
                .iter()
                .enumerate()
                .filter_map(move |(offset, header)| {
                    needs_inline_text(header).then_some((
                        (table.first_row, table.first_column + offset),
                        header.as_str(),
                    ))
                })
        })
}

// rust_xlsxwriter generates table and array cells after ordinary writes. Apply
// direct styles to the final cells and preserve formula markup when typing caches.
fn write_worksheet_metadata(
    xml: &mut String,
    sheet: usize,
    state: &WorkbookState,
    style_ids: &CellStyleIds,
) -> Result<(), String> {
    let headers: HashMap<_, _> = inline_headers(state, sheet).collect();
    if style_ids.is_empty()
        && headers.is_empty()
        && state.row_heights.is_empty()
        && !xml.contains("</f>")
        && !state.values.values().any(|value| {
            inline_cell_text(value).is_some()
                || matches!(value, CellValue::Link(link) if link.internal)
        })
    {
        return Ok(());
    }
    let mut reader = XmlReader::from_str(xml);
    let mut cell = None;
    let mut previous = 0;
    let mut output = String::with_capacity(xml.len());
    let mut copied = 0;
    loop {
        let event = reader.read_event().map_err(|error| error.to_string())?;
        match event {
            // rust_xlsxwriter omits ht when it equals the sheet default, but
            // row_height distinguishes an explicit size from an unset one.
            Event::Start(ref tag) | Event::Empty(ref tag)
                if tag.name().as_ref() == b"row" && !state.row_heights.is_empty() =>
            {
                let row = worksheet_row_number(tag, &mut previous).ok_or("invalid row number")?;
                let Some(&height) = state.row_heights.get(&(sheet, row - 1)) else {
                    continue;
                };
                if row_height(tag) != Some(height) {
                    let empty = matches!(event, Event::Empty(_));
                    let end = xml_offset(reader.buffer_position()) - if empty { 2 } else { 1 };
                    output.push_str(&xml[copied..end - tag.len()]);
                    output.push_str(&tag_with_attributes(
                        tag,
                        &[("ht", &height.to_string()), ("customHeight", "1")],
                    )?);
                    copied = end;
                }
            }
            Event::Start(ref tag) | Event::Empty(ref tag) if tag.name().as_ref() == b"c" => {
                let reference = event_attribute(tag, b"r").ok_or("missing cell address")?;
                let (row, column) = cell_position(&reference).map_err(|error| error.to_string())?;
                let empty = matches!(event, Event::Empty(_));
                let tag_end = xml_offset(reader.buffer_position()) - if empty { 2 } else { 1 };
                let position = (sheet, row, column);
                let inline = if empty {
                    headers
                        .get(&(row, column))
                        .copied()
                        .or_else(|| state.values.get(&position).and_then(inline_cell_text))
                } else {
                    None
                };
                if let Some(id) = style_ids.get(&position) {
                    output.push_str(&xml[copied..tag_end - tag.len()]);
                    output.push_str(&tag_with_attributes(tag, &[("s", &id.to_string())])?);
                    copied = tag_end;
                } else if inline.is_some()
                    && !matches!(state.values.get(&position), Some(CellValue::Link(_)))
                {
                    // The placeholder's General format would add a direct font color.
                    output.push_str(&xml[copied..tag_end - tag.len()]);
                    output.push_str(&format!("c r=\"{reference}\""));
                    copied = tag_end;
                }
                if let Some(text) = inline {
                    output.push_str(&xml[copied..tag_end]);
                    output.push_str(" t=\"inlineStr\"><is>");
                    output.push_str(&inline_text(text));
                    output.push_str("</is></c>");
                    copied = xml_offset(reader.buffer_position());
                    continue;
                }
                cell = Some((row, column, tag_end));
            }
            // The writer duplicates internal link text in display, substituting
            // the target for empty labels and leaving XML controls unescaped.
            // As in the patcher, keep the label only in the cell.
            Event::Empty(tag) if tag.name().as_ref() == b"hyperlink" => {
                let reference = event_attribute(&tag, b"ref").ok_or("missing hyperlink address")?;
                let (row, column) = cell_position(&reference).map_err(|error| error.to_string())?;
                let Some(CellValue::Link(link)) = state.values.get(&(sheet, row, column)) else {
                    continue;
                };
                if link.internal {
                    let end = xml_offset(reader.buffer_position());
                    output.push_str(&xml[copied..end - tag.len() - 3]);
                    output.push_str(&format!(
                        r#"<hyperlink ref="{reference}" location="{}"/>"#,
                        xml_escape_attribute(&link.url)
                    ));
                    copied = end;
                }
            }
            Event::Start(tag) if tag.name().as_ref() == b"f" => {
                let (row, column, cell_tag_end) = cell.take().ok_or("formula outside cell")?;
                let expression = reader
                    .read_to_end(tag.name())
                    .map_err(|error| error.to_string())?;
                let cache = state.formula_caches.get(&(sheet, row, column));
                let (kind, cache) = formula_cache_xml(cache);
                let result = reader
                    .read_to_end(quick_xml::name::QName(b"c"))
                    .map_err(|error| error.to_string())?;
                output.push_str(&xml[copied..cell_tag_end]);
                output.push_str(kind);
                // Restore only the original line breaks. The writer may have
                // added function prefixes such as _xlfn. to the expression.
                match state.values.get(&(sheet, row, column)) {
                    Some(CellValue::Formula(value)) if value.contains('\r') => {
                        output.push_str(&xml[cell_tag_end..xml_offset(expression.start)]);
                        let mut generated =
                            &xml[xml_offset(expression.start)..xml_offset(expression.end)];
                        for (_, line_break) in value.match_indices(['\r', '\n']) {
                            let (line, rest) = generated
                                .split_once('\n')
                                .ok_or("missing line break in generated formula")?;
                            output.push_str(line);
                            output.push_str(if line_break == "\r" { "&#xD;" } else { "\n" });
                            generated = rest;
                        }
                        output.push_str(generated);
                        output.push_str(&xml[xml_offset(expression.end)..xml_offset(result.start)]);
                    }
                    _ => output.push_str(&xml[cell_tag_end..xml_offset(result.start)]),
                }
                output.push_str(&cache);
                copied = xml_offset(result.end);
            }
            Event::Eof => break,
            _ => {}
        }
    }
    output.push_str(&xml[copied..]);
    *xml = output;
    Ok(())
}

pub(crate) fn formula_expression_xml(value: &str) -> String {
    xml_escape(value.trim_start_matches('=')).replace('\r', "&#xD;")
}

pub(crate) fn formula_cache_xml(cache: Option<&CachedValue>) -> (&'static str, String) {
    match cache {
        Some(CachedValue::Text(value)) => (
            " t=\"str\"",
            format!("<v>{}</v>", xml_escape_attribute(&encode_xstring(value))),
        ),
        Some(CachedValue::Number(value)) => ("", format!("<v>{value}</v>")),
        Some(CachedValue::Boolean(value)) => {
            (" t=\"b\"", format!("<v>{}</v>", usize::from(*value)))
        }
        Some(CachedValue::Error(value)) => (" t=\"e\"", format!("<v>{value}</v>")),
        None => ("", String::new()),
    }
}

pub struct OoxmlBatchReader;

impl BatchReader for OoxmlBatchReader {
    type Batch = BatchRowsData;

    fn scan(
        &self,
        input: BatchInput,
        sheet: &str,
        config: BatchScanConfig,
        closed: &std::sync::atomic::AtomicBool,
        sender: &std::sync::mpsc::SyncSender<Result<Self::Batch, BatchScanError>>,
    ) -> Result<(), BatchScanError> {
        scan_batch_rows(input, sheet, config, closed, sender)
    }
}

pub struct UntouchedTemplateMetadata {
    patches: UntouchedCells<CellValue>,
    source_style_ids: UntouchedCells<usize>,
    unmapped_cells: UntouchedCells<UnmappedCell>,
}

impl ruxcel_application::template_service::TemplateMetadata for OoxmlMetadata {
    type Untouched = UntouchedTemplateMetadata;

    fn has_origin(&self) -> bool {
        self.origin.is_some()
    }

    fn has_unmapped_value_in_row(&self, sheet: usize, row: usize) -> bool {
        self.unmapped_cells.keys().any(|&position| {
            position.0 == sheet && position.1 == row && self.has_unmapped_value(position)
        })
    }

    fn formula_patches(&self) -> Vec<((usize, usize, usize), String)> {
        self.patches
            .iter()
            .filter_map(|(position, value)| match value {
                CellValue::Formula(formula) => Some((*position, formula.clone())),
                _ => None,
            })
            .collect()
    }

    fn prepare_template(&mut self, state: &WorkbookState, first_rows: &HashMap<usize, usize>) {
        self.repeated_sheets.extend(first_rows.keys());
        // Keep original formula groups above the first marker. Explicit patches still apply.
        self.template_clears.extend(
            state
                .values
                .keys()
                .chain(state.source_styles.keys())
                .filter(|&&position| affected_by_repeat(first_rows, position))
                .copied(),
        );
        // The patcher copies raw cells for the entire sheet, including styled blanks.
        self.template_clears.extend(
            self.unmapped_cells
                .keys()
                .chain(self.clears.iter())
                .filter(|(sheet, ..)| first_rows.contains_key(sheet))
                .copied(),
        );
        // A sort can clear a cell that still has source XML. Once that clear
        // moves to template_clears, never copy the old content back into place.
        self.clears.retain(|position| {
            if !first_rows.contains_key(&position.0) {
                return true;
            }
            self.unmapped_cells.remove(position);
            false
        });
    }

    fn take_untouched(&mut self, first_rows: &HashMap<usize, usize>) -> Self::Untouched {
        // Grouped links are keyed by their original anchor, not by their current areas.
        UntouchedTemplateMetadata {
            patches: UntouchedCells::take(&mut self.patches, first_rows),
            source_style_ids: UntouchedCells::take(&mut self.source_style_ids, first_rows),
            unmapped_cells: UntouchedCells::take(&mut self.unmapped_cells, first_rows),
        }
    }

    fn restore_untouched(&mut self, untouched: Self::Untouched) {
        untouched.patches.restore(&mut self.patches);
        untouched
            .source_style_ids
            .restore(&mut self.source_style_ids);
        untouched.unmapped_cells.restore(&mut self.unmapped_cells);
    }

    fn repeat_block(&mut self, block: &TemplateBlock, count: usize) -> Result<(), String> {
        self.row_attribute_sources = repeat_row_entries(
            std::mem::take(&mut self.row_attribute_sources),
            block,
            count,
        )?;
        self.patches = ruxcel_domain::template::repeat_entries(
            std::mem::take(&mut self.patches),
            block,
            count,
        )?;
        self.source_style_ids = ruxcel_domain::template::repeat_entries(
            std::mem::take(&mut self.source_style_ids),
            block,
            count,
        )?;
        self.unmapped_cells = ruxcel_domain::template::repeat_entries(
            std::mem::take(&mut self.unmapped_cells),
            block,
            count,
        )?;
        for GroupedLink { areas, .. } in self.grouped_links.values_mut() {
            for area in std::mem::take(areas) {
                areas.extend(block.repeat_bounds(area, count)?);
            }
        }
        self.clears =
            ruxcel_domain::template::repeat_set(std::mem::take(&mut self.clears), block, count)?;
        Ok(())
    }

    fn exceeds_bounds(
        &self,
        block: &ruxcel_domain::template::TemplateBlock,
        count: usize,
    ) -> Result<bool, String> {
        let exceeds = |row| {
            row > block.last_row && shifted_row(block, row, count).is_ok_and(|row| row >= 1_048_576)
        };
        Ok(self
            .patches
            .keys()
            .chain(self.unmapped_cells.keys())
            .any(|(sheet, row, _)| *sheet == block.sheet && exceeds(*row))
            || self
                .clears
                .iter()
                .any(|(sheet, row, _)| *sheet == block.sheet && exceeds(*row))
            || self
                .row_attribute_sources
                .keys()
                .any(|(sheet, row)| *sheet == block.sheet && exceeds(*row)))
    }

    fn insert_patch(&mut self, position: (usize, usize, usize), value: CellValue) {
        self.patches.insert(position, value);
    }

    fn finish_template(
        &mut self,
        state: &WorkbookState,
        first_rows: &HashMap<usize, usize>,
        repeats: &[(&TemplateBlock, usize)],
    ) -> Result<(), String> {
        for pivot in &mut self.pivots {
            pivot.output_range = pivot_output_after_repeats(
                pivot.source_range,
                pivot.output_range,
                &state.worksheets,
                repeats,
            )?;
        }
        // Even a template without placeholders produces a new workbook.
        self.recalculate_on_open = true;
        for (&position, value) in &state.values {
            if affected_by_repeat(first_rows, position) {
                self.patches
                    .insert(position, self.moved_cell_patch(position, value));
            }
        }
        // Styled blanks have an OOXML style ID but no value in the workbook.
        for &position in self.source_style_ids.keys() {
            if affected_by_repeat(first_rows, position)
                && !self.unmapped_cells.contains_key(&position)
            {
                self.patches.entry(position).or_insert(CellValue::Blank);
            }
        }
        Ok(())
    }
}
