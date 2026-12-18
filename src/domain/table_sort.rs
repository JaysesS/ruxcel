use std::cmp::Ordering;

use crate::error::DomainError;
use crate::operations::BlockBounds;
use crate::values::CellValue;
use crate::workbook::{SortColumn, TableData, WorkbookState};

#[derive(Clone)]
enum SortValue {
    Blank,
    Text(String),
    Number(f64),
    Boolean(bool),
    Date((i32, u8, u8)),
    DateTime((i32, u8, u8, u8, u8, u8, u32)),
}

fn sort_value(value: Option<CellValue>) -> Result<SortValue, DomainError> {
    Ok(match value {
        None | Some(CellValue::Blank) => SortValue::Blank,
        Some(CellValue::Text(value)) => SortValue::Text(value),
        Some(CellValue::Number(value)) => SortValue::Number(value),
        Some(CellValue::Boolean(value)) => SortValue::Boolean(value),
        Some(CellValue::Date(value)) => SortValue::Date((value.year, value.month, value.day)),
        Some(CellValue::DateTime(value)) => SortValue::DateTime((
            value.date.year,
            value.date.month,
            value.date.day,
            value.hour,
            value.minute,
            value.second,
            value.microsecond,
        )),
        Some(CellValue::Formula(_) | CellValue::Error(_) | CellValue::Link(_)) => {
            return Err(DomainError::new(
                "Formula, Error, and Link cannot be sort keys",
            ));
        }
    })
}

fn compare_values(left: &SortValue, right: &SortValue) -> Result<Ordering, DomainError> {
    Ok(match (left, right) {
        (SortValue::Blank, SortValue::Blank) => Ordering::Equal,
        (SortValue::Blank, _) => Ordering::Greater,
        (_, SortValue::Blank) => Ordering::Less,
        (SortValue::Text(left), SortValue::Text(right)) => left.cmp(right),
        (SortValue::Number(left), SortValue::Number(right)) => left.total_cmp(right),
        (SortValue::Boolean(left), SortValue::Boolean(right)) => left.cmp(right),
        (SortValue::Date(left), SortValue::Date(right)) => left.cmp(right),
        (SortValue::DateTime(left), SortValue::DateTime(right)) => left.cmp(right),
        _ => {
            return Err(DomainError::new("sort key values must have one type"));
        }
    })
}

pub struct TableSort<'a> {
    pub table: &'a TableData,
    rows: Vec<usize>,
}

impl TableSort<'_> {
    pub fn body(&self) -> Option<BlockBounds> {
        (!self.rows.is_empty()).then(|| BlockBounds {
            sheet: self.table.sheet,
            first_row: self.table.first_body_row(),
            last_row: self.table.last_row - usize::from(self.table.totals.is_some()),
            first_column: self.table.first_column,
            last_column: self.table.last_column,
        })
    }

    /// Move only the part of each rectangle inside the sorted body.
    pub fn reorder_areas(&self, areas: &mut Vec<BlockBounds>) {
        let Some(body) = self.body() else {
            return;
        };
        for area in std::mem::take(areas) {
            let Some((inside, outside)) = area.split_intersection(body) else {
                areas.push(area);
                continue;
            };
            areas.extend(outside);
            // The permutation maps each destination row to its original row.
            let rows = inside.first_row..=inside.last_row;
            let mut first_row = body.first_row;
            for run in self
                .rows
                .chunk_by(|a, b| rows.contains(a) == rows.contains(b))
            {
                if rows.contains(&run[0]) {
                    areas.push(BlockBounds {
                        first_row,
                        last_row: first_row + run.len() - 1,
                        ..inside
                    });
                }
                first_row += run.len();
            }
        }
    }
}

