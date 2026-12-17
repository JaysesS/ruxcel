use std::collections::HashMap;
use std::io::{BufReader, Read};
use std::sync::{
    atomic::{AtomicBool, Ordering},
    mpsc::{SyncSender, TrySendError},
};
use std::time::Duration;
use zip::ZipArchive;

use quick_xml::events::{BytesStart, Event};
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

pub fn scan_batch_rows<R: Read + std::io::Seek>(
    source: R,
    sheet: &str,
    (start_row, start_column, end_column, batch_size, metadata): (usize, usize, usize, usize, bool),
    closed: &AtomicBool,
    sender: &SyncSender<Result<BatchRowsData, String>>,
) -> Result<(), String> {
    let mut archive = ZipArchive::new(source).map_err(|error| error.to_string())?;
    let workbook = zip_text(&mut archive, "xl/workbook.xml")?;
    let sheets = workbook_sheets(&mut archive, &workbook)?;
    let date_1904 = sheets.date_1904;
    let sheet_part = sheets.part(sheet)?;
    let worksheets = sheets.names;
    let shared_strings =
        read_shared_strings(&mut archive, sheets.shared_strings_part.as_deref())?.values;
    let date_styles = read_date_styles(&mut archive)?;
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
    let sheet_file = archive
        .by_name(&sheet_part)
        .map_err(|error| error.to_string())?;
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
    loop {
        if closed.load(Ordering::Relaxed) {
            return Ok(());
        }
        let event = reader
            .read_event_into(&mut buffer)
            .map_err(|error| error.to_string())?;
        if !root_seen {
            root_seen = worksheet_root(&reader, &event, &sheet_part)?;
        }
        if let Event::Start(tag) | Event::Empty(tag) = &event {
            let shared = current_cell
                .as_mut()
                .filter(|cell| cell.kind.as_deref() == Some("s"));
            if path.skip_element(&reader, tag, shared.is_some()) {
                if matches!(event, Event::Start(_)) {
                    reader
                        .read_to_end_into(tag.name(), &mut scratch)
                        .map_err(|error| error.to_string())?;
                }
                buffer.clear();
                continue;
            }
            if matches!(event, Event::Start(_))
                && path.depth == 4
                && path.matched == 4
                && tag.local_name().as_ref() == b"is"
            {
                if let Some(cell) = current_cell
                    .as_mut()
                    .filter(|cell| (start_column..=end_column).contains(&cell.column))
                {
                    cell.value = Some(read_inline_string(&mut reader, &mut scratch)?.value);
                } else {
                    reader
                        .read_to_end_into(tag.name(), &mut scratch)
                        .map_err(|error| error.to_string())?;
                }
                buffer.clear();
                continue;
            }
            if let Some(cell) = shared.filter(|cell| {
                matches!(event, Event::Start(_))
                    && path.depth == 4
                    && tag.local_name().as_ref() == b"v"
                    && (start_column..=end_column).contains(&cell.column)
            }) {
                let (_, text) = read_shared_index(&mut reader, &mut scratch, cell.value.is_some())
                    .map_err(|error| {
                        let address = cell_reference(cell.row, cell.column);
                        format!("scan_batches: {sheet}!{address}: {error}")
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
                    let (_row, column) =
                        cell_position(&reference).map_err(|error| error.to_string())?;
                    current_cell = Some(XmlCell {
                        row: _row,
                        column,
                        kind: xml_event_attribute(&event, b"t"),
                        style: xml_event_attribute(&event, b"s")
                            .and_then(|value| value.parse().ok()),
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
                    && xml_event_attribute(&event, b"t").as_deref() == Some("s") =>
            {
                let reference = xml_event_attribute(&event, b"r")
                    .ok_or_else(|| "scan_batches: cell without reference".to_owned())?;
                let (_, column) = cell_position(&reference).map_err(|error| error.to_string())?;
                if (start_column..=end_column).contains(&column) {
                    return Err(format!(
                        "scan_batches: {sheet}!{reference}: missing shared string index"
                    ));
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
                        let selected = (start_column..=end_column).contains(&cell.column);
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
                            if selected {
                                formula.expression = group
                                    .expression_at(position, &worksheets)
                                    .map_err(failure)?;
                            }
                        }
                        if selected {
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
    sender: &SyncSender<Result<BatchRowsData, String>>,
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
    sender: &SyncSender<Result<BatchRowsData, String>>,
    closed: &AtomicBool,
    value: Result<BatchRowsData, String>,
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

fn link_batch_cell(link: &str, cell: Option<&BatchCellData>) -> BatchCellData {
    let text = cell
        .filter(|cell| cell.kind == "TEXT")
        .map(|cell| cell.value.as_str());
    BatchCellData {
        value: link.to_owned(),
        link: Some(worksheet_link(link.to_owned(), text)),
        kind: "LINK",
        ..blank_batch_cell()
    }
}

fn xml_batch_cell(
    cell: XmlCell,
    sheet: &str,
    shared_strings: &[String],
    date_styles: &HashMap<usize, bool>,
    date_1904: bool,
) -> Result<(usize, BatchCellData), String> {
    let kind = cell.kind.as_deref().unwrap_or_default();
    if kind == "s" {
        let value = cell.value.as_deref().unwrap_or_default();
        let index = shared_string_index(value, shared_strings.len()).map_err(|error| {
            let address = cell_reference(cell.row, cell.column);
            format!("scan_batches: {sheet}!{address}: {error}")
        })?;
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
        "str" => cell.value.as_deref().map(decode_xstring),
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
        "b" => BatchCellData {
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
            if let Some(is_datetime) = cell
                .style
                .and_then(|style| date_styles.get(&style))
                .copied()
            {
                let datetime = serial_to_datetime(number, date_1904);
                if let Some(datetime) = datetime {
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
    cells: HashMap<(usize, usize), String>,
    ranges: Vec<(BlockBounds, String)>,
}

impl BatchLinks {
    fn last_row(&self) -> Option<usize> {
        self.cells
            .keys()
            .map(|&(row, _)| row)
            .chain(self.ranges.iter().map(|(area, _)| area.last_row))
            .max()
    }

    fn get(&self, row: usize, column: usize) -> Option<&str> {
        self.cells
            .get(&(row, column))
            .map(String::as_str)
            .or_else(|| {
                self.ranges
                    .iter()
                    .rev()
                    .find(|(area, _)| area.contains((0, row, column)))
                    .map(|(_, url)| url.as_str())
            })
    }
}

fn read_links_part<R: Read + std::io::Seek>(
    archive: &mut ZipArchive<R>,
    sheet_part: &str,
    first_row: usize,
    first_column: usize,
    last_column: usize,
) -> Result<BatchLinks, String> {
    let relationships = zip_text(archive, &part_relationship_part(sheet_part)?).unwrap_or_default();
    let sheet = archive
        .by_name(sheet_part)
        .map_err(|error| error.to_string())?;
    let mut reader = NsReader::from_reader(BufReader::new(sheet));
    let mut buffer = Vec::new();
    let mut skipped = Vec::new();
    let mut links = BatchLinks::default();
    loop {
        buffer.clear();
        let event = reader
            .read_event_into(&mut buffer)
            .map_err(|error| error.to_string())?;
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
                let Some(target) = hyperlink_target(&tag, id.as_deref(), &relationships) else {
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
            Event::Start(tag) => {
                reader
                    .read_to_end_into(tag.name(), &mut skipped)
                    .map_err(|error| error.to_string())?;
            }
            Event::Eof => return Ok(links),
            _ => {}
        }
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

#[cfg(test)]
mod tests {
    use super::*;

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
        let mut archive = ZipArchive::new(writer.finish().unwrap()).unwrap();

        let links = read_links_part(&mut archive, part, 1, 1, 3).unwrap();

        assert!(links.cells.is_empty());
        assert_eq!(links.ranges.len(), 1);
        assert_eq!(links.get(1, 1), Some("Report!A1"));
        assert_eq!(links.get(3, 3), Some("Report!A1"));
        assert_eq!(links.get(1, 4), None);
    }
}
