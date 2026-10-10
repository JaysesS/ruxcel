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
use ruxcel_domain::formulas::translate_relative;

fn translate_formula(
    formula: &str,
    row_delta: isize,
    column_delta: isize,
) -> Result<String, String> {
    translate_relative(formula, row_delta, column_delta).map_err(|error| error.to_string())
}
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
                        let selected = (start_column..=end_column).contains(&cell.column);
                        let shared_anchor = cell.shared_index.is_some()
                            && cell
                                .formula
                                .as_ref()
                                .is_some_and(|formula| !formula.is_empty());
                        if selected || shared_anchor {
                            let value = xml_batch_cell(
                                cell,
                                &shared_strings,
                                &date_styles,
                                date_1904,
                                &mut shared_formulas,
                            )?;
                            if selected {
                                if let Some(row) = &mut current_row {
                                    row.insert(value.0, value.1);
                                }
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
    value: String,
    formula: Option<String>,
    shared_index: Option<usize>,
    text_target: Option<Vec<u8>>,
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

fn link_batch_cell(link: &str) -> BatchCellData {
    BatchCellData {
        value: link.to_owned(),
        number: None,
        boolean: None,
        date: None,
        datetime: None,
        formula: None,
        cached_value: None,
        link: Some(LinkData {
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
) -> Result<(usize, BatchCellData), String> {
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
            BatchCellData {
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
