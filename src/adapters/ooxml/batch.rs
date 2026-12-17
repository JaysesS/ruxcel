use std::collections::HashMap;
use std::io::{BufReader, Read};
use std::sync::{
    atomic::{AtomicBool, Ordering},
    mpsc::{SyncSender, TrySendError},
};
use std::time::Duration;
use zip::ZipArchive;

use quick_xml::events::{BytesStart, Event};
use quick_xml::Reader as XmlReader;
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
    let mut reader = NsReader::from_reader(BufReader::new(sheet_file));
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
    let mut path = SheetDataPath::default();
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
                b"v" | b"t" => {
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
                b"f" | b"v" | b"t" => text_target = None,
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
                            let value =
                                xml_batch_cell(cell, &shared_strings, &date_styles, date_1904)?;
                            if let Some(row) = &mut current_row {
                                row.insert(value.0, value.1);
                            }
                        }
                    }
                }
                b"row" => {
                    let cells = current_row.take().unwrap_or_default();
                    let row = row_number.saturating_sub(1);
                    let values = (start_column..=end_column)
                        .map(|column| {
                            if let Some(link) = links.get(&(row, column)) {
                                link_batch_cell(link, cells.get(&column))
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

fn blank_batch_row(width: usize) -> Vec<BatchCellData> {
    (0..width).map(|_| blank_batch_cell()).collect()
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
    shared_strings: &[String],
    date_styles: &HashMap<usize, bool>,
    date_1904: bool,
) -> Result<(usize, BatchCellData), String> {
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
                cached_value: cell.value,
                link: None,
                error: None,
                kind: "FORMULA",
            },
        ));
    }
    let kind = cell.kind.as_deref().unwrap_or_default();
    let value = cell.value.unwrap_or_default();
    let result = match kind {
        "s" => BatchCellData {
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

fn read_links_part<R: Read + std::io::Seek>(
    archive: &mut ZipArchive<R>,
    sheet_part: &str,
) -> Result<Vec<(usize, usize, String)>, String> {
    let relationships = zip_text(archive, &part_relationship_part(sheet_part)?).unwrap_or_default();
    let sheet = archive
        .by_name(sheet_part)
        .map_err(|error| error.to_string())?;
    let mut reader = NsReader::from_reader(BufReader::new(sheet));
    let mut buffer = Vec::new();
    let mut skipped = Vec::new();
    let mut links = Vec::new();
    loop {
        let event = reader
            .read_event_into(&mut buffer)
            .map_err(|error| error.to_string())?;
        match event {
            Event::Start(tag) | Event::Empty(tag)
                if matches_namespace(&reader, &tag, SPREADSHEET_NAMESPACES)
                    && hyperlink_element(tag.local_name().as_ref()) =>
            {
                if tag.local_name().as_ref() == b"hyperlink" {
                    let id = relationship_id(&reader, &tag)?;
                    if let Some(target) = hyperlink_target(&tag, id.as_deref(), &relationships) {
                        append_link(&mut links, &tag, target);
                    }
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
        buffer.clear();
    }
}

fn append_link(links: &mut Vec<(usize, usize, String)>, tag: &BytesStart<'_>, target: String) {
    let Some(reference) = xml_event_attribute(tag, b"ref") else {
        return;
    };
    if let Ok((first_row, first_column, last_row, last_column)) = cell_range_or_cell(&reference) {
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
                value.push_str(&String::from_utf8_lossy(event.as_ref()))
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
