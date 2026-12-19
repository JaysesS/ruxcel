use crate::formulas::cell_reference;
use crate::limits::MAX_ROWS;
use crate::operations::{BlockBounds, Position};
use crate::values::CellValue;
use crate::workbook::WorkbookState;

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct TemplateBlock {
    pub sheet: usize,
    pub first_row: usize,
    pub last_row: usize,
    pub name: String,
}

impl TemplateBlock {
    /// Map a style rectangle through the removed markers and repeated body.
    pub fn repeat_bounds(
        &self,
        bounds: BlockBounds,
        count: usize,
    ) -> Result<Vec<BlockBounds>, String> {
        if bounds.sheet != self.sheet || bounds.last_row < self.first_row {
            return Ok(vec![bounds]);
        }
        let mut ranges: Vec<BlockBounds> = Vec::new();
        let mut append = |first_row, last_row| {
            if let Some(previous) = ranges.last_mut().filter(|b| b.last_row + 1 == first_row) {
                previous.last_row = last_row;
            } else {
                ranges.push(BlockBounds {
                    first_row,
                    last_row,
                    ..bounds
                });
            }
        };
        if bounds.first_row < self.first_row {
            append(bounds.first_row, self.first_row - 1);
        }

        let first = bounds.first_row.max(self.first_row + 1);
        let last = bounds.last_row.min(self.last_row - 1);
        let body_rows = self.last_row - self.first_row - 1;
        if first <= last && count > 0 {
            if last - first + 1 == body_rows {
                append(self.first_row, self.first_row + count * body_rows - 1);
            } else {
                for index in 0..count {
                    let offset = index * body_rows;
                    append(first - 1 + offset, last - 1 + offset);
                }
            }
        }

        if bounds.last_row > self.last_row {
            let last = shifted_row(self, bounds.last_row, count)?;
            if last >= MAX_ROWS {
                return Err("Template: repeating rows exceed worksheet bounds".to_owned());
            }
            let first = bounds.first_row.max(self.last_row + 1);
            append(shifted_row(self, first, count)?, last);
        }
        Ok(ranges)
    }
}

pub fn find_blocks(
    state: &WorkbookState,
    has_unmapped_value_in_row: impl Fn(usize, usize) -> bool,
) -> Result<Vec<TemplateBlock>, String> {
    let mut markers = state
        .values
        .iter()
        .filter_map(|(&(sheet, row, _), value)| match value {
            CellValue::Text(text) => marker(text).map(|marker| (sheet, row, marker)),
            _ => None,
        })
        .collect::<Vec<_>>();
    markers.sort_by_key(|(sheet, row, _)| (*sheet, *row));

    let mut open = None;
    let mut blocks = Vec::new();
    for (sheet, row, (opening, name)) in markers {
        let populated = state
            .values
            .keys()
            .filter(|(value_sheet, value_row, column)| {
                *value_sheet == sheet
                    && *value_row == row
                    && !matches!(
                        state.values.get(&(sheet, row, *column)),
                        Some(CellValue::Blank)
                    )
            })
            .count();
        if populated != 1 || has_unmapped_value_in_row(sheet, row) {
            return Err("Template: marker must occupy its own row".to_owned());
        }
        if opening {
            if open.is_some() {
                return Err("Template: nested repeating rows".to_owned());
            }
            open = Some((sheet, row, name));
        } else {
            let Some((open_sheet, first_row, open_name)) = open.take() else {
                return Err("Template: unmatched repeating row marker".to_owned());
            };
            if sheet != open_sheet || name != open_name || first_row + 1 == row {
                return Err("Template: invalid repeating rows".to_owned());
            }
            blocks.push(TemplateBlock {
                sheet,
                first_row,
                last_row: row,
                name,
            });
        }
    }
    if open.is_some() {
        return Err("Template: unmatched repeating row marker".to_owned());
    }
    Ok(blocks)
}

fn marker(text: &str) -> Option<(bool, String)> {
    let (opening, name) = if let Some(name) = text.strip_prefix("{{#") {
        (true, name.strip_suffix("}}")?)
    } else if let Some(name) = text.strip_prefix("{{/") {
        (false, name.strip_suffix("}}")?)
    } else {
        return None;
    };
    (!name.is_empty()
        && name
            .bytes()
            .all(|byte| byte.is_ascii_alphanumeric() || byte == b'_'))
    .then(|| (opening, name.to_owned()))
}

