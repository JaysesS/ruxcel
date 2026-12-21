use std::ops::Range;

use unicase::UniCase;

use super::error::DomainError;
use super::limits::{MAX_COLUMNS, MAX_ROWS};
use super::template::TemplateBlock;
use super::workbook::TableData;

const MAX_EXPRESSION_CHARS: usize = 8_192;

pub type StoredFormulaLength = fn(&str) -> usize;

pub fn cell_reference(row: usize, column: usize) -> String {
    let letters = column_letters(column + 1, false);
    format!("{letters}{}", row + 1)
}

pub fn validate_length(
    expression: &str,
    stored_length: Option<StoredFormulaLength>,
) -> Result<(), DomainError> {
    let body = expression.strip_prefix('=').unwrap_or(expression);
    if body.chars().count() > MAX_EXPRESSION_CHARS
        || stored_length.is_some_and(|length| length(expression) > MAX_EXPRESSION_CHARS)
    {
        return Err(DomainError::new(format!(
            "formula exceeds {MAX_EXPRESSION_CHARS} characters"
        )));
    }
    Ok(())
}

pub fn validate_length_at(
    expression: &str,
    sheet: &str,
    row: usize,
    column: usize,
    stored_length: Option<StoredFormulaLength>,
) -> Result<(), DomainError> {
    validate_length(expression, stored_length).map_err(|error| {
        DomainError::new(format!("{sheet}!{}: {error}", cell_reference(row, column)))
    })
}

pub fn table_subtotals(table: &TableData) -> impl Iterator<Item = (usize, String)> + '_ {
    table
        .headers
        .iter()
        .enumerate()
        .filter_map(|(offset, header)| {
            let function = match table.totals.as_ref()?.get(header)?.as_str() {
                "sum" => 109,
                "average" => 101,
                "count" => 103,
                "min" => 105,
                "max" => 104,
                _ => return None,
            };
            let column = table.first_column + offset;
            let reference = subtotal_reference(table, column, header);
            Some((column, format!("=SUBTOTAL({function},{reference})")))
        })
}

fn subtotal_reference(table: &TableData, column: usize, header: &str) -> String {
    // Escaping controls can address a different column. A function-like header
    // such as FILTER(X) can also be rewritten as a dynamic array formula.
    if header
        .contains(|ch| matches!(ch, '\0'..='\u{8}' | '\u{b}'..='\u{1f}' | '\u{fffe}' | '\u{ffff}'))
        || header
            .as_bytes()
            .windows(2)
            .any(|pair| pair[0].is_ascii_alphanumeric() && pair[1] == b'(')
    {
        let letters = column_letters(column + 1, false);
        return format!(
            "{letters}{}:{letters}{}",
            table.first_body_row() + 1,
            table.last_row
        );
    }
    let mut reference = String::from("[");
    for ch in header.chars() {
        if matches!(ch, '\'' | '[' | ']' | '#' | '@') {
            reference.push('\'');
        }
        reference.push(ch);
    }
    reference.push(']');
    reference
}

