// Only sparse edits need sorting. Merge them with the resident blocks on
// each pass, keeping text borrowed from the workbook through ZIP output.
use super::*;
use ruxcel_domain::dense::Scalar;
use ruxcel_domain::operations::style_with_number_format;
use std::hash::{BuildHasher, RandomState};
use std::io::{self, BufWriter, Seek};

type Cell<'a> = (&'a Position, &'a CellValue);

// With formulas the general writer can compress numeric and repetitive
// data better. Switch only if there is enough distinct dense text to
// benefit from inline strings. Bound the scratch set and borrow its keys.
fn has_distinct_text(state: &WorkbookState) -> bool {
    const MIN_DISTINCT: usize = 1024;
    if state.dense.stored_text_count() < MIN_DISTINCT {
        return false;
    }
    let mut seen = HashSet::new();
    state.dense.cells().any(|(pos, value)| {
        matches!(value, Scalar::Text(s) if !s.is_empty()
            && !state.values.contains_key(&pos)
            && seen.insert(s)
            && seen.len() >= MIN_DISTINCT)
    })
}

pub(super) fn supports(state: &WorkbookState) -> bool {
    let mut has_formula = false;
    (!state.dense.is_empty() || state.values.len() >= 1024)
        && simple_layout(state)
        && (!state.dense.is_empty()
            || state
                .styles
                .keys()
                .all(|pos| state.values.contains_key(pos)))
        && state.values.iter().all(|(pos, value)| match value {
            CellValue::Date(_) | CellValue::DateTime(_) => state.styles.contains_key(pos),
            // Functions, arrays and structured expressions may require extra
            // metadata, prefixes or line break repair by the general writer.
            CellValue::Formula(s) => {
                has_formula = true;
                !s.contains(['(', '{', '}', '\r', '#', '@', '[']) && !s.contains("_x")
            }
            _ => Scalar::from_cell(value).is_some(),
        })
        && (!has_formula || has_distinct_text(state))
}

#[derive(Default)]
struct Sheet<'a> {
    sparse: Vec<Cell<'a>>,
    bounds: Option<BlockBounds>,
}

impl<'a> Sheet<'a> {
    // An override wins, including Blank. Its old automatic format still
    // applies unless an explicit style superseded it or a clear removed it.
    fn cells<'s>(
        &'s self,
        state: &'a WorkbookState,
        sheet: usize,
    ) -> impl Iterator<Item = (Position, Option<Scalar<'a>>, Option<&'a str>)> + 's
    where
        'a: 's,
    {
        let mut sparse = self.sparse.iter().copied().peekable();
        let mut dense = state.dense.sheet_cells(sheet).peekable();
        std::iter::from_fn(move || loop {
            let pos = match (sparse.peek(), dense.peek()) {
                (Some((p, _)), Some((q, _))) => (**p).min(*q),
                (Some((p, _)), None) => **p,
                (None, Some((q, _))) => *q,
                (None, None) => return None,
            };
            let base = dense.next_if(|(p, _)| *p == pos).map(|(_, v)| v);
            let value = if let Some((_, v)) = sparse.next_if(|(p, _)| **p == pos) {
                // Only formulas pass supports without a scalar value.
                Scalar::from_cell(v)
            } else {
                base
            };
            let format = base.and_then(|v| v.format(&state.defaults));
            if !matches!(value, Some(Scalar::Blank))
                || format.is_some()
                || state.styles.contains_key(&pos)
            {
                return Some((pos, value, format));
            }
        })
    }
}

struct Strings<'a> {
    ids: HashMap<&'a str, usize>,
    entries: Vec<&'a str>,
    count: usize,
}

impl<'a> Strings<'a> {
    fn new(
        state: &'a WorkbookState,
        sheets: &mut [Sheet<'a>],
        samples: &mut HashMap<&'a str, Position>,
    ) -> Self {
        // Count hash buckets first. Collisions only admit extra candidates
        // to the exact pass. Even a late or widely spaced eighth use counts.
        const MIN_USES: usize = 8;
        let hash = RandomState::new();
        let size = (state.values.len() + state.dense.stored_text_count())
            .min(1 << 22)
            .next_power_of_two();
        let mut counts = vec![0u8; size];
        #[expect(
            clippy::cast_possible_truncation,
            reason = "the mask uses only the low bits of the hash"
        )]
        let index = |text: &str| hash.hash_one(text) as usize & (size - 1);
        for (sheet, rows) in sheets.iter_mut().enumerate() {
            rows.sparse.sort_unstable_by_key(|(pos, _)| **pos);
            let mut bounds: Option<BlockBounds> = None;
            for (pos @ (_, row, col), value, format) in rows.cells(state, sheet) {
                let b = bounds.get_or_insert(BlockBounds {
                    sheet,
                    first_row: row,
                    last_row: row,
                    first_column: col,
                    last_column: col,
                });
                b.last_row = row;
                b.first_column = b.first_column.min(col);
                b.last_column = b.last_column.max(col);
                if let Some(code) = format {
                    if !state.styles.contains_key(&pos) {
                        samples.entry(code).or_insert(pos);
                    }
                }
                if let Some(Scalar::Text(text)) = value {
                    let n = &mut counts[index(text)];
                    *n = n.saturating_add(1);
                }
            }
            rows.bounds = bounds;
        }

