use std::collections::HashMap;
use std::io::{BufReader, Read};
use std::sync::{
    atomic::{AtomicBool, Ordering},
    mpsc::{SyncSender, TrySendError},
};
use std::time::Duration;
use zip::ZipArchive;

use quick_xml::events::{BytesStart, Event};
use ruxcel_application::workbook_service::ReadSeek;
use ruxcel_domain::limits::cell_position;
use ruxcel_domain::values::{DateTimeValue, DateValue, LinkData};

use super::*;

#[derive(Clone)]
pub struct BatchCellData {
    pub value: String,
    pub number: Option<f64>,
    pub boolean: Option<bool>,
    pub date: Option<DateValue>,
    pub datetime: Option<DateTimeValue>,
    pub formula: Option<String>,
    pub cached_value: Option<String>,
    pub link: Option<LinkData>,
    pub error: Option<&'static str>,
    pub kind: &'static str,
}

pub struct BatchRowsData {
    pub start_row: usize,
    pub rows: Vec<Vec<BatchCellData>>,
}

struct BatchArchive<'a> {
    source: ZipSource<'a>,
    zip: ZipArchive<&'a mut dyn ReadSeek>,
    budget: ZipBudget,
    max_depth: usize,
}

fn batch_zip_error(error: zip::result::ZipError) -> BatchScanError {
    match error {
        zip::result::ZipError::Io(error) if error.raw_os_error().is_some() => {
            BatchScanError::Io(error.to_string())
        }
        other => BatchScanError::Value(other.to_string()),
    }
}

impl<'a> BatchArchive<'a> {
    fn new(
        reader: &'a mut dyn ReadSeek,
        source: ZipSource<'a>,
        limits: WorkbookLoadLimits,
    ) -> Result<Self, BatchScanError> {
        let mut zip = ZipArchive::new(reader).map_err(batch_zip_error)?;
        let budget = ZipBudget::check(
            &mut zip,
            limits.max_uncompressed_bytes,
            limits.max_compression_ratio,
        )
        .map_err(BatchScanError::Io)?;
        Ok(Self {
            source,
            zip,
            budget,
            max_depth: limits.max_xml_depth,
        })
    }

    fn part(&mut self, name: &str) -> Result<Box<dyn Read + '_>, BatchScanError> {
        let index = self
            .zip
            .index_for_name(name)
            .ok_or_else(|| zip::result::ZipError::FileNotFound.to_string())?;
        // Check the method and encryption through zip before requesting raw DEFLATE.
        // Stored parts still use zip's checksum reader.
        let file = if matches!(self.source, ZipSource::Stream(_))
            && self
                .zip
                .by_index(index)
                .map_err(batch_zip_error)?
                .compression()
                == zip::CompressionMethod::Deflated
        {
            self.zip.by_index_raw(index)
        } else {
            self.zip.by_index(index)
        }
        .map_err(batch_zip_error)?;
        self.budget
            .reader(file, self.source)
            .map_err(BatchScanError::Io)
    }

    fn xml(&mut self, name: &str) -> Result<String, BatchScanError> {
        let xml = self.text(name)?;
        validate_xml_depth(xml.as_bytes(), self.max_depth, None).map_err(BatchScanError::Io)?;
        Ok(xml)
    }

    fn text(&mut self, name: &str) -> Result<String, BatchScanError> {
        let mut xml = String::new();
        self.part(name)?
            .read_to_string(&mut xml)
            .map_err(|error| BatchScanError::Io(error.to_string()))?;
        Ok(xml)
    }

    fn sheets(&mut self) -> Result<WorkbookSheets, BatchScanError> {
        let workbook = self.xml("xl/workbook.xml")?;
        let relationships = self.xml("xl/_rels/workbook.xml.rels")?;
        let types = self.xml("[Content_Types].xml")?;
        Ok(parse_workbook_sheets(
            self.zip.file_names(),
            &workbook,
            &relationships,
            &types,
        )?)
    }
}