pub fn references_rows(
    formula: &str,
    formula_sheet: usize,
    block: &TemplateBlock,
    worksheets: &[String],
    tables: &[TableData],
) -> bool {
    let mut index = 0;
    let local_sheet = &worksheets[formula_sheet];
    let row_index = |cell: CellReference| worksheet_row(&formula[cell.digits]).map(|row| row - 1);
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
            ReferenceRows::WholeRows(first, last) => (first.value - 1, last.value - 1),
            ReferenceRows::WholeColumns(..) => (0, MAX_ROWS - 1),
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
        for cell in std::iter::once(first).chain(last) {
            let digits = cell.digits;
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
    Cells {
        first: CellReference,
        last: Option<CellReference>,
    },
    WholeRows(Coordinate, Coordinate),
    WholeColumns(Coordinate, Coordinate),
}

struct CellReference {
    column: Coordinate,
    digits: Range<usize>,
}

struct Coordinate {
    text: Range<usize>,
    value: usize,
}

#[derive(Clone, Copy)]
enum ReferenceUse<'a> {
    Template(&'a str),
    InsertRows,
    Shared,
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
        let Some(ch) = rest.chars().next() else { break };
        *cursor += ch.len_utf8();
        let name_start = index == 0 || !is_name_byte(bytes[index - 1]);
        let qualifier = if name_start {
            worksheet_prefix(rest, worksheets, usage)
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
                ReferenceUse::InsertRows | ReferenceUse::Shared => sheet,
            };
            if let Some(first) = a1_reference(bytes, index) {
                let suffix = formula[first.digits.end..].trim_start();
                // A bare name outside the grid can refer to an entire Excel Table.
                let token = &formula[index..first.digits.end];
                if sheet.is_none()
                    && !suffix.starts_with(':')
                    && !token.contains('$')
                    && worksheet_row(&formula[first.digits.clone()]).is_none()
                    && tables
                        .iter()
                        .any(|table| table.name.eq_ignore_ascii_case(token))
                {
                    *cursor = first.digits.end;
                    continue;
                }
                let last = if let Some(after_colon) = suffix.strip_prefix(':') {
                    let last = range_endpoint(after_colon, first_sheet, worksheets, usage)
                        .and_then(|endpoint| {
                            a1_reference(bytes, formula.len() - endpoint.len())
                                .ok_or_else(|| DomainError::new("insert_rows: invalid A1 range"))
                        });
                    match usage {
                        ReferenceUse::InsertRows => Some(last?),
                        // Inspect endpoints independently when they do not form one A1 range.
                        ReferenceUse::Template(_) | ReferenceUse::Shared => last.ok(),
                    }
                } else {
                    None
                };
                *cursor = last.as_ref().unwrap_or(&first).digits.end;
                return Ok(Some(A1Reference {
                    sheet,
                    rows: ReferenceRows::Cells { first, last },
                }));
            }
            if let Some((rows, end)) = whole_range(formula, index, first_sheet, worksheets, usage) {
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
    usage: ReferenceUse<'_>,
) -> Option<(ReferenceRows, usize)> {
    fn axis(text: &str) -> (&str, &str) {
        let text = text.strip_prefix('$').unwrap_or(text);
        text.split_at(text.bytes().take_while(u8::is_ascii_alphanumeric).count())
    }

    let (first, suffix) = axis(&formula[start..]);
    let endpoint = range_endpoint(
        suffix.trim_start().strip_prefix(':')?,
        sheet,
        worksheets,
        usage,
    )
    .ok()?;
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
    let first_end = formula.len() - suffix.len();
    let last_end = formula.len() - tail.len();
    let start = |value| Coordinate {
        text: first_end - first.len()..first_end,
        value,
    };
    let end = |value| Coordinate {
        text: last_end - last.len()..last_end,
        value,
    };
    let rows = if let Some(row) = worksheet_row(first) {
        ReferenceRows::WholeRows(start(row), end(worksheet_row(last)?))
    } else {
        ReferenceRows::WholeColumns(
            start(letters_to_column(first.as_bytes())?),
            end(letters_to_column(last.as_bytes())?),
        )
    };
    Some((rows, last_end))
}

fn range_endpoint<'a>(
    after_colon: &'a str,
    sheet: Option<&str>,
    worksheets: &[String],
    usage: ReferenceUse<'_>,
) -> Result<&'a str, DomainError> {
    let endpoint = after_colon.trim_start();
    if let Some((prefix, last_sheet)) = worksheet_prefix(endpoint, worksheets, usage) {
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
    byte.is_ascii_alphanumeric() || matches!(byte, b'_' | b'.' | b'\\') || !byte.is_ascii()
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
    worksheets: &[String],
) -> Result<String, DomainError> {
    let mut output = String::with_capacity(formula.len());
    let mut copied = 0;
    let mut translate = |Coordinate { text, value }: Coordinate| -> Result<(), DomainError> {
        if text.start > 0 && formula.as_bytes()[text.start - 1] == b'$' {
            return Ok(());
        }
        let is_row = formula.as_bytes()[text.start].is_ascii_digit();
        let (delta, limit) = if is_row {
            (row_delta, MAX_ROWS)
        } else {
            (column_delta, MAX_COLUMNS)
        };
        if delta == 0 {
            return Ok(());
        }
        let shifted = value
            .checked_add_signed(delta)
            .filter(|value| (1..=limit).contains(value))
            .ok_or_else(|| DomainError::new("shared formula reference moved outside worksheet"))?;
        output.push_str(&formula[copied..text.start]);
        copied = text.end;
        if is_row {
            output.push_str(&shifted.to_string());
        } else {
            let lowercase = formula[text].bytes().all(|byte| byte.is_ascii_lowercase());
            output.push_str(&column_letters(shifted, lowercase));
        }
        Ok(())
    };
    let mut index = 0;
    while index < formula.len() {
        // Reading shared formulas does not require the stricter insert_rows validation.
        let Ok(Some(reference)) =
            next_reference(formula, &mut index, worksheets, &[], ReferenceUse::Shared)
        else {
            continue;
        };
        match reference.rows {
            ReferenceRows::Cells { first, last } => {
                for cell in std::iter::once(first).chain(last) {
                    let Some(row) = worksheet_row(&formula[cell.digits.clone()]) else {
                        // Out-of-grid names such as A1048577 can refer to an Excel Table.
                        continue;
                    };
                    translate(cell.column)?;
                    translate(Coordinate {
                        text: cell.digits,
                        value: row,
                    })?;
                }
            }
            ReferenceRows::WholeRows(first, last) | ReferenceRows::WholeColumns(first, last) => {
                translate(first)?;
                translate(last)?;
            }
        }
    }
    output.push_str(&formula[copied..]);
    Ok(output)
}

fn letters_to_column(letters: &[u8]) -> Option<usize> {
    if letters.is_empty() || letters.len() > 3 || !letters.iter().all(u8::is_ascii_alphabetic) {
        return None;
    }
    let column = letters.iter().fold(0usize, |column, letter| {
        column * 26 + usize::from(letter.to_ascii_uppercase() - b'A' + 1)
    });
    (column <= MAX_COLUMNS).then_some(column)
}

fn column_letters(mut column: usize, lowercase: bool) -> String {
    let base = if lowercase { b'a' } else { b'A' };
    let mut letters = String::new();
    while column > 0 {
        column -= 1;
        #[expect(clippy::cast_possible_truncation, reason = "the remainder is in 0..26")]
        letters.insert(0, char::from(base + (column % 26) as u8));
        column /= 26;
    }
    letters
}

fn worksheet_prefix<'a>(
    formula: &'a str,
    worksheets: &'a [String],
    usage: ReferenceUse<'_>,
) -> Option<(&'a str, &'a str)> {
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
        let tail = &plain[length..];
        // C1:Report!D7 is a cell range unless C1 and Report both name sheets.
        // External books have their own sheet registry.
        if let Some(last) = tail
            .strip_prefix(':')
            .filter(|_| matches!(usage, ReferenceUse::Shared))
        {
            let end = last.bytes().take_while(|&byte| is_name_byte(byte)).count();
            if end == 0 || !last[end..].starts_with('!') {
                return None;
            }
            if !formula.starts_with('[')
                && (resolve_worksheet(&plain[..length], worksheets).is_none()
                    || resolve_worksheet(&last[..end], worksheets).is_none())
            {
                return None;
            }
            &last[end..]
        } else {
            tail
        }
    };
    tail.strip_prefix('!')?;
    let end = formula.len() - tail.len();
    let prefix = &formula[..=end];
    let raw = &formula[..end];
    if matches!(usage, ReferenceUse::Shared) || (raw.contains('[') && raw.contains(']')) {
        return Some((prefix, raw));
    }
    Some((prefix, resolve_worksheet(raw, worksheets)?))
}