pub fn prepare_table_sort(
    table: &TableData,
    value_at: impl Fn(usize, usize) -> Option<CellValue>,
) -> Result<TableSort<'_>, DomainError> {
    if table.sort_by.is_empty() {
        return Ok(TableSort {
            table,
            rows: Vec::new(),
        });
    }
    let sort_keys = table
        .sort_by
        .iter()
        .map(|key| match &key.column {
            SortColumn::Header(header) => table
                .headers
                .iter()
                .position(|candidate| candidate == header)
                .map(|column| (table.first_column + column, key.descending))
                .ok_or_else(|| DomainError::new("unknown sort column")),
            SortColumn::Index(index) => index
                .checked_sub(1)
                .filter(|index| *index < table.headers.len())
                .map(|index| (table.first_column + index, key.descending))
                .ok_or_else(|| DomainError::new("sort index is out of bounds")),
        })
        .collect::<Result<Vec<_>, _>>()?;
    let body_last_row = table.last_row - usize::from(table.totals.is_some());
    let mut rows = (table.first_body_row()..=body_last_row)
        .map(|row| {
            let keys = sort_keys
                .iter()
                .map(|(column, _)| sort_value(value_at(row, *column)))
                .collect::<Result<Vec<_>, _>>()?;
            Ok((row, keys))
        })
        .collect::<Result<Vec<_>, DomainError>>()?;
    // A preceding key may decide every comparison before a mixed column is reached.
    for column in 0..sort_keys.len() {
        let mut values = rows
            .iter()
            .map(|(_, keys)| &keys[column])
            .filter(|value| !matches!(value, SortValue::Blank));
        if let Some(first) = values.next() {
            for value in values {
                compare_values(first, value)?;
            }
        }
    }
    for index in 1..rows.len() {
        let mut current = index;
        while current > 0 {
            let mut order = Ordering::Equal;
            for ((left, right), (_, descending)) in rows[current]
                .1
                .iter()
                .zip(&rows[current - 1].1)
                .zip(&sort_keys)
            {
                order = compare_values(left, right)?;
                if order != Ordering::Equal {
                    if *descending
                        && !matches!(left, SortValue::Blank)
                        && !matches!(right, SortValue::Blank)
                    {
                        order = order.reverse();
                    }
                    break;
                }
            }
            if order != Ordering::Less {
                break;
            }
            rows.swap(current - 1, current);
            current -= 1;
        }
    }
    Ok(TableSort {
        table,
        rows: rows.into_iter().map(|(row, _)| row).collect(),
    })
}

