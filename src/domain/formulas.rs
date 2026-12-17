use std::ops::Range;

use unicase::UniCase;

use super::error::DomainError;
use super::limits::{MAX_COLUMNS, MAX_ROWS};
use super::template::TemplateBlock;
use super::workbook::TableData;

pub fn references_rows(
    formula: &str,
    formula_sheet: usize,
    block: &TemplateBlock,
    worksheets: &[String],
    tables: &[TableData],
) -> bool {
    let mut index = 0;
    let local_sheet = &worksheets[formula_sheet];
    let row_index = |digits: Range<usize>| worksheet_row(&formula[digits]).map(|row| row - 1);
    while index < formula.len() {
        // Template only inspects A1 references. A token unsafe to shift (e.g. INDIRECT)
        // does not prevent a later reference from intersecting the block.
        let Ok(Some(reference)) = next_reference(
            formula,
            &mut index,
            worksheets,
            tables,
            ReferenceUse::Template(local_sheet),
        ) else {
            continue;
        };
        if reference.sheet.unwrap_or(local_sheet) != worksheets[block.sheet] {
            continue;
        }
        let (first, last) = match reference.rows {
            ReferenceRows::Cells { first, last } => {
                let Some(first) = row_index(first) else {
                    continue;
                };
                (first, last.and_then(row_index).unwrap_or(first))
            }
            ReferenceRows::Whole { first, last } => (first, last),
        };
        if first.min(last) <= block.last_row && first.max(last) >= block.first_row {
            return true;
        }
    }
    false
}

pub fn shift_rows(
    formula: &str,
    formula_sheet: &str,
    target_sheet: &str,
    inserted_row: usize,
    count: usize,
    worksheets: &[String],
    tables: &[TableData],
) -> Result<String, DomainError> {
    let mut output = String::with_capacity(formula.len());
    let mut copied = 0;
    let mut index = 0;
    while let Some(reference) = next_reference(
        formula,
        &mut index,
        worksheets,
        tables,
        ReferenceUse::InsertRows,
    )? {
        let sheet = reference.sheet.unwrap_or(formula_sheet);
        let ReferenceRows::Cells { first, last } = reference.rows else {
            return Err(DomainError::new(
                "insert_rows: unsupported whole row or column range",
            ));
        };
        for digits in std::iter::once(first).chain(last) {
            output.push_str(&formula[copied..digits.start]);
            copied = digits.end;
            let number = &formula[digits];
            let row = worksheet_row(number)
                .ok_or_else(|| DomainError::new("insert_rows: invalid A1 reference"))?;
            if sheet.eq_ignore_ascii_case(target_sheet) && row > inserted_row {
                let shifted = row
                    .checked_add(count)
                    .filter(|&value| value <= MAX_ROWS)
                    .ok_or_else(|| {
                        DomainError::new("insert_rows: formula reference exceeds worksheet bounds")
                    })?;
                output.push_str(&shifted.to_string());
            } else {
                output.push_str(number);
            }
        }
    }
    output.push_str(&formula[copied..]);
    Ok(output)
}

fn worksheet_row(digits: &str) -> Option<usize> {
    digits
        .parse()
        .ok()
        .filter(|row| (1..=MAX_ROWS).contains(row))
}

struct A1Reference<'a> {
    sheet: Option<&'a str>,
    rows: ReferenceRows,
}

enum ReferenceRows {
    // Byte ranges of the row numbers, needed when rewriting cell references.
    Cells {
        first: Range<usize>,
        last: Option<Range<usize>>,
    },
    // Whole rows and columns are inspected by Template but cannot be shifted.
    Whole {
        first: usize,
        last: usize,
    },
}

enum ReferenceUse<'a> {
    Template(&'a str),
    InsertRows,
}