fn resolve_worksheet<'a>(raw: &'a str, worksheets: &'a [String]) -> Option<&'a str> {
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
        return Some(worksheet.as_str());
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
    Some(sheet)
}

fn a1_reference(bytes: &[u8], start: usize) -> Option<CellReference> {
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
    let letters = column_start..index;
    let column = letters_to_column(&bytes[letters.clone()])?;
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
    Some(CellReference {
        column: Coordinate {
            text: letters,
            value: column,
        },
        digits: row_start..index,
    })
}

#[cfg(test)]
mod tests {
    use super::{references_rows, shift_rows, translate_relative, TemplateBlock};

    #[test]
    fn resolves_exact_unicode_sheet_names_without_guessing_an_ambiguous_match() {
        let sheets = ["Résumé".into(), "RÉSUMÉ".into(), "Other".into()];
        let block = TemplateBlock {
            sheet: 1,
            first_row: 2,
            last_row: 4,
            name: "items".into(),
        };
        let intersects = |formula, sheet| references_rows(formula, sheet, &block, &sheets, &[]);
        let shift = |formula, target| shift_rows(formula, "Other", target, 1, 1, &sheets, &[]);

        assert!(intersects("=SUM('RÉSUMÉ'!A1:A7)", 2));
        assert!(!intersects("=SUM('Résumé'!A1:A7)", 2));
        assert!(!intersects("=SUM('RÉsumé'!A1:A7)", 1));
        assert!(shift("='RÉsumé'!A2", "Résumé").is_err());
        let formula = "='Résumé'!A2+'RÉSUMÉ'!A2";
        assert_eq!(
            shift(formula, "Résumé").unwrap(),
            "='Résumé'!A3+'RÉSUMÉ'!A2"
        );
        assert_eq!(
            shift(formula, "RÉSUMÉ").unwrap(),
            "='Résumé'!A2+'RÉSUMÉ'!A3"
        );
    }