pub fn target_rows(
    block: &TemplateBlock,
    sheet: usize,
    row: usize,
    count: usize,
) -> Result<Vec<(usize, Option<usize>)>, String> {
    if sheet != block.sheet || row < block.first_row {
        return Ok(vec![(row, None)]);
    }
    if row <= block.last_row {
        if row == block.first_row || row == block.last_row {
            return Ok(Vec::new());
        }
        let body_rows = block.last_row - block.first_row - 1;
        return Ok((0..count)
            .map(|index| {
                (
                    block.first_row + index * body_rows + row - block.first_row - 1,
                    Some(index),
                )
            })
            .collect());
    }
    let body_rows = block.last_row - block.first_row - 1;
    let removed = block.last_row - block.first_row + 1;
    let added = count * body_rows;
    let target = if added >= removed {
        row + added - removed
    } else {
        row.checked_sub(removed - added)
            .ok_or_else(|| "Template: invalid repeating rows".to_owned())?
    };
    Ok(vec![(target, None)])
}

pub fn shifted_row(block: &TemplateBlock, row: usize, count: usize) -> Result<usize, String> {
    target_rows(block, block.sheet, row, count)?
        .first()
        .map(|(row, _)| *row)
        .ok_or_else(|| "Template: invalid repeating rows".to_owned())
}

pub fn pivot_output_after_repeats(
    source: Option<BlockBounds>,
    output: BlockBounds,
    sheets: &[String],
    repeats: &[(&TemplateBlock, usize)],
) -> Result<BlockBounds, String> {
    let error = |range: BlockBounds, reason: &str| {
        format!(
            "Template.render: {}!{}:{} {reason}",
            sheets[range.sheet],
            cell_reference(range.first_row, range.first_column),
            cell_reference(range.last_row, range.last_column)
        )
    };
    // Blocks above a Pivot can cancel each other's shifts. An intersection
    // changes its structure even if the final height is unchanged.
    let shifted_first = |range: BlockBounds| -> Result<Option<usize>, String> {
        let mut row = range.first_row;
        for &(block, count) in repeats {
            if block.sheet == range.sheet && block.first_row <= range.last_row {
                if block.last_row >= range.first_row {
                    return Ok(None);
                }
                row = shifted_row(block, row, count)?;
            }
        }
        Ok(Some(row))
    };
    if let Some(source) = source {
        if shifted_first(source)? != Some(source.first_row) {
            return Err(error(source, "repeating rows conflict with a Pivot source"));
        }
    }
    let Some(first_row) = shifted_first(output)? else {
        return Err(error(output, "repeating rows intersect a Pivot output"));
    };
    let last_row = first_row + (output.last_row - output.first_row);
    if last_row >= MAX_ROWS {
        return Err(error(output, "Pivot output exceeds worksheet bounds"));
    }
    Ok(BlockBounds {
        first_row,
        last_row,
        ..output
    })
}

use std::collections::{HashMap, HashSet};

pub fn affected_by_repeat(first_rows: &HashMap<usize, usize>, (sheet, row, _): Position) -> bool {
    first_rows.get(&sheet).is_some_and(|&first| row >= first)
}

/// Keep the original allocation for sheets and prefixes outside all repeating rows.
pub struct UntouchedCells<T>(HashMap<Position, T>);

impl<T> UntouchedCells<T> {
    pub fn take(entries: &mut HashMap<Position, T>, first_rows: &HashMap<usize, usize>) -> Self {
        let affected = |&position: &Position| affected_by_repeat(first_rows, position);
        if first_rows.is_empty() || entries.keys().all(affected) {
            return Self(HashMap::new());
        }

        let keys: Vec<_> = entries.keys().copied().filter(affected).collect();
        let active = keys
            .into_iter()
            .filter_map(|key| entries.remove_entry(&key))
            .collect();
        Self(std::mem::replace(entries, active))
    }

    pub fn restore(self, entries: &mut HashMap<Position, T>) {
        if !self.0.is_empty() {
            // Repetition can never move a cell above the first marker.
            let active = std::mem::replace(entries, self.0);
            entries.extend(active);
        }
    }
}