fn next_reference<'a>(
    formula: &'a str,
    cursor: &mut usize,
    worksheets: &'a [String],
    tables: &[TableData],
    usage: ReferenceUse<'_>,
) -> Result<Option<A1Reference<'a>>, DomainError> {
    let bytes = formula.as_bytes();
    while *cursor < bytes.len() {
        let mut index = *cursor;
        let rest = &formula[index..];
        // Advance on unsupported tokens too, always to a UTF-8 boundary.
        *cursor += rest.chars().next().unwrap().len_utf8();
        let name_start = index == 0 || !is_name_byte(bytes[index - 1]);
        let qualifier = if name_start {
            worksheet_prefix(rest, worksheets)
        } else {
            None
        };
        match bytes[index] {
            b'"' => {
                // Doubled quotes close one literal segment and immediately open the next.
                *cursor = bytes.len();
                let end = rest[1..]
                    .find('"')
                    .ok_or_else(|| DomainError::new("insert_rows: unterminated string"))?;
                *cursor = index + end + 2;
                continue;
            }
            b'[' if qualifier.is_none() => {
                *cursor = structured_reference_end(bytes, index)?;
                continue;
            }
            b'#' | b'!' | b':' | b']' => {
                return Err(DomainError::new(
                    "insert_rows: unsupported formula construct",
                ));
            }
            _ => {}
        }

        if (name_start || bytes[index - 1] == b'.')
            && rest
                .split_at_checked("INDIRECT".len())
                .is_some_and(|(name, args)| {
                    name.eq_ignore_ascii_case("INDIRECT") && args.trim_start().starts_with('(')
                })
        {
            return Err(DomainError::new(
                "insert_rows: unsupported formula construct",
            ));
        }
        if name_start {
            let sheet = qualifier.map(|(prefix, sheet)| {
                index += prefix.len();
                *cursor = index;
                sheet
            });
            if matches!(usage, ReferenceUse::InsertRows)
                && sheet.is_some_and(|name| !worksheets.iter().any(|local| local == name))
            {
                return Err(DomainError::new(
                    "insert_rows: external or ambiguous sheet reference",
                ));
            }
            let first_sheet = match usage {
                ReferenceUse::Template(local) => sheet.or(Some(local)),
                ReferenceUse::InsertRows => sheet,
            };
            if let Some(first) = a1_reference(bytes, index) {
                let suffix = formula[first.end..].trim_start();
                // A bare name outside the grid can refer to an entire Excel Table.
                let token = &formula[index..first.end];
                if sheet.is_none()
                    && !suffix.starts_with(':')
                    && !token.contains('$')
                    && worksheet_row(&formula[first.clone()]).is_none()
                    && tables
                        .iter()
                        .any(|table| table.name.eq_ignore_ascii_case(token))
                {
                    *cursor = first.end;
                    continue;
                }
                let last = if let Some(after_colon) = suffix.strip_prefix(':') {
                    let last =
                        range_endpoint(after_colon, first_sheet, worksheets).and_then(|endpoint| {
                            a1_reference(bytes, formula.len() - endpoint.len())
                                .ok_or_else(|| DomainError::new("insert_rows: invalid A1 range"))
                        });
                    match usage {
                        ReferenceUse::InsertRows => Some(last?),
                        // Inspect endpoints independently when they do not form one A1 range.
                        ReferenceUse::Template(_) => last.ok(),
                    }
                } else {
                    None
                };
                *cursor = last.as_ref().unwrap_or(&first).end;
                return Ok(Some(A1Reference {
                    sheet,
                    rows: ReferenceRows::Cells { first, last },
                }));
            }
            if let Some((rows, end)) = whole_range(formula, index, first_sheet, worksheets) {
                *cursor = end;
                return Ok(Some(A1Reference { sheet, rows }));
            }
            if sheet.is_some() {
                return Err(DomainError::new(
                    "insert_rows: unsupported qualified reference",
                ));
            }
            if is_r1c1_reference(rest, tables) {
                return Err(DomainError::new("insert_rows: unsupported R1C1 reference"));
            }
        }
        if bytes[index] == b'\'' {
            return Err(DomainError::new("insert_rows: unsupported sheet reference"));
        }
    }
    Ok(None)
}