    #[test]
    fn template_checks_each_qualified_endpoint_and_only_spans_a_single_sheet() {
        let sheets = ["Résumé".into(), "Data".into(), "Other".into()];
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
            translate_relative(r#"='Résumé'!B1+"text A1"+$C$2"#, 0, 1, &["Résumé".into()]).unwrap(),
            r#"='Résumé'!C1+"text A1"+$C$2"#
        );
        assert_eq!(translate_relative("=A1+$B2", 1, 1, &[]).unwrap(), "=B2+$B3");
    }

    #[test]
    fn shared_references_check_signed_offsets_before_rewriting() {
        assert_eq!(
            translate_relative("=B2+$A$1+SUM(2:$4)+SUM(b:$D)", -1, -1, &[]).unwrap(),
            "=A1+$A$1+SUM(1:$4)+SUM(a:$D)"
        );
        assert!(translate_relative("=A1", -1, 0, &[]).is_err());
        assert!(translate_relative("=A1", 0, -1, &[]).is_err());
        assert!(translate_relative("=A2", isize::MAX, 0, &[]).is_err());
        assert!(translate_relative("=B2", 0, isize::MIN, &[]).is_err());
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
        let sheets = ["Résumé 'Q2'".into(), "Report".into()];
        let formula = "=SUM('Résumé ''Q2'''!$A2 : B$4)+SUM(Items[[#Data],[Q2]])+A2";

        let shifted = shift_rows(formula, "Report", "Résumé 'Q2'", 1, 1, &sheets, &[]).unwrap();

        assert_eq!(
            shifted,
            "=SUM('Résumé ''Q2'''!$A3 : B$5)+SUM(Items[[#Data],[Q2]])+A2"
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