pub(super) fn scan_batch_rows(
    mut input: BatchInput,
    sheet: &str,
    config: BatchScanConfig,
    closed: &AtomicBool,
    sender: &SyncSender<Result<BatchRowsData, BatchScanError>>,
) -> Result<(), BatchScanError> {
    let BatchScanConfig {
        start_row,
        start_column,
        end_column,
        batch_size,
        metadata,
        limits,
    } = config;
    let mut cursor;
    let mut archive = match &mut input {
        BatchInput::Bytes(bytes) => {
            cursor = Cursor::new(bytes.as_slice());
            BatchArchive::new(&mut cursor, ZipSource::Bytes(bytes), limits)?
        }
        BatchInput::Stream { reader, length } => {
            BatchArchive::new(reader.as_mut(), ZipSource::Stream(*length), limits)?
        }
    };
    let sheets = archive.sheets()?;
    let date_1904 = sheets.date_1904;
    let sheet_part = sheets.part(sheet)?;
    let worksheets = sheets.names;
    let shared_strings = match sheets.shared_strings_part {
        Some(part) => batch_shared_strings(&archive.text(&part)?, limits.max_xml_depth)?,
        None => Vec::new(),
    };
    let date_styles = match sheets.styles_part {
        Some(part) => read_date_styles(validate_styles_root(archive.xml(&part)?, &part)?)?,
        None => Vec::new(),
    };
    let links = if metadata {
        read_links_part(
            &mut archive,
            &sheet_part,
            start_row - 1,
            start_column,
            end_column,
        )?
    } else {
        BatchLinks::default()
    };
    let mut depth = XmlDepth::new(limits.max_xml_depth);
    let sheet_file = archive.part(&sheet_part)?;
    let mut reader = NsReader::from_reader(BufReader::new(sheet_file));
    reader.config_mut().trim_text(false);
    let mut buffer = Vec::new();
    let mut row_number: usize = 0;
    let mut current_row = None;
    let mut current_cell: Option<XmlCell> = None;
    let mut text_target = None;
    let mut shared_formulas = HashMap::new();
    let mut rows = Vec::new();
    let mut next_row = start_row;
    let mut first_row = start_row;
    let row_values = |row, cells: &HashMap<usize, BatchCellData>| {
        (start_column..=end_column)
            .map(|column| {
                if let Some(link) = links.get(row, column) {
                    link_batch_cell(link, cells.get(&column))
                } else {
                    cells.get(&column).cloned().unwrap_or_else(blank_batch_cell)
                }
            })
            .collect::<Vec<_>>()
    };
    // Hyperlinks may cover rows with no sheetData entry, including after the last XML row.
    let empty = HashMap::new();
    let mut emit_through =
        |last: usize, mut values: Option<Vec<BatchCellData>>| -> Result<(), String> {
            while next_row <= last {
                let current = if next_row == last {
                    values.take()
                } else {
                    None
                };
                rows.push(current.unwrap_or_else(|| row_values(next_row - 1, &empty)));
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
            Ok(())
        };
    let mut path = SheetDataPath::default();
    let mut scratch = Vec::new();
    let mut root_seen = false;
    let mut skipped_depth = 0usize;
    loop {
        if closed.load(Ordering::Relaxed) {
            return Ok(());
        }
        let event = depth.next(&mut reader, &mut buffer)?;
        // Consume skipped subtrees through NsReader to restore sibling namespaces.
        if skipped_depth > 0 {
            match event {
                Event::Start(_) => skipped_depth += 1,
                Event::End(_) => skipped_depth -= 1,
                Event::Eof => return Err("incomplete XML element".to_owned().into()),
                _ => {}
            }
            buffer.clear();
            continue;
        }
        if !root_seen {
            root_seen = worksheet_root(&reader, &event, &sheet_part)?;
        }
        if let Event::Start(tag) | Event::Empty(tag) = &event {
            // A shared formula anchor outside the selection can supply expressions
            // inside it. Other values still pass through the XML depth check.
            let skip_value = current_cell.as_ref().is_some_and(|cell| !cell.selected)
                && !(tag.local_name().as_ref() == b"f"
                    && xml_event_attribute(tag, b"t").as_deref() == Some("shared"));
            let shared = current_cell
                .as_mut()
                .filter(|cell| cell.kind.as_deref() == Some("s"));
            if skip_value || path.skip_element(&reader, tag, shared.is_some()) {
                skipped_depth = usize::from(matches!(event, Event::Start(_)));
                buffer.clear();
                continue;
            }
            if matches!(event, Event::Start(_))
                && path.depth == 4
                && path.matched == 4
                && tag.local_name().as_ref() == b"is"
            {
                if let Some(cell) = &mut current_cell {
                    cell.value =
                        Some(read_inline_string(&mut reader, &mut scratch, &mut depth)?.value);
                } else {
                    skipped_depth = 1;
                }
                buffer.clear();
                continue;
            }
            if let Some(cell) = shared.filter(|_| {
                matches!(event, Event::Start(_))
                    && path.depth == 4
                    && tag.local_name().as_ref() == b"v"
            }) {
                let (_, text) =
                    read_shared_index(&mut reader, &mut scratch, &mut depth, cell.value.is_some())
                        .map_err(|error| match error {
                            BatchScanError::Value(message) => {
                                let address = cell_reference(cell.row, cell.column);
                                BatchScanError::Value(format!(
                                    "scan_batches: {sheet}!{address}: {message}"
                                ))
                            }
                            other => other,
                        })?;
                cell.value = Some(text);
                buffer.clear();
                continue;
            }
        }
        if !path.includes(&event) {
            buffer.clear();
            continue;
        }
        match event {
            Event::Start(event) => match event.local_name().as_ref() {
                b"row" => {
                    row_number = xml_event_attribute(&event, b"r")
                        .and_then(|value| value.parse().ok())
                        .unwrap_or(row_number + 1);
                    current_row = Some(HashMap::new());
                }
                b"c" => {
                    let reference = xml_event_attribute(&event, b"r")
                        .ok_or_else(|| "scan_batches: cell without reference".to_owned())?;
                    let (row, column) =
                        cell_position(&reference).map_err(|error| error.to_string())?;
                    current_cell = Some(XmlCell {
                        row,
                        column,
                        selected: row_number >= start_row
                            && (start_column..=end_column).contains(&column),
                        kind: xml_event_attribute(&event, b"t"),
                        style: xml_event_attribute(&event, b"s")
                            .and_then(|value| value.trim().parse().ok()),
                        value: None,
                        formula: None,
                    });
                }
                b"f" => {
                    text_target = Some(event.local_name().as_ref().to_vec());
                    if let Some(cell) = &mut current_cell {
                        cell.formula = Some(formula_xml(&event));
                    }
                }
                b"v" => {
                    text_target = Some(event.local_name().as_ref().to_vec());
                    if let Some(cell) = &mut current_cell {
                        cell.value.get_or_insert_default();
                    }
                }
                _ => {}
            },
            Event::Text(event) => {
                if let (Some(cell), Some(target)) = (&mut current_cell, &text_target) {
                    let text = xml_unescape(&String::from_utf8_lossy(event.as_ref()));
                    cell.push_text(target, &text);
                }
            }
            Event::CData(event) => {
                if let (Some(cell), Some(target)) = (&mut current_cell, &text_target) {
                    let text = String::from_utf8_lossy(event.as_ref());
                    cell.push_text(target, &text);
                }
            }
            Event::Empty(event)
                if event.local_name().as_ref() == b"c"
                    && row_number >= start_row
                    && xml_event_attribute(&event, b"t").as_deref() == Some("s") =>
            {
                let reference = xml_event_attribute(&event, b"r")
                    .ok_or_else(|| "scan_batches: cell without reference".to_owned())?;
                let (_, column) = cell_position(&reference).map_err(|error| error.to_string())?;
                if (start_column..=end_column).contains(&column) {
                    return Err(format!(
                        "scan_batches: {sheet}!{reference}: missing shared string index"
                    )
                    .into());
                }
            }
            Event::Empty(event) if event.local_name().as_ref() == b"f" => {
                if let Some(cell) = &mut current_cell {
                    cell.formula = Some(formula_xml(&event));
                }
            }
            Event::Empty(event) if event.local_name().as_ref() == b"v" => {
                if let Some(cell) = &mut current_cell {
                    cell.value = Some(String::new());
                }
            }
            Event::End(event) => match event.local_name().as_ref() {
                b"f" | b"v" => text_target = None,
                b"c" => {
                    if let Some(mut cell) = current_cell.take() {
                        if let Some(formula) = cell.formula.as_mut().filter(|f| f.kind == "shared")
                        {
                            let position = (cell.row, cell.column);
                            let failure = |error: String| {
                                format!(
                                    "scan_batches: {sheet}!{}: {error}",
                                    cell_reference(cell.row, cell.column)
                                )
                            };
                            let group = shared_formula(&mut shared_formulas, position, formula)
                                .map_err(failure)?;
                            if cell.selected {
                                formula.expression = group
                                    .expression_at(position, &worksheets)
                                    .map_err(failure)?;
                            }
                        }
                        if cell.selected {
                            let value = xml_batch_cell(
                                cell,
                                sheet,
                                &shared_strings,
                                &date_styles,
                                date_1904,
                            )?;
                            if let Some(row) = &mut current_row {
                                row.insert(value.0, value.1);
                            }
                        }
                    }
                }
                b"row" => {
                    let cells = current_row.take().unwrap_or_default();
                    if row_number >= start_row {
                        let values = row_values(row_number - 1, &cells);
                        if values.iter().any(|cell| cell.kind != "EMPTY") {
                            emit_through(row_number, Some(values))?;
                        }
                    }
                }
                _ => {}
            },
            Event::Eof => {
                if let Some(last) = links.last_row() {
                    emit_through(last + 1, None)?;
                }
                break;
            }
            _ => {}
        }
        buffer.clear();
    }
    if !rows.is_empty() && !closed.load(Ordering::Relaxed) {
        send_batch(
            sender,
            closed,
            Ok(BatchRowsData {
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
    selected: bool,
    kind: Option<String>,
    style: Option<usize>,
    value: Option<String>,
    formula: Option<FormulaXml>,
}

impl XmlCell {
    fn push_text(&mut self, target: &[u8], text: &str) {
        if target == b"f" {
            if let Some(formula) = &mut self.formula {
                formula.expression.push_str(text);
            }
        } else if let Some(value) = &mut self.value {
            value.push_str(text);
        }
    }
}

fn flush_batch(
    rows: &mut Vec<Vec<BatchCellData>>,
    first_row: &mut usize,
    next_row: usize,
    batch_size: usize,
    closed: &AtomicBool,
    sender: &SyncSender<Result<BatchRowsData, BatchScanError>>,
) -> Result<(), String> {
    if rows.len() == batch_size {
        let batch = BatchRowsData {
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

pub fn send_batch(
    sender: &SyncSender<Result<BatchRowsData, BatchScanError>>,
    closed: &AtomicBool,
    value: Result<BatchRowsData, BatchScanError>,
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

fn blank_batch_cell() -> BatchCellData {
    BatchCellData {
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

fn link_batch_cell(link: &LinkData, cell: Option<&BatchCellData>) -> BatchCellData {
    let text = cell
        .filter(|cell| cell.kind == "TEXT")
        .map(|cell| cell.value.as_str());
    BatchCellData {
        value: link.url.clone(),
        link: Some(worksheet_link(link.clone(), text)),
        kind: "LINK",
        ..blank_batch_cell()
    }
}

fn xml_batch_cell(
    cell: XmlCell,
    sheet: &str,
    shared_strings: &[String],
    date_styles: &[DateFormats],
    date_1904: bool,
) -> Result<(usize, BatchCellData), String> {
    let kind = cell.kind.as_deref().unwrap_or_default();
    let failure = |error: &str| {
        let address = cell_reference(cell.row, cell.column);
        format!("scan_batches: {sheet}!{address}: {error}")
    };
    if kind == "s" {
        let value = cell.value.as_deref().unwrap_or_default();
        let index = shared_string_index(value, shared_strings.len()).map_err(failure)?;
        if cell.formula.is_none() {
            return Ok((
                cell.column,
                BatchCellData {
                    value: shared_strings[index].clone(),
                    kind: "TEXT",
                    ..blank_batch_cell()
                },
            ));
        }
    }
    let value = match kind {
        "str" if cell.formula.is_none() && cell.value.is_none() => {
            return Ok((cell.column, blank_batch_cell()));
        }
        "str" => cell.value.as_deref().map(decode_xstring),
        "b" => {
            let boolean =
                xml_boolean(cell.value.as_deref().unwrap_or_default()).map_err(failure)?;
            if cell.formula.is_none() {
                let result = match boolean {
                    Some(flag) => BatchCellData {
                        value: if flag { "TRUE" } else { "FALSE" }.to_owned(),
                        boolean,
                        kind: "BOOLEAN",
                        ..blank_batch_cell()
                    },
                    None => blank_batch_cell(),
                };
                return Ok((cell.column, result));
            }
            cell.value.map(|mut value| {
                value.clear();
                if let Some(flag) = boolean {
                    value.push(if flag { '1' } else { '0' });
                }
                value
            })
        }
        "inlineStr" if cell.formula.is_some() => cell.value.as_deref().map(decode_xstring),
        _ => cell.value,
    };
    if let Some(formula) = cell.formula {
        if formula.expression.is_empty() {
            return Err("scan_batches: empty formula".to_owned());
        }
        let formula = formula_expression(formula.expression);
        return Ok((
            cell.column,
            BatchCellData {
                value: formula.clone(),
                number: None,
                boolean: None,
                date: None,
                datetime: None,
                formula: Some(formula),
                cached_value: value,
                link: None,
                error: None,
                kind: "FORMULA",
            },
        ));
    }
    let value = value.unwrap_or_default();
    let result = match kind {
        "e" => BatchCellData {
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
        "inlineStr" | "str" => BatchCellData {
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
            let formats = cell
                .style
                .and_then(|style| date_styles.get(style))
                .copied()
                .unwrap_or_default();
            if let Some((format, datetime)) = formatted_datetime(number, date_1904, formats) {
                let is_datetime = matches!(format, DateFormat::DateTime);
                BatchCellData {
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
                BatchCellData {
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

#[derive(Default)]
struct BatchLinks {
    cells: HashMap<(usize, usize), LinkData>,
    ranges: Vec<(BlockBounds, LinkData)>,
}

impl BatchLinks {
    fn last_row(&self) -> Option<usize> {
        self.cells
            .keys()
            .map(|&(row, _)| row)
            .chain(self.ranges.iter().map(|(area, _)| area.last_row))
            .max()
    }

    fn get(&self, row: usize, column: usize) -> Option<&LinkData> {
        self.cells.get(&(row, column)).or_else(|| {
            self.ranges
                .iter()
                .rev()
                .find(|(area, _)| area.contains((0, row, column)))
                .map(|(_, link)| link)
        })
    }
}

fn read_links_part(
    archive: &mut BatchArchive<'_>,
    sheet_part: &str,
    first_row: usize,
    first_column: usize,
    last_column: usize,
) -> Result<BatchLinks, BatchScanError> {
    let part = RelationshipParts::new(&archive.zip).for_owner(sheet_part)?;
    let targets = if archive.zip.index_for_name(&part).is_some() {
        hyperlink_targets(&archive.xml(&part)?)?
    } else {
        HashMap::new()
    };
    let mut depth = XmlDepth::new(archive.max_depth);
    let sheet = archive.part(sheet_part)?;
    let mut reader = NsReader::from_reader(BufReader::new(sheet));
    let mut buffer = Vec::new();
    let mut skipped = Vec::new();
    let mut links = BatchLinks::default();
    loop {
        buffer.clear();
        let event = depth.next(&mut reader, &mut buffer)?;
        match event {
            Event::Start(tag) | Event::Empty(tag)
                if matches_namespace(&reader, &tag, SPREADSHEET_NAMESPACES)
                    && hyperlink_element(tag.local_name().as_ref()) =>
            {
                if tag.local_name().as_ref() != b"hyperlink" {
                    continue;
                }
                let Some(area) = hyperlink_bounds(&tag, 0) else {
                    continue;
                };
                if area.last_row < first_row
                    || area.last_column < first_column
                    || area.first_column > last_column
                {
                    continue;
                }
                let id = relationship_id(&reader, &tag)?;
                let Some(target) = hyperlink_target(&tag, id.as_deref(), &targets, sheet_part)?
                else {
                    continue;
                };
                if area.first_row == area.last_row && area.first_column == area.last_column {
                    links
                        .cells
                        .insert((area.first_row, area.first_column), target);
                } else {
                    links.ranges.push((area, target));
                }
            }
            Event::Start(_) => depth.skip(&mut reader, &mut skipped)?,
            Event::Eof => return Ok(links),
            _ => {}
        }
    }
}

fn batch_shared_strings(xml: &str, max_depth: usize) -> Result<Vec<String>, BatchScanError> {
    match parse_shared_strings(xml, max_depth) {
        Ok(table) => Ok(table.values),
        Err(error) => {
            // A value error can precede a later XML or depth error. Keep the
            // original diagnostic priority without scanning valid tables twice.
            validate_xml_depth(xml.as_bytes(), max_depth, None).map_err(BatchScanError::Io)?;
            Err(error.into())
        }
    }
}

fn read_date_styles(xml: String) -> Result<Vec<DateFormats>, String> {
    let formats = read_number_formats(&xml)?;
    let mut reader = NsReader::from_str(&xml);
    reader.config_mut().expand_empty_elements = true;
    for section in [b"styleSheet".as_slice(), b"cellXfs"] {
        let (_, event) = next_spreadsheet_tag(&mut reader, |name| name == section)?;
        if !matches!(event, Event::Start(_)) {
            return Ok(Vec::new());
        }
    }
    read_style_records(&mut reader, b"xf", |item| {
        date_formats(item.number_format(&formats))
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn batch_source_preserves_os_errors_when_opening_the_zip() {
        struct BrokenFile;
        impl Read for BrokenFile {
            fn read(&mut self, _: &mut [u8]) -> std::io::Result<usize> {
                Err(std::io::Error::from_raw_os_error(5))
            }
        }
        impl std::io::Seek for BrokenFile {
            fn seek(&mut self, _: std::io::SeekFrom) -> std::io::Result<u64> {
                Err(std::io::Error::from_raw_os_error(5))
            }
        }

        let mut file = BrokenFile;
        let result = BatchArchive::new(
            &mut file,
            ZipSource::Stream(4096),
            WorkbookLoadLimits {
                max_compressed_bytes: 4096,
                max_uncompressed_bytes: 4096,
                max_compression_ratio: 100,
                max_xml_depth: 10,
            },
        );
        assert!(matches!(result, Err(BatchScanError::Io(_))));
    }

    #[test]
    fn shared_strings_count_ignored_elements_and_preserve_error_priority() {
        let xml = "<sst><si><t>text</t><ext><x/></ext></si></sst>";
        let invalid = xml.replace("text", "&unknown;");

        assert_eq!(batch_shared_strings(xml, 4).unwrap(), ["text"]);
        for input in [xml, invalid.as_str()] {
            assert_eq!(
                batch_shared_strings(input, 3),
                Err(BatchScanError::Io("XML exceeds nesting depth limit".into()))
            );
        }
        assert!(matches!(
            batch_shared_strings(&invalid, 4),
            Err(BatchScanError::Value(error)) if error.starts_with("sharedStrings:")
        ));
    }

    #[test]
    fn batch_hyperlink_metadata_keeps_one_entry_per_range() {
        let part = "xl/worksheets/sheet1.xml";
        let mut writer = ZipWriter::new(Cursor::new(Vec::new()));
        writer
            .start_file(part, SimpleFileOptions::default())
            .unwrap();
        writer.write_all(br#"<m:worksheet xmlns:m="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
            <m:hyperlinks>
                <m:hyperlink ref="B2:D4" location="Report!A1"/>
                <m:hyperlink ref="E2:G4" location="Report!A2"/>
            </m:hyperlinks>
            </m:worksheet>"#).unwrap();
        let bytes = writer.finish().unwrap().into_inner();
        let mut cursor = Cursor::new(&bytes);
        let mut archive = BatchArchive::new(
            &mut cursor,
            ZipSource::Bytes(&bytes),
            WorkbookLoadLimits {
                max_compressed_bytes: 4096,
                max_uncompressed_bytes: 4096,
                max_compression_ratio: 100,
                max_xml_depth: 10,
            },
        )
        .unwrap();

        let links = read_links_part(&mut archive, part, 1, 1, 3).unwrap();

        assert!(links.cells.is_empty());
        assert_eq!(links.ranges.len(), 1);
        for position in [(1, 1), (3, 3)] {
            let link = links.get(position.0, position.1).unwrap();
            assert_eq!(link.url, "Report!A1");
            assert!(link.internal);
        }
        assert!(links.get(1, 4).is_none());
    }
}