pub fn apply_table_sort(state: &mut WorkbookState, sort: &TableSort<'_>) {
    let table = sort.table;
    let rows = &sort.rows;
    for column in table.first_column..=table.last_column {
        let values = rows
            .iter()
            .map(|row| state.values.remove(&(table.sheet, *row, column)))
            .collect::<Vec<_>>();
        let styles = rows
            .iter()
            .map(|row| {
                let position = (table.sheet, *row, column);
                let changed = state.styles.remove(&position);
                let source = state.source_styles.remove(&position);
                changed.or(source)
            })
            .collect::<Vec<_>>();
        let formula_caches = rows
            .iter()
            .map(|row| state.formula_caches.remove(&(table.sheet, *row, column)))
            .collect::<Vec<_>>();
        for (index, _) in rows.iter().enumerate() {
            let position = (table.sheet, table.first_body_row() + index, column);
            if let Some(value) = values[index].clone() {
                state.values.insert(position, value);
            }
            if let Some(style) = styles[index].clone() {
                state.styles.insert(position, style);
            }
            if let Some(value) = formula_caches[index].clone() {
                state.formula_caches.insert(position, value);
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::{apply_table_sort, prepare_table_sort, DomainError};
    use crate::styles::{
        AlignmentData, BorderData, BorderSideData, FillData, FontData, NumberFormatOrigin,
        StyleData,
    };
    use crate::values::{CachedValue, CellValue, LinkData};
    use crate::workbook::{SortColumn, SortKeyData, TableData, WorkbookDefaults, WorkbookState};

    fn sort_table_rows(state: &mut WorkbookState, table: &TableData) -> Result<(), DomainError> {
        let sort = prepare_table_sort(table, |row, col| {
            state.values.get(&(table.sheet, row, col)).cloned()
        })?;
        apply_table_sort(state, &sort);
        Ok(())
    }

    fn table(keys: Vec<SortKeyData>) -> TableData {
        TableData {
            id: Default::default(),
            sheet: 0,
            first_row: 0,
            first_column: 0,
            last_row: 3,
            last_column: 1,
            has_header_row: true,
            headers: vec!["Rank".to_owned(), "Note".to_owned()],
            name: "Sales".to_owned(),
            style: None,
            totals: None,
            column_formats: Default::default(),
            sort_by: keys,
        }
    }

    fn key(column: SortColumn, descending: bool) -> SortKeyData {
        SortKeyData { column, descending }
    }

    fn bold_style() -> StyleData {
        let side = BorderSideData {
            style: None,
            color: None,
            source_color: None,
        };
        StyleData {
            number_format: "General".to_owned(),
            number_format_origin: NumberFormatOrigin::Automatic,
            source: Default::default(),
            font: FontData {
                name: "Calibri".to_owned(),
                size: 11.0,
                bold: true,
                italic: false,
                underline: None,
                strike: false,
                color: None,
                source_color: None,
            },
            fill: FillData {
                pattern: None,
                color: None,
                source_color: None,
            },
            border: BorderData {
                left: side.clone(),
                right: side.clone(),
                top: side.clone(),
                bottom: side.clone(),
                diagonal: side,
            },
            alignment: AlignmentData {
                horizontal: None,
                vertical: None,
                wrap: false,
                shrink: false,
                indent: 0,
                rotation: 0,
            },
        }
    }

    #[test]
    fn moves_values_source_styles_formula_caches_and_links_together() {
        let mut state = WorkbookState::empty(Default::default(), WorkbookDefaults::default());
        state.values.insert((0, 1, 0), CellValue::Number(2.0));
        state.values.insert((0, 2, 0), CellValue::Number(1.0));
        state.values.insert((0, 3, 0), CellValue::Number(2.0));
        state
            .values
            .insert((0, 1, 1), CellValue::Formula("=1".to_owned()));
        state.values.insert(
            (0, 2, 1),
            CellValue::Link(LinkData {
                url: "https://example.com".to_owned(),
                display_text: None,
            }),
        );
        state
            .values
            .insert((0, 3, 1), CellValue::Text("third".to_owned()));
        state.source_styles.insert((0, 1, 1), bold_style());
        state
            .formula_caches
            .insert((0, 1, 1), CachedValue::Number(1.0));

        sort_table_rows(
            &mut state,
            &table(vec![key(SortColumn::Header("Rank".to_owned()), false)]),
        )
        .unwrap();

        assert!(matches!(
            state.values.get(&(0, 1, 0)),
            Some(CellValue::Number(1.0))
        ));
        assert!(matches!(
            state.values.get(&(0, 1, 1)),
            Some(CellValue::Link(_))
        ));
        assert!(
            matches!(state.values.get(&(0, 2, 1)), Some(CellValue::Formula(value)) if value == "=1")
        );
        assert!(state
            .styles
            .get(&(0, 2, 1))
            .is_some_and(|style| style.font.bold));
        assert!(!state.source_styles.contains_key(&(0, 1, 1)));
        assert!(matches!(
            state.formula_caches.get(&(0, 2, 1)),
            Some(CachedValue::Number(1.0))
        ));
        assert!(
            matches!(state.values.get(&(0, 3, 1)), Some(CellValue::Text(value)) if value == "third")
        );
    }

    #[test]
    fn keeps_blanks_last_with_descending_keys() {
        let mut state = WorkbookState::empty(Default::default(), WorkbookDefaults::default());
        state.values.insert((0, 1, 0), CellValue::Number(1.0));
        state.values.insert((0, 2, 0), CellValue::Blank);
        state.values.insert((0, 3, 0), CellValue::Number(2.0));
        sort_table_rows(&mut state, &table(vec![key(SortColumn::Index(1), true)])).unwrap();
        assert!(matches!(
            state.values.get(&(0, 1, 0)),
            Some(CellValue::Number(2.0))
        ));
        assert!(matches!(
            state.values.get(&(0, 2, 0)),
            Some(CellValue::Number(1.0))
        ));
        assert!(matches!(
            state.values.get(&(0, 3, 0)),
            Some(CellValue::Blank)
        ));
    }

    #[test]
    fn applies_secondary_descending_key() {
        let mut state = WorkbookState::empty(Default::default(), WorkbookDefaults::default());
        for (row, rank, note) in [(1, 1.0, "a"), (2, 1.0, "b"), (3, 2.0, "c")] {
            state.values.insert((0, row, 0), CellValue::Number(rank));
            state
                .values
                .insert((0, row, 1), CellValue::Text(note.to_owned()));
        }
        sort_table_rows(
            &mut state,
            &table(vec![
                key(SortColumn::Header("Rank".to_owned()), false),
                key(SortColumn::Index(2), true),
            ]),
        )
        .unwrap();
        assert!(
            matches!(state.values.get(&(0, 1, 1)), Some(CellValue::Text(value)) if value == "b")
        );
        assert!(
            matches!(state.values.get(&(0, 2, 1)), Some(CellValue::Text(value)) if value == "a")
        );
        assert!(
            matches!(state.values.get(&(0, 3, 1)), Some(CellValue::Text(value)) if value == "c")
        );
    }

    #[test]
    fn rejects_invalid_keys_without_changing_values() {
        let mut state = WorkbookState::empty(Default::default(), WorkbookDefaults::default());
        state
            .values
            .insert((0, 1, 0), CellValue::Formula("=1".to_owned()));
        let error = sort_table_rows(&mut state, &table(vec![key(SortColumn::Index(1), false)]))
            .unwrap_err();
        assert_eq!(
            error.to_string(),
            "Formula, Error, and Link cannot be sort keys"
        );
        assert!(
            matches!(state.values.get(&(0, 1, 0)), Some(CellValue::Formula(value)) if value == "=1")
        );
    }
}
