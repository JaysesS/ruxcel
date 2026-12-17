use std::ops::Range;

use super::error::DomainError;
use super::limits::{MAX_COLUMNS, MAX_ROWS};
use super::template::TemplateBlock;
use super::workbook::TableData;

pub fn references_rows(
    formula: &str,
    formula_sheet: usize,
    block: &TemplateBlock,
    worksheets: &[String],
) -> bool {
    let bytes = formula.as_bytes();
    let mut index = 0;
    while index < bytes.len() {
        if bytes[index] == b'"' {
            index += 1;
            while index < bytes.len() {
                if bytes[index] == b'"' {
                    index += 1;
                    if bytes.get(index) != Some(&b'"') {
                        break;
                    }
                }
                index += 1;
            }
            continue;
        }
        let (prefix, sheet) = worksheet_prefix(&formula[index..], worksheets)
            .map(|(prefix, sheet)| {
                (
                    prefix.len(),
                    worksheets
                        .iter()
                        .position(|name| name.eq_ignore_ascii_case(sheet)),
                )
            })
            .unwrap_or((0, Some(formula_sheet)));
        if let Some(digits) = a1_reference(bytes, index + prefix) {
            if sheet == Some(block.sheet)
                && formula[digits.clone()]
                    .parse::<usize>()
                    .is_ok_and(|row| (block.first_row + 1..=block.last_row + 1).contains(&row))
            {
                return true;
            }
            index = digits.end;
        } else {
            index += 1;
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
    while let Some(reference) = next_reference(formula, copied, worksheets, tables)? {
        let sheet = reference.sheet.unwrap_or(formula_sheet);
        for digits in std::iter::once(reference.first).chain(reference.last) {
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

// Byte ranges of the row digits. Both ends of a range share its sheet qualifier.
struct A1Reference<'a> {
    sheet: Option<&'a str>,
    first: Range<usize>,
    last: Option<Range<usize>>,
}

fn next_reference<'a>(
    formula: &'a str,
    mut index: usize,
    worksheets: &'a [String],
    tables: &[TableData],
) -> Result<Option<A1Reference<'a>>, DomainError> {
    let bytes = formula.as_bytes();
    while index < bytes.len() {
        let rest = &formula[index..];
        match bytes[index] {
            b'"' => {
                // Doubled quotes close one literal segment and immediately open the next.
                let end = rest[1..]
                    .find('"')
                    .ok_or_else(|| DomainError::new("insert_rows: unterminated string"))?;
                index += end + 2;
                continue;
            }
            b'[' => {
                index = structured_reference_end(bytes, index)?;
                continue;
            }
            b'#' | b'!' | b':' | b']' => {
                return Err(DomainError::new(
                    "insert_rows: unsupported formula construct",
                ));
            }
            _ => {}
        }

        let name_start = index == 0 || !is_name_byte(bytes[index - 1]);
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
            let sheet = worksheet_prefix(rest, worksheets).map(|(prefix, sheet)| {
                index += prefix.len();
                sheet
            });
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
                    index = first.end;
                    continue;
                }
                let last = if let Some(after_colon) = suffix.strip_prefix(':') {
                    let endpoint = after_colon.trim_start();
                    let mut start = formula.len() - endpoint.len();
                    if let Some((prefix, last_sheet)) = worksheet_prefix(endpoint, worksheets) {
                        if sheet != Some(last_sheet) {
                            return Err(DomainError::new("insert_rows: unsupported 3D range"));
                        }
                        start += prefix.len();
                    }
                    Some(
                        a1_reference(bytes, start)
                            .ok_or_else(|| DomainError::new("insert_rows: invalid A1 range"))?,
                    )
                } else {
                    None
                };
                return Ok(Some(A1Reference { sheet, first, last }));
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
        index += rest.chars().next().unwrap().len_utf8();
    }
    Ok(None)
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
    worksheets.iter().find_map(|worksheet| {
        let expected = if formula.starts_with('\'') {
            format!("'{}'!", worksheet.replace('\'', "''"))
        } else if worksheet.bytes().all(is_name_byte) {
            format!("{worksheet}!")
        } else {
            return None;
        };
        formula
            .get(..expected.len())
            .filter(|prefix| prefix.eq_ignore_ascii_case(&expected))
            .map(|prefix| (prefix, worksheet.as_str()))
    })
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
    use super::{shift_rows, translate_relative};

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
