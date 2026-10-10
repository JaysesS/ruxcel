use super::error::DomainError;
use super::template::TemplateBlock;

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
        if let Some((end, start, finish)) = a1_reference(bytes, index + prefix) {
            if sheet == Some(block.sheet)
                && formula[start..finish]
                    .parse::<usize>()
                    .is_ok_and(|row| (block.first_row + 1..=block.last_row + 1).contains(&row))
            {
                return true;
            }
            index = end;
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
) -> Result<String, DomainError> {
    if !formula.is_ascii() {
        return Err(DomainError::new(
            "insert_rows: non-ASCII formulas are not supported",
        ));
    }
    if formula.to_ascii_uppercase().contains("INDIRECT(") || formula.contains('#') {
        return Err(DomainError::new(
            "insert_rows: unsupported formula construct",
        ));
    }
    if formula.contains('[') && formula.contains(']') && formula.contains('!') {
        return Err(DomainError::new(
            "insert_rows: external workbook references are not supported",
        ));
    }
    for worksheet in worksheets {
        let quoted = format!("'{}':", worksheet.replace('\'', "''"));
        if formula.contains(&format!("{worksheet}:")) || formula.contains(&quoted) {
            return Err(DomainError::new(
                "insert_rows: 3D references are not supported",
            ));
        }
    }

    let bytes = formula.as_bytes();
    let mut output = String::with_capacity(formula.len());
    let mut index = 0;
    while index < bytes.len() {
        if bytes[index] == b'"' {
            let start = index;
            index += 1;
            while index < bytes.len() {
                if bytes[index] == b'"' {
                    index += 1;
                    if index == bytes.len() || bytes[index] != b'"' {
                        break;
                    }
                }
                index += 1;
            }
            output.push_str(&formula[start..index]);
            continue;
        }
        if let Some((prefix, qualified_sheet)) = worksheet_prefix(&formula[index..], worksheets) {
            let start = index;
            index += prefix.len();
            if let Some((end, row_start, row_end)) = a1_reference(bytes, index) {
                output.push_str(&formula[start..row_start]);
                append_shifted_row(
                    &mut output,
                    &formula[row_start..row_end],
                    target_sheet,
                    qualified_sheet,
                    inserted_row,
                    count,
                )?;
                index = end;
                if bytes.get(index) == Some(&b':') {
                    output.push(':');
                    index += 1;
                    let (end, row_start, row_end) = a1_reference(bytes, index)
                        .ok_or_else(|| DomainError::new("insert_rows: invalid A1 range"))?;
                    output.push_str(&formula[index..row_start]);
                    append_shifted_row(
                        &mut output,
                        &formula[row_start..row_end],
                        target_sheet,
                        qualified_sheet,
                        inserted_row,
                        count,
                    )?;
                    index = end;
                }
                continue;
            }
            return Err(DomainError::new(
                "insert_rows: unsupported qualified reference",
            ));
        }
        if bytes[index] == b'!' {
            return Err(DomainError::new("insert_rows: unsupported sheet reference"));
        }
        if let Some((end, row_start, row_end)) = a1_reference(bytes, index) {
            output.push_str(&formula[index..row_start]);
            append_shifted_row(
                &mut output,
                &formula[row_start..row_end],
                target_sheet,
                formula_sheet,
                inserted_row,
                count,
            )?;
            index = end;
            continue;
        }
        output.push(bytes[index] as char);
        index += 1;
    }
    Ok(output)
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

fn append_shifted_row(
    output: &mut String,
    row: &str,
    target_sheet: &str,
    reference_sheet: &str,
    inserted_row: usize,
    count: usize,
) -> Result<(), DomainError> {
    let row = row
        .parse::<usize>()
        .map_err(|_| DomainError::new("insert_rows: invalid A1 reference"))?;
    output.push_str(
        &(if target_sheet.eq_ignore_ascii_case(reference_sheet) && row > inserted_row {
            row + count
        } else {
            row
        })
        .to_string(),
    );
    Ok(())
}

fn worksheet_prefix<'a>(formula: &'a str, worksheets: &'a [String]) -> Option<(&'a str, &'a str)> {
    worksheets.iter().find_map(|worksheet| {
        let quoted = format!("'{}'!", worksheet.replace('\'', "''"));
        let plain = format!("{worksheet}!");
        formula
            .get(..quoted.len())
            .filter(|prefix| prefix.eq_ignore_ascii_case(&quoted))
            .map(|_| (&formula[..quoted.len()], worksheet.as_str()))
            .or_else(|| {
                formula
                    .get(..plain.len())
                    .filter(|prefix| prefix.eq_ignore_ascii_case(&plain))
                    .map(|_| (&formula[..plain.len()], worksheet.as_str()))
            })
    })
}

fn a1_reference(bytes: &[u8], start: usize) -> Option<(usize, usize, usize)> {
    if start > 0 && (bytes[start - 1].is_ascii_alphanumeric() || bytes[start - 1] == b'_') {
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
    if column > 16_384 {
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
        || bytes.get(index) == Some(&b'(')
        || bytes
            .get(index)
            .is_some_and(|byte| byte.is_ascii_alphanumeric() || *byte == b'_')
    {
        return None;
    }
    Some((index, row_start, index))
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
                &["Report".into(), "Other Sheet".into()]
            )
            .unwrap(),
            "=$A1+A$4+'Other Sheet'!A2"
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
                &["Report".into()]
            )
            .unwrap(),
            "=\"A2 \"\"A3\"\"\"&A4"
        );
    }
}