pub fn repeat_entries<T: Clone>(
    entries: HashMap<(usize, usize, usize), T>,
    block: &TemplateBlock,
    count: usize,
) -> Result<HashMap<(usize, usize, usize), T>, String> {
    let mut repeated = HashMap::new();
    for ((sheet, row, column), value) in entries {
        for (target_row, _) in target_rows(block, sheet, row, count)? {
            repeated.insert((sheet, target_row, column), value.clone());
        }
    }
    Ok(repeated)
}

pub fn repeat_set(
    entries: HashSet<(usize, usize, usize)>,
    block: &TemplateBlock,
    count: usize,
) -> Result<HashSet<(usize, usize, usize)>, String> {
    let mut repeated = HashSet::new();
    for (sheet, row, column) in entries {
        for (target_row, _) in target_rows(block, sheet, row, count)? {
            repeated.insert((sheet, target_row, column));
        }
    }
    Ok(repeated)
}

pub fn repeat_row_entries<T: Copy>(
    entries: HashMap<(usize, usize), T>,
    block: &TemplateBlock,
    count: usize,
) -> Result<HashMap<(usize, usize), T>, String> {
    let mut repeated = HashMap::new();
    for ((sheet, row), value) in entries {
        for (target_row, _) in target_rows(block, sheet, row, count)? {
            repeated.insert((sheet, target_row), value);
        }
    }
    Ok(repeated)
}

#[cfg(test)]
mod tests {
    use super::{pivot_output_after_repeats, TemplateBlock, UntouchedCells};
    use crate::operations::BlockBounds;
    use std::collections::HashMap;

    #[test]
    fn repeat_only_processes_rows_starting_at_each_sheets_first_marker() {
        let mut cells = HashMap::from([
            ((0, 0, 0), "title"),
            ((0, 1, 0), "marker"),
            ((1, 4, 0), "other"),
            ((2, 1, 0), "prefix"),
            ((2, 4, 0), "body"),
        ]);
        let first_rows = HashMap::from([(0, 1), (2, 3)]);
        let untouched = UntouchedCells::take(&mut cells, &first_rows);
        assert_eq!(
            cells,
            HashMap::from([((0, 1, 0), "marker"), ((2, 4, 0), "body")])
        );

        cells.clear();
        cells.insert((2, 3, 0), "rendered");
        untouched.restore(&mut cells);
        assert_eq!(
            cells,
            HashMap::from([
                ((0, 0, 0), "title"),
                ((1, 4, 0), "other"),
                ((2, 1, 0), "prefix"),
                ((2, 3, 0), "rendered"),
            ])
        );
    }

    #[test]
    fn balanced_blocks_move_only_the_pivot_output_between_them() {
        let upper = TemplateBlock {
            sheet: 0,
            first_row: 0,
            last_row: 2,
            name: "items".to_owned(),
        };
        let lower = TemplateBlock {
            sheet: 0,
            first_row: 5,
            last_row: 7,
            name: "fees".to_owned(),
        };
        let output = BlockBounds {
            sheet: 0,
            first_row: 3,
            first_column: 0,
            last_row: 4,
            last_column: 1,
        };
        let source = BlockBounds {
            first_row: 8,
            last_row: 9,
            ..output
        };
        let sheets = ["Sales".to_owned()];
        let repeats = [(&lower, 2), (&upper, 4)];

        assert_eq!(
            pivot_output_after_repeats(Some(source), output, &sheets, &repeats).unwrap(),
            BlockBounds {
                first_row: 4,
                last_row: 5,
                ..output
            }
        );
    }

    #[test]
    fn repeating_all_styled_rows_keeps_one_rectangle() {
        let block = TemplateBlock {
            sheet: 0,
            first_row: 1,
            last_row: 4,
            name: "items".to_owned(),
        };
        let style = BlockBounds {
            sheet: 0,
            first_row: 0,
            first_column: 2,
            last_row: 5,
            last_column: 8,
        };

        assert_eq!(
            block.repeat_bounds(style, 3).unwrap(),
            [BlockBounds {
                last_row: 7,
                ..style
            }]
        );
        assert_eq!(
            block.repeat_bounds(style, 0).unwrap(),
            [BlockBounds {
                last_row: 1,
                ..style
            }]
        );
    }
}