        let mut uses = HashMap::new();
        let mut ids = HashMap::new();
        let mut entries = Vec::new();
        let mut count = 0;
        for (sheet, rows) in sheets.iter().enumerate() {
            for (_, value, _) in rows.cells(state, sheet) {
                let Some(Scalar::Text(text)) = value else {
                    continue;
                };
                if text.is_empty() || usize::from(counts[index(text)]) < MIN_USES {
                    continue;
                }
                let n = uses.entry(text).or_insert(0usize);
                *n += 1;
                if *n == MIN_USES {
                    ids.insert(text, entries.len());
                    entries.push(text);
                    count += MIN_USES;
                } else if *n > MIN_USES {
                    count += 1;
                }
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

#[cold]
fn write_expression(out: &mut impl Write, state: &WorkbookState, pos: Position) -> io::Result<()> {
    let CellValue::Formula(f) = &state.values[&pos] else {
        unreachable!("checked by supports")
    };
    let (kind, cache) = formula_cache_xml(state.formula_caches.get(&pos));
    let expression = xml_escape(&writer_formula(f).to_string_value());
    write!(out, "{kind}><f>{expression}</f>{cache}</c>")
}

fn write_rows<'a>(
    out: &mut impl Write,
    cells: impl Iterator<Item = (Position, Option<Scalar<'a>>, Option<&'a str>)>,
    styles: &CellStyleIds,
    samples: &HashMap<&str, Position>,
    strings: &Strings<'_>,
    state: &WorkbookState,
) -> io::Result<()> {
    let mut previous = None;
    for (pos @ (_, row, col), value, format) in cells {
        if previous != Some(row) {
            if previous.is_some() {
                out.write_all(b"</row>")?;
            }
            write!(out, r#"<row r="{}">"#, row + 1)?;
            previous = Some(row);
        }
        // A validated column fits in three letters (A through XFD).
        // Write the reference without allocating either letters or A1.
        let mut letters = [0; 3];
        let mut start = letters.len();
        let mut column = col + 1;
        while column != 0 {
            column -= 1;
            start -= 1;
            #[expect(clippy::cast_possible_truncation, reason = "the remainder is in 0..26")]
            let letter = (column % 26) as u8;
            letters[start] = b'A' + letter;
            column /= 26;
        }
        out.write_all(b"<c r=\"")?;
        out.write_all(&letters[start..])?;
        write!(out, r#"{}""#, row + 1)?;
        if let Some(id) = styles
            .get(&pos)
            .or_else(|| styles.get(samples.get(format?)?))
        {
            write!(out, r#" s="{id}""#)?;
        }
        let Some(value) = value else {
            write_expression(out, state, pos)?;
            continue;
        };
        let date_1904 = state.date_1904;
        match value {
            Scalar::Blank => out.write_all(b"/>")?,
            Scalar::Text(text) => {
                if let Some(id) = strings.ids.get(text) {
                    write!(out, r#" t="s"><v>{id}</v></c>"#)?;
                } else if !text.starts_with(' ')
                    && !text.ends_with(' ')
                    && text.bytes().all(|b| {
                        (b' '..=b'~').contains(&b) && !matches!(b, b'&' | b'<' | b'>' | b'_')
                    })
                {
                    // Plain ASCII needs neither XString escapes nor xml:space.
                    write!(out, r#" t="inlineStr"><is><t>{text}</t></is></c>"#)?;
                } else {
                    write!(out, r#" t="inlineStr"><is>{}</is></c>"#, inline_text(text))?;
                }
            }
            Scalar::Boolean(b) => write!(out, r#" t="b"><v>{}</v></c>"#, u8::from(b))?,
            Scalar::Number(n) => write!(out, "><v>{n}</v></c>")?,
            Scalar::Date(day) => write!(out, "><v>{}</v></c>", date_to_serial(day, date_1904))?,
            Scalar::DateTime(dt) => {
                write!(out, "><v>{}</v></c>", datetime_to_serial(dt, date_1904))?
            }
        }
    }
    if previous.is_some() {
        out.write_all(b"</row>")?;
    }
    Ok(())
}

// Keep a single copy of the ZIP and XML writer for both output buffers.
trait Sink: Write + Read + Seek {}
impl<T: Write + Read + Seek> Sink for T {}

pub(super) fn write<W: Write + Read + Seek>(
    state: &WorkbookState,
    mut sink: W,
) -> Result<W, ApplicationError> {
    write_to(state, &mut sink)?;
    Ok(sink)
}

// Let rust_xlsxwriter supply the workbook, sheet envelopes, dimensions and
// relationships. Only the two corner markers enter its cell table. Replace
// the complete sheetData and (when needed) SST while deflating each once.
fn write_to(state: &WorkbookState, sink: &mut dyn Sink) -> Result<(), ApplicationError> {
    let mut sheets: Vec<_> = state.worksheets.iter().map(|_| Sheet::default()).collect();
    for (pos, v) in &state.values {
        sheets[pos.0].sparse.push((pos, v));
    }
    for pos in state.styles.keys() {
        if !state.values.contains_key(pos) && state.dense.get(*pos).is_none() {
            sheets[pos.0].sparse.push((pos, &CellValue::Blank));
        }
    }
    let mut samples = HashMap::new();
    let strings = Strings::new(state, &mut sheets, &mut samples);
    let mut book = XlsxWorkbook::new();
    for (sheet, name) in state.worksheets.iter().enumerate() {
        let worksheet = book.add_worksheet();
        let error = |e: XlsxError| DomainError::new(format!("{name}: {e}"));
        worksheet.set_name(name).map_err(error)?;
        if let Some(b) = sheets[sheet].bounds {
            let (left, right) = (b.first_column, b.last_column);
            worksheet
                .write_number(xlsx_row(b.first_row)?, xlsx_column(left)?, 0.0)
                .map_err(error)?;
            if strings.entries.is_empty() {
                worksheet.write_number(xlsx_row(b.last_row)?, xlsx_column(right)?, 0.0)
            } else {
                worksheet.write_string(xlsx_row(b.last_row)?, xlsx_column(right)?, "sst")
            }
            .map_err(error)?;
        }
    }
    let mut buffer = ZipBuffer::default();
    book.save_to_writer(&mut buffer)
        .map_err(|e| ApplicationError::External(format!("classic ZIP: {e}")))?;
    let shell = buffer.into_bytes().map_err(ApplicationError::External)?;
    assemble(sink, shell, &sheets, state, &strings, &samples).map_err(ApplicationError::External)
}

fn assemble(
    sink: &mut dyn Sink,
    shell: Vec<u8>,
    sheets: &[Sheet<'_>],
    state: &WorkbookState,
    strings: &Strings<'_>,
    samples: &HashMap<&str, Position>,
) -> Result<(), String> {
    let implicit: Vec<_> = samples
        .iter()
        .map(|(&code, &pos)| {
            (
                pos,
                style_with_number_format(default_style(), code.to_owned()),
            )
        })
        .collect();
    let (styles, style_xml, _) =
        patch_xlsx_styles(&shell, state, CellStyleIds::new(), None, &implicit)?;
    let mut package = ZipArchive::new(Cursor::new(shell)).map_err(|e| e.to_string())?;
    let mut output = ZipWriter::new(ZipBuffer(sink));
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
        } else if let Some((rows, bounds)) = name
            .strip_prefix("xl/worksheets/sheet")
            .and_then(|s| s.strip_suffix(".xml"))
            .and_then(|s| s.parse::<usize>().ok())
            .and_then(|n| sheets.get(n.checked_sub(1)?))
            .and_then(|rows| Some((rows, rows.bounds?)))
        {
            let xml = std::str::from_utf8(&contents).map_err(|e| e.to_string())?;
            let (before, data) = xml.split_once("<sheetData>").ok_or("missing sheetData")?;
            let (_, after) = data
                .split_once("</sheetData>")
                .ok_or("missing sheetData end")?;
            classic_zip::start_part(&mut output, name)?;
            let mut out = BufWriter::new(&mut output);
            write!(out, "{before}<sheetData>").map_err(error)?;
            write_rows(
                &mut out,
                rows.cells(state, bounds.sheet),
                &styles,
                samples,
                strings,
                state,
            )
            .map_err(error)?;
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
    classic_zip::finish_to(output).map(|_| ())
}
