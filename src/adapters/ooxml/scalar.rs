// Keep WorkbookState editable. Only the sorted references and string indices
// are additional per-cell storage during serialization.
use super::*;
use std::io::{self, BufWriter};

type Cell<'a> = (&'a Position, &'a CellValue);

pub(super) fn supports(state: &WorkbookState) -> bool {
    state.values.len() >= 1024
        && simple_layout(state)
        && state
            .styles
            .keys()
            .all(|pos| state.values.contains_key(pos))
        && state.values.iter().all(|(pos, value)| match value {
            CellValue::Number(n) => n.is_finite(),
            CellValue::Boolean(_) | CellValue::Text(_) | CellValue::Blank => true,
            CellValue::Date(_) | CellValue::DateTime(_) => state.styles.contains_key(pos),
            _ => false,
        })
}

struct Strings<'a> {
    ids: HashMap<&'a str, usize>,
    entries: Vec<&'a str>,
    count: usize,
}

impl<'a> Strings<'a> {
    fn new(cells: &[Cell<'a>]) -> Self {
        // A separate SST part and its cell indices only paid for themselves
        // with frequent reuse in the equal-length text controls (O15).
        const MIN_USES: usize = 8;
        let mut uses = HashMap::new();
        let mut ids = HashMap::new();
        let mut entries = Vec::new();
        let mut count = 0;
        for (_, value) in cells {
            let CellValue::Text(text) = value else {
                continue;
            };
            if text.is_empty() {
                continue;
            }
            let n = uses.entry(text.as_str()).or_insert(0usize);
            *n += 1;
            if *n == MIN_USES {
                ids.insert(text.as_str(), entries.len());
                entries.push(text.as_str());
                count += MIN_USES;
            } else if *n > MIN_USES {
                count += 1;
            }
        }
        Self {
            ids,
            entries,
            count,
        }
    }

    fn write(&self, out: &mut impl Write) -> io::Result<()> {
        write!(
            out,
            r#"<sst xmlns="{MAIN_NS}" count="{}" uniqueCount="{}">"#,
            self.count,
            self.entries.len()
        )?;
        for text in &self.entries {
            write!(out, "<si>{}</si>", inline_text(text))?;
        }
        out.write_all(b"</sst>")
    }
}

fn write_rows(
    out: &mut impl Write,
    cells: &[Cell<'_>],
    styles: &CellStyleIds,
    strings: &Strings<'_>,
    date_1904: bool,
) -> io::Result<()> {
    let mut previous = None;
    for &(pos @ &(_, row, col), value) in cells {
        if previous != Some(row) {
            if previous.is_some() {
                out.write_all(b"</row>")?;
            }
            write!(out, r#"<row r="{}">"#, row + 1)?;
            previous = Some(row);
        }
        write!(out, r#"<c r="{}""#, cell_reference(row, col))?;
        if let Some(id) = styles.get(pos) {
            write!(out, r#" s="{id}""#)?;
        }
        match value {
            CellValue::Blank => out.write_all(b"/>")?,
            CellValue::Text(text) => {
                if let Some(id) = strings.ids.get(text.as_str()) {
                    write!(out, r#" t="s"><v>{id}</v></c>"#)?;
                } else {
                    write!(out, r#" t="inlineStr"><is>{}</is></c>"#, inline_text(text))?;
                }
            }
            CellValue::Boolean(b) => write!(out, r#" t="b"><v>{}</v></c>"#, u8::from(*b))?,
            CellValue::Number(n) => write!(out, "><v>{n}</v></c>")?,
            CellValue::Date(day) => write!(out, "><v>{}</v></c>", date_to_serial(day, date_1904))?,
            CellValue::DateTime(dt) => {
                write!(out, "><v>{}</v></c>", datetime_to_serial(dt, date_1904))?
            }
            _ => unreachable!("checked by supports"),
        }
    }
    if previous.is_some() {
        out.write_all(b"</row>")?;
    }
    Ok(())
}

// Let rust_xlsxwriter supply the workbook, sheet envelopes, dimensions and
// relationships. Only the two corner markers enter its cell table. Replace
// the complete sheetData and (when needed) SST while deflating each once.
pub(super) fn write(state: &WorkbookState) -> Result<Vec<u8>, ApplicationError> {
    let mut cells: Vec<_> = state
        .values
        .iter()
        .filter(|(pos, v)| !matches!(v, CellValue::Blank) || state.styles.contains_key(*pos))
        .collect();
    cells.sort_unstable_by_key(|(pos, _)| **pos);
    let strings = Strings::new(&cells);
    let mut book = XlsxWorkbook::new();
    let mut sheets = Vec::new();
    let mut rest = cells.as_slice();
    for (sheet, name) in state.worksheets.iter().enumerate() {
        let n = rest.partition_point(|(pos, _)| pos.0 == sheet);
        let (rows, next) = rest.split_at(n);
        sheets.push(rows);
        rest = next;
        let worksheet = book.add_worksheet();
        let error = |e: XlsxError| DomainError::new(format!("{name}: {e}"));
        worksheet.set_name(name).map_err(error)?;
        if let (Some((first, _)), Some((last, _))) = (rows.first(), rows.last()) {
            let left = rows.iter().map(|(pos, _)| pos.2).min().unwrap();
            let right = rows.iter().map(|(pos, _)| pos.2).max().unwrap();
            worksheet
                .write_number(first.1 as u32, left as u16, 0.0)
                .map_err(error)?;
            if strings.entries.is_empty() {
                worksheet.write_number(last.1 as u32, right as u16, 0.0)
            } else {
                worksheet.write_string(last.1 as u32, right as u16, "sst")
            }
            .map_err(error)?;
        }
    }
    let mut buffer = ZipBuffer::default();
    book.save_to_writer(&mut buffer)
        .map_err(|e| ApplicationError::External(format!("classic ZIP: {e}")))?;
    let shell = buffer.into_bytes().map_err(ApplicationError::External)?;
    assemble(shell, &sheets, state, &strings).map_err(ApplicationError::External)
}

fn assemble(
    shell: Vec<u8>,
    sheets: &[&[Cell<'_>]],
    state: &WorkbookState,
    strings: &Strings<'_>,
) -> Result<Vec<u8>, String> {
    let (styles, style_xml, _) = patch_xlsx_styles(&shell, state, CellStyleIds::new(), None)?;
    let mut package = ZipArchive::new(Cursor::new(shell)).map_err(|e| e.to_string())?;
    let mut output = ZipWriter::new(ZipBuffer::default());
    for i in 0..package.len() {
        let mut file = package.by_index(i).map_err(|e| e.to_string())?;
        let mut contents = Vec::new();
        file.read_to_end(&mut contents).map_err(|e| e.to_string())?;
        let name = file.name();
        let error = |e: io::Error| format!("classic ZIP: {name}: {e}");
        if name == SHARED_STRINGS_PART {
            classic_zip::start_part(&mut output, name)?;
            let mut out = BufWriter::new(&mut output);
            strings.write(&mut out).map_err(error)?;
            out.flush().map_err(error)?;
        } else if let Some(rows) = name
            .strip_prefix("xl/worksheets/sheet")
            .and_then(|s| s.strip_suffix(".xml"))
            .and_then(|s| s.parse::<usize>().ok())
            .and_then(|n| sheets.get(n - 1))
            .filter(|rows| !rows.is_empty())
        {
            let xml = std::str::from_utf8(&contents).map_err(|e| e.to_string())?;
            let (before, data) = xml.split_once("<sheetData>").ok_or("missing sheetData")?;
            let (_, after) = data
                .split_once("</sheetData>")
                .ok_or("missing sheetData end")?;
            classic_zip::start_part(&mut output, name)?;
            let mut out = BufWriter::new(&mut output);
            write!(out, "{before}<sheetData>").map_err(error)?;
            write_rows(&mut out, rows, &styles, strings, state.date_1904).map_err(error)?;
            write!(out, "</sheetData>{after}").map_err(error)?;
            out.flush().map_err(error)?;
        } else {
            if name == STYLES_PART {
                if let Some(xml) = &style_xml {
                    contents = xml.as_bytes().to_vec();
                }
            }
            classic_zip::write_part(&mut output, name, &[&contents])?;
        }
    }
    classic_zip::finish(output)
}