fn whole_range(
    formula: &str,
    start: usize,
    sheet: Option<&str>,
    worksheets: &[String],
) -> Option<(ReferenceRows, usize)> {
    fn axis(text: &str) -> (&str, &str) {
        let text = text.strip_prefix('$').unwrap_or(text);
        text.split_at(text.bytes().take_while(u8::is_ascii_alphanumeric).count())
    }

    let (first, suffix) = axis(&formula[start..]);
    let endpoint =
        range_endpoint(suffix.trim_start().strip_prefix(':')?, sheet, worksheets).ok()?;
    let (last, tail) = axis(endpoint);
    if first.is_empty()
        || last.is_empty()
        || tail
            .as_bytes()
            .first()
            .is_some_and(|&byte| is_name_byte(byte) || matches!(byte, b'$' | b'(' | b'['))
    {
        return None;
    }
    let (first, last) = if let Some(row) = worksheet_row(first) {
        (row - 1, worksheet_row(last)? - 1)
    } else {
        letters_to_column(&first.to_ascii_uppercase()).ok()?;
        letters_to_column(&last.to_ascii_uppercase()).ok()?;
        (0, MAX_ROWS - 1)
    };
    Some((
        ReferenceRows::Whole { first, last },
        formula.len() - tail.len(),
    ))
}

fn range_endpoint<'a>(
    after_colon: &'a str,
    sheet: Option<&str>,
    worksheets: &[String],
) -> Result<&'a str, DomainError> {
    let endpoint = after_colon.trim_start();
    if let Some((prefix, last_sheet)) = worksheet_prefix(endpoint, worksheets) {
        if sheet != Some(last_sheet) {
            return Err(DomainError::new("insert_rows: unsupported 3D range"));
        }
        return Ok(&endpoint[prefix.len()..]);
    }
    Ok(endpoint)
}

fn structured_reference_end(bytes: &[u8], start: usize) -> Result<usize, DomainError> {
    let mut depth = 1;
    let mut index = start + 1;
    while index < bytes.len() {
        match bytes[index] {
            b'\'' => index += 1, // Escape a special character in a column name.
            b'[' => depth += 1,
            b']' => {
                depth -= 1;
                if depth == 0 {
                    if bytes.get(index + 1).is_some_and(|&byte| is_name_byte(byte)) {
                        return Err(DomainError::new(
                            "insert_rows: external workbook references are not supported",
                        ));
                    }
                    return Ok(index + 1);
                }
            }
            _ => {}
        }
        index += 1;
    }
    Err(DomainError::new(
        "insert_rows: unterminated structured reference",
    ))
}

fn is_name_byte(byte: u8) -> bool {
    byte.is_ascii_alphanumeric() || matches!(byte, b'_' | b'.') || !byte.is_ascii()
}

fn is_r1c1_reference(text: &str, tables: &[TableData]) -> bool {
    if !text.starts_with(['R', 'r']) {
        return false;
    }
    let end = text.bytes().take_while(|&byte| is_name_byte(byte)).count();
    let (name, suffix) = text.split_at(end);
    let Some((row, col)) = name[1..].split_once(['C', 'c']) else {
        return false;
    };
    if !row.is_empty() && worksheet_row(row).is_none() {
        return false;
    }
    if let Some((header, _)) = suffix.strip_prefix('[').and_then(|s| s.split_once(']')) {
        // R2C[-1] can also select column "-1" of a real table named R2C.
        return col.is_empty()
            && header.parse::<isize>().is_ok()
            && !tables.iter().any(|table| {
                table.name.eq_ignore_ascii_case(name) && table.headers.iter().any(|h| h == header)
            });
    }
    !row.is_empty()
        && col
            .parse::<usize>()
            .is_ok_and(|n| (1..=MAX_COLUMNS).contains(&n))
}

