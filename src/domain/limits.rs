use super::error::DomainError;

pub const MAX_ROWS: usize = 1_048_576;
pub const MAX_COLUMNS: usize = 16_384;

pub fn validate_range(
    operation: &str,
    first_row: usize,
    first_column: usize,
    last_row: usize,
    last_column: usize,
) -> Result<(), DomainError> {
    if first_row > last_row
        || first_column > last_column
        || last_row >= MAX_ROWS
        || last_column >= MAX_COLUMNS
    {
        return Err(DomainError::new(format!(
            "{operation}: range exceeds worksheet bounds"
        )));
    }
    Ok(())
}

pub fn cell_position(address: &str) -> Result<(usize, usize), DomainError> {
    let split = address
        .find(|character: char| character.is_ascii_digit())
        .unwrap_or(0);
    let (column, row) = address.split_at(split);
    let valid_column = !column.is_empty()
        && column.len() <= 3
        && column
            .bytes()
            .all(|character| character.is_ascii_uppercase());
    let column_number = valid_column.then(|| {
        column.bytes().fold(0_usize, |number, character| {
            number * 26 + usize::from(character - b'A' + 1)
        })
    });
    let valid = valid_column
        && !row.is_empty()
        && row.bytes().all(|character| character.is_ascii_digit())
        && row
            .parse::<u32>()
            .is_ok_and(|number| (1..=MAX_ROWS as u32).contains(&number))
        && column_number.is_some_and(|number| number <= MAX_COLUMNS);

    valid
        .then(|| {
            (
                row.parse::<usize>().unwrap() - 1,
                column_number.unwrap() - 1,
            )
        })
        .ok_or_else(|| DomainError::new(format!("cell: invalid address: {address}")))
}

pub fn cell_range(range: &str) -> Result<(usize, usize, usize, usize), DomainError> {
    let (first, last) = range
        .split_once(':')
        .ok_or_else(|| DomainError::new(format!("merge: invalid range: {range}")))?;
    let (first_row, first_column) = cell_position(first)?;
    let (last_row, last_column) = cell_position(last)?;
    (first_row <= last_row && first_column <= last_column)
        .then_some((first_row, first_column, last_row, last_column))
        .ok_or_else(|| DomainError::new(format!("merge: invalid range: {range}")))
}

pub fn cell_range_or_cell(range: &str) -> Result<(usize, usize, usize, usize), DomainError> {
    cell_range(range)
        .or_else(|_| cell_position(range).map(|(row, column)| (row, column, row, column)))
}

#[cfg(test)]
mod tests {
    use super::{cell_position, cell_range, cell_range_or_cell};

    #[test]
    fn parses_a1_addresses_at_excel_limits() {
        assert_eq!(cell_position("A1").unwrap(), (0, 0));
        assert_eq!(cell_position("XFD1048576").unwrap(), (1_048_575, 16_383));
        assert!(cell_position("A0").is_err());
        assert!(cell_position("XFE1").is_err());
    }

    #[test]
    fn parses_ordered_ranges_or_one_cell() {
        assert_eq!(cell_range("A1:B2").unwrap(), (0, 0, 1, 1));
        assert!(cell_range("B2:A1").is_err());
        assert_eq!(cell_range_or_cell("B2").unwrap(), (1, 1, 1, 1));
    }
}