pub fn translate_relative(
    formula: &str,
    row_delta: isize,
    column_delta: isize,
) -> Result<String, DomainError> {
    let bytes = formula.as_bytes();
    let mut output = String::with_capacity(formula.len());
    let mut index = 0;
    while index < bytes.len() {
        if !bytes[index].is_ascii() {
            let character = formula[index..]
                .chars()
                .next()
                .expect("valid UTF-8 boundary");
            output.push(character);
            index += character.len_utf8();
            continue;
        }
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
        let column = letters_to_column(&formula[letters_start..letters_end])?;
        let row = formula[digits_start..index]
            .parse::<isize>()
            .map_err(|_| DomainError::new("scan_batches: invalid shared formula reference"))?
            - 1;
        let column = if absolute_column {
            column
        } else {
            column + column_delta
        };
        let row = if absolute_row { row } else { row + row_delta };
        if row < 0 || column < 0 {
            return Err(DomainError::new(
                "scan_batches: shared formula reference moved outside worksheet",
            ));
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

fn letters_to_column(letters: &str) -> Result<isize, DomainError> {
    if letters.len() > 3 || !letters.bytes().all(|letter| letter.is_ascii_uppercase()) {
        return Err(DomainError::new(
            "scan_batches: invalid shared formula reference",
        ));
    }
    let column = letters.bytes().fold(0usize, |column, letter| {
        column * 26 + usize::from(letter - b'A' + 1)
    });
    (column <= 16_384)
        .then_some(column as isize - 1)
        .ok_or_else(|| DomainError::new("scan_batches: invalid shared formula reference"))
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

fn worksheet_prefix<'a>(formula: &'a str, worksheets: &'a [String]) -> Option<(&'a str, &'a str)> {
    let tail = if let Some(mut quoted) = formula.strip_prefix('\'') {
        loop {
            let (_, rest) = quoted.split_once('\'')?;
            if let Some(next) = rest.strip_prefix('\'') {
                quoted = next;
            } else {
                break rest;
            }
        }
    } else {
        let plain = match formula.strip_prefix('[') {
            Some(book) => book.split_once(']')?.1,
            None => formula,
        };
        let length = plain.bytes().take_while(|&byte| is_name_byte(byte)).count();
        if length == 0 {
            return None;
        }
        &plain[length..]
    };
    tail.strip_prefix('!')?;
    let end = formula.len() - tail.len();
    let prefix = &formula[..=end];
    let raw = &formula[..end];
    // Keep an external qualifier intact so its range cannot match a local Worksheet.
    if raw.contains('[') && raw.contains(']') {
        return Some((prefix, raw));
    }
    let unquoted;
    let name = if raw.starts_with('\'') {
        unquoted = raw[1..raw.len() - 1].replace("''", "'");
        unquoted.as_str()
    } else {
        raw
    };
    if let Some(worksheet) = worksheets
        .iter()
        .find(|worksheet| *worksheet == name)
        .or_else(|| {
            worksheets
                .iter()
                .find(|worksheet| worksheet.eq_ignore_ascii_case(name))
        })
    {
        return Some((prefix, worksheet.as_str()));
    }
    let mut matches = worksheets
        .iter()
        .filter(|worksheet| UniCase::unicode(worksheet.as_str()) == UniCase::unicode(name));
    let first = matches.next()?;
    // Keep an ambiguous qualifier so Template cannot mistake it for a local reference.
    let sheet = if matches.next().is_none() {
        first.as_str()
    } else {
        raw
    };
    Some((prefix, sheet))
}

fn a1_reference(bytes: &[u8], start: usize) -> Option<Range<usize>> {
    if start > 0 && is_name_byte(bytes[start - 1]) {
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
    if column > MAX_COLUMNS {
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
        || matches!(bytes.get(index), Some(b'(' | b'['))
        || bytes.get(index).is_some_and(|&byte| is_name_byte(byte))
    {
        return None;
    }
    Some(row_start..index)
}

#[cfg(test)]
mod tests {
    use super::{references_rows, shift_rows, translate_relative, TemplateBlock};

    #[test]
    fn resolves_exact_cyrillic_sheet_names_without_guessing_an_ambiguous_match() {
        let sheets = ["Лист".into(), "лист".into(), "Other".into()];
        let block = TemplateBlock {
            sheet: 1,
            first_row: 2,
            last_row: 4,
            name: "items".into(),
        };
        let intersects = |formula, sheet| references_rows(formula, sheet, &block, &sheets, &[]);
        let shift = |formula, target| shift_rows(formula, "Other", target, 1, 1, &sheets, &[]);

        assert!(intersects("=SUM('лист'!A1:A7)", 2));
        assert!(!intersects("=SUM('Лист'!A1:A7)", 2));
        assert!(!intersects("=SUM('ЛИСТ'!A1:A7)", 1));
        assert!(shift("='ЛИСТ'!A2", "Лист").is_err());
        let formula = "='Лист'!A2+'лист'!A2";
        assert_eq!(shift(formula, "Лист").unwrap(), "='Лист'!A3+'лист'!A2");
        assert_eq!(shift(formula, "лист").unwrap(), "='Лист'!A2+'лист'!A3");
    }

    #[test]
    fn template_checks_each_qualified_endpoint_and_only_spans_a_single_sheet() {
        let sheets = ["Лист".into(), "Data".into(), "Other".into()];
        let block = TemplateBlock {
            sheet: 1,
            first_row: 2,
            last_row: 4,
            name: "items".into(),
        };
        let intersects = |formula, sheet| references_rows(formula, sheet, &block, &sheets, &[]);

        assert!(intersects("=SUM(A1:A7)", 1));
        assert!(!intersects("=SUM(A1:A7)", 2));
        assert!(intersects("=SUM(A1:Data!A7)", 1));
        assert!(!intersects("=SUM(A1:Data!A7)", 2));
        assert!(intersects("=SUM(Data!A3:Other!A7)", 2));
        assert!(intersects("=SUM(Other!A1:Data!A4)", 2));
        assert!(!intersects("=SUM(Data!A1:Other!A7)", 2));
        assert!(intersects("=SUM(Data!A3:INDEX(Data!A1,1,1))", 2));
    }

    #[test]
    fn translates_shared_formula_with_utf8_sheet_name() {
        assert_eq!(
            translate_relative(r#"='Лист'!B1+"текст A1"+$C$2"#, 0, 1).unwrap(),
            r#"='Лист'!C1+"текст A1"+$C$2"#
        );
        assert_eq!(translate_relative("=A1+$B2", 1, 1).unwrap(), "=B2+$B3");
    }

    #[test]
    fn shifts_relative_and_qualified_a1_references() {
        assert_eq!(
            shift_rows(
                "=$A1+A$2+'Other Sheet'!A2",
                "Report",
                "Report",
                1,
                2,
                &["Report".into(), "Other Sheet".into()],
                &[],
            )
            .unwrap(),
            "=$A1+A$4+'Other Sheet'!A2"
        );
    }

    #[test]
    fn shifts_a_quoted_range_without_touching_table_columns_or_other_sheets() {
        let sheets = ["Лист 'Q2'".into(), "Report".into()];
        let formula = "=SUM('Лист ''Q2'''!$A2 : B$4)+SUM(Items[[#Data],[Q2]])+A2";

        let shifted = shift_rows(formula, "Report", "Лист 'Q2'", 1, 1, &sheets, &[]).unwrap();

        assert_eq!(
            shifted,
            "=SUM('Лист ''Q2'''!$A3 : B$5)+SUM(Items[[#Data],[Q2]])+A2"
        );
    }

    #[test]
    fn checks_both_ends_against_the_last_row_on_the_inserted_sheet() {
        let sheets = ["Data".into(), "Report".into()];
        let shift = |formula| shift_rows(formula, "Report", "Data", 1, 2, &sheets, &[]);

        assert!(shift("=Data!A1048576").is_err());
        assert!(shift("=SUM(Data!$A2:B$1048575)").is_err());
        assert_eq!(
            shift("=SUM(Data!$A2:B$1048574)+A1048576").unwrap(),
            "=SUM(Data!$A4:B$1048576)+A1048576"
        );
    }

    #[test]
    fn ignores_references_in_excel_string_literals() {
        assert_eq!(
            shift_rows(
                "=\"A2 \"\"A3\"\"\"&A2",
                "Report",
                "Report",
                1,
                2,
                &["Report".into()],
                &[],
            )
            .unwrap(),
            "=\"A2 \"\"A3\"\"\"&A4"
        );
    }
}
