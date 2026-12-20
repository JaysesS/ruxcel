use std::collections::{HashMap, HashSet};

use super::error::DomainError;
use super::formulas::{cell_reference, shift_rows, validate_length_at, StoredFormulaLength};
use super::limits::{validate_range, validate_range_bounds, MAX_COLUMNS, MAX_ROWS};
use super::styles::{NumberFormatOrigin, StyleData};
use super::values::{CellValue, FormulaCache, FormulaCacheRows};
use super::workbook::{FormulaGroup, FormulaGroupKind, Merge, TableData, WorkbookState};

pub type Position = (usize, usize, usize);

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct BlockBounds {
    pub sheet: usize,
    pub first_row: usize,
    pub first_column: usize,
    pub last_row: usize,
    pub last_column: usize,
}

impl BlockBounds {
    pub fn contains(&self, (sheet, row, column): Position) -> bool {
        self.sheet == sheet
            && (self.first_row..=self.last_row).contains(&row)
            && (self.first_column..=self.last_column).contains(&column)
    }

    fn intersects_table(&self, table: &TableData) -> bool {
        self.sheet == table.sheet
            && self.first_row <= table.last_row
            && table.first_row <= self.last_row
            && self.first_column <= table.last_column
            && table.first_column <= self.last_column
    }

    pub fn intersects_table_header_or_totals(&self, table: &TableData) -> bool {
        self.intersects_table(table)
            && ((table.has_header_row && self.first_row <= table.first_row)
                || (table.totals.is_some() && self.last_row >= table.last_row))
    }

    pub fn validate_table_write(&self, tables: &[TableData]) -> Result<(), DomainError> {
        if tables
            .iter()
            .any(|table| self.intersects_table_header_or_totals(table))
        {
            return Err(DomainError::new(
                "use ExcelTable.apply_spec to change a Table header or totals row",
            ));
        }
        Ok(())
    }

    /// Keep a style rectangle attached to the original and inherited rows.
    pub fn insert_rows(&mut self, sheet: usize, row: usize, count: usize, format_from: &str) {
        if self.sheet != sheet {
            return;
        }
        let inherited = format_source_row(row, format_from)
            .is_some_and(|source| (self.first_row..=self.last_row).contains(&source));
        if self.first_row >= row && !inherited {
            self.first_row += count;
        }
        if self.last_row >= row || inherited {
            self.last_row += count;
        }
    }

    /// Returns the intersection and the disjoint pieces of this block outside it.
    pub fn split_intersection(mut self, range: Self) -> Option<(Self, Vec<Self>)> {
        if self.sheet != range.sheet
            || self.first_row > range.last_row
            || range.first_row > self.last_row
            || self.first_column > range.last_column
            || range.first_column > self.last_column
        {
            return None;
        }

        let mut outside = Vec::new();
        if self.first_row < range.first_row {
            outside.push(Self {
                last_row: range.first_row - 1,
                ..self
            });
            self.first_row = range.first_row;
        }
        if self.last_row > range.last_row {
            outside.push(Self {
                first_row: range.last_row + 1,
                ..self
            });
            self.last_row = range.last_row;
        }
        if self.first_column < range.first_column {
            outside.push(Self {
                last_column: range.first_column - 1,
                ..self
            });
            self.first_column = range.first_column;
        }
        if self.last_column > range.last_column {
            outside.push(Self {
                first_column: range.last_column + 1,
                ..self
            });
            self.last_column = range.last_column;
        }
        Some((self, outside))
    }
}

#[derive(Default)]
pub struct FormulaGroupChange {
    pub materialized_shared: Vec<Position>,
    pub cleared_spills: Vec<Position>,
    pub spill_ranges: Vec<BlockBounds>,
}

#[derive(Clone)]
pub enum WriteBlock {
    Dense {
        bounds: BlockBounds,
        snapshot: crate::dense::Dense,
    },
    Cells {
        sheet: usize,
        first_row: usize,
        first_column: usize,
        rows: Vec<Vec<CellValue>>,
        formula_caches: FormulaCacheRows,
    },
    Fill {
        sheet: usize,
        first_row: usize,
        first_column: usize,
        last_row: usize,
        last_column: usize,
        value: CellValue,
        formula_cache: FormulaCache,
    },
}

pub fn write_block_bounds(block: &WriteBlock) -> (usize, usize, usize, usize, usize) {
    match block {
        WriteBlock::Dense { bounds: b, .. } => (
            b.sheet,
            b.first_row,
            b.first_column,
            b.last_row,
            b.last_column,
        ),
        WriteBlock::Cells {
            sheet,
            first_row,
            first_column,
            rows,
            ..
        } => (
            *sheet,
            *first_row,
            *first_column,
            *first_row + rows.len().saturating_sub(1),
            *first_column + rows.first().map_or(0, Vec::len).saturating_sub(1),
        ),
        WriteBlock::Fill {
            sheet,
            first_row,
            first_column,
            last_row,
            last_column,
            ..
        } => (*sheet, *first_row, *first_column, *last_row, *last_column),
    }
}

pub fn materialize_write_block(
    block: WriteBlock,
    mut write: impl FnMut(Position, CellValue, FormulaCache),
) {
    match block {
        WriteBlock::Dense { snapshot, .. } => {
            for (pos, value) in snapshot.cells() {
                write(pos, value.to_cell(), None);
            }
        }
        WriteBlock::Cells {
            sheet,
            first_row,
            first_column,
            rows,
            formula_caches,
        } => {
            for (row, (values, caches)) in rows.into_iter().zip(formula_caches).enumerate() {
                for (column, (value, cache)) in values.into_iter().zip(caches).enumerate() {
                    write(
                        (sheet, first_row + row, first_column + column),
                        value,
                        cache,
                    );
                }
            }
        }
        WriteBlock::Fill {
            sheet,
            first_row,
            first_column,
            last_row,
            last_column,
            value,
            formula_cache,
        } => {
            for row in first_row..=last_row {
                for column in first_column..=last_column {
                    write((sheet, row, column), value.clone(), formula_cache.clone());
                }
            }
        }
    }
}

pub fn ensure_writable(read_only: bool) -> Result<(), DomainError> {
    (!read_only)
        .then_some(())
        .ok_or_else(|| DomainError::new("read-only workbook: mutation is unavailable"))
}

pub fn validate_worksheet_name(name: &str, worksheets: &[String]) -> Result<(), DomainError> {
    let xml_character = |c| matches!(c, '\t' | '\n' | '\r' | ' '..='\u{fffd}' | '\u{10000}'..);
    if name.is_empty()
        || name.chars().count() > 31
        || name.contains([':', '\\', '/', '?', '*', '[', ']'])
        || name.starts_with('\'')
        || name.ends_with('\'')
        || !name.chars().all(xml_character)
    {
        return Err(DomainError::new("add_worksheet: invalid worksheet name"));
    }
    let lowercase = name.to_lowercase();
    if worksheets
        .iter()
        .any(|worksheet| worksheet.to_lowercase() == lowercase)
    {
        return Err(DomainError::new("add_worksheet: invalid worksheet name"));
    }
    Ok(())
}

pub fn worksheet_index(worksheets: &[String], name: &str) -> Result<usize, DomainError> {
    worksheets
        .iter()
        .position(|worksheet| worksheet == name)
        .ok_or_else(|| DomainError::new(format!("worksheet: worksheet not found: {name}")))
}

pub fn merges_intersect(first: &Merge, second: &Merge) -> bool {
    first.sheet == second.sheet
        && first.first_row <= second.last_row
        && second.first_row <= first.last_row
        && first.first_column <= second.last_column
        && second.first_column <= first.last_column
}

pub fn validate_formula_group_change(
    groups: &[FormulaGroup],
    sheet: usize,
    first_row: usize,
    first_column: usize,
    last_row: usize,
    last_column: usize,
    clear: bool,
) -> Result<(), DomainError> {
    for group in groups.iter().filter(|group| group.sheet == sheet) {
        if !intersects(group, first_row, first_column, last_row, last_column) {
            continue;
        }
        match group.kind {
            FormulaGroupKind::Shared(_) => {}
            FormulaGroupKind::Array
                if clear && matches(group, first_row, first_column, last_row, last_column) => {}
            FormulaGroupKind::Array => {
                return Err(DomainError::new(
                    "formula group: array formula can only be cleared as its full range",
                ))
            }
            FormulaGroupKind::Spill
                if first_row == last_row
                    && first_column == last_column
                    && (first_row, first_column) == group.anchor => {}
            FormulaGroupKind::Spill => {
                return Err(DomainError::new(
                    "formula group: spill formula can only be changed through its anchor",
                ))
            }
        }
    }
    Ok(())
}

pub fn prepare_write_range(
    state: &mut WorkbookState,
    sheet: usize,
    first_row: usize,
    first_column: usize,
    last_row: usize,
    last_column: usize,
) -> Result<FormulaGroupChange, DomainError> {
    validate_range_bounds(first_row, first_column, last_row, last_column)?;
    let range = BlockBounds {
        sheet,
        first_row,
        first_column,
        last_row,
        last_column,
    };
    range.validate_table_write(&state.tables)?;
    if state.merges.iter().any(|merge| {
        merge.sheet == sheet
            && first_row <= merge.last_row
            && merge.first_row <= last_row
            && first_column <= merge.last_column
            && merge.first_column <= last_column
            && !(first_row == last_row
                && first_column == last_column
                && (first_row, first_column) == (merge.first_row, merge.first_column))
    }) {
        return Err(DomainError::new("cannot write to a non-anchor merged cell"));
    }
    let groups = validated_formula_groups(state, &[range], false)?;
    Ok(apply_validated_groups(state, &groups))
}

pub fn clear_range(
    state: &mut WorkbookState,
    range: BlockBounds,
    removed: impl FnMut(Position),
) -> Result<FormulaGroupChange, DomainError> {
    if state.tables.iter().any(|table| {
        range.intersects_table_header_or_totals(table)
            || (range.intersects_table(table)
                && (range.first_row < table.first_row
                    || range.first_column < table.first_column
                    || range.last_column > table.last_column
                    || range.last_row > table.last_row))
    }) {
        return Err(DomainError::new(
            "cannot clear a Table header, totals row or boundary",
        ));
    }
    let groups = validated_formula_groups(state, &[range], true)?;
    let change = apply_validated_groups(state, &groups);
    state.dense.clear(range);
    clear_cells(state, |position| range.contains(position), removed);
    Ok(change)
}

fn clear_cells(
    state: &mut WorkbookState,
    matches: impl Fn(Position) -> bool,
    removed: impl FnMut(Position),
) {
    clear_values(state, &matches, removed);
    state.styles.retain(|&position, _| !matches(position));
    state
        .source_styles
        .retain(|&position, _| !matches(position));
}

fn clear_values(
    state: &mut WorkbookState,
    matches: impl Fn(Position) -> bool,
    mut removed: impl FnMut(Position),
) {
    state.values.retain(|&position, _| {
        if matches(position) {
            removed(position);
            return false;
        }
        true
    });
    state
        .formula_caches
        .retain(|&position, _| !matches(position));
}

pub fn freeze_panes(
    state: &mut WorkbookState,
    sheet: usize,
    rows: usize,
    columns: usize,
) -> Result<(), DomainError> {
    if rows >= MAX_ROWS || columns >= MAX_COLUMNS {
        return Err(DomainError::new(
            "freeze_panes: rows or columns exceed worksheet bounds",
        ));
    }
    if (rows, columns) == (0, 0) {
        state.freeze_panes.remove(&sheet);
    } else {
        state.freeze_panes.insert(sheet, (rows, columns));
    }
    Ok(())
}

pub fn clear_worksheet(
    state: &mut WorkbookState,
    sheet: usize,
) -> Result<Vec<String>, DomainError> {
    validate_formula_group_change(
        &state.formula_groups,
        sheet,
        0,
        0,
        MAX_ROWS - 1,
        MAX_COLUMNS - 1,
        true,
    )?;
    state.dense.clear_sheet(sheet);
    let cleared_tables = state
        .tables
        .iter()
        .filter(|table| table.sheet == sheet)
        .map(|table| table.name.clone())
        .collect();
    state
        .values
        .retain(|(value_sheet, _, _), _| *value_sheet != sheet);
    state
        .formula_caches
        .retain(|(value_sheet, _, _), _| *value_sheet != sheet);
    state
        .styles
        .retain(|(style_sheet, _, _), _| *style_sheet != sheet);
    state
        .source_styles
        .retain(|(style_sheet, _, _), _| *style_sheet != sheet);
    state
        .column_widths
        .retain(|(width_sheet, _), _| *width_sheet != sheet);
    state
        .row_heights
        .retain(|(height_sheet, _), _| *height_sheet != sheet);
    state.freeze_panes.remove(&sheet);
    state.merges.retain(|merge| merge.sheet != sheet);
    state.tables.retain(|table| table.sheet != sheet);
    state.formula_groups.retain(|group| group.sheet != sheet);
    Ok(cleared_tables)
}

pub fn merge(
    state: &mut WorkbookState,
    merge: Merge,
    removed: impl FnMut(Position),
) -> Result<(Vec<BlockBounds>, FormulaGroupChange), DomainError> {
    if merge.first_row == merge.last_row && merge.first_column == merge.last_column {
        return Err(DomainError::new("range must contain multiple cells"));
    }
    let bounds = BlockBounds {
        sheet: merge.sheet,
        first_row: merge.first_row,
        first_column: merge.first_column,
        last_row: merge.last_row,
        last_column: merge.last_column,
    };
    if state
        .tables
        .iter()
        .any(|table| bounds.intersects_table(table))
    {
        return Err(DomainError::new("range intersects an Excel Table"));
    }
    if state
        .merges
        .iter()
        .any(|existing| merges_intersect(existing, &merge))
    {
        return Err(DomainError::new("range intersects an existing merge"));
    }
    let anchor = BlockBounds {
        last_row: merge.first_row,
        last_column: merge.first_column,
        ..bounds
    };
    let (_, interior) = bounds
        .split_intersection(anchor)
        .ok_or_else(|| DomainError::new("merge anchor is outside the range"))?;
    let clears = |position| bounds.contains(position) && !anchor.contains(position);
    let change = clear_formula_groups(state, bounds, &interior)?;
    for area in &interior {
        state.dense.clear(*area);
    }
    clear_cells(state, clears, removed);
    state.merges.push(merge);
    Ok((interior, change))
}

pub fn clear_table_formula_groups(
    state: &mut WorkbookState,
    range: BlockBounds,
) -> Result<FormulaGroupChange, DomainError> {
    clear_formula_groups(state, range, &[range])
}

fn clear_formula_groups(
    state: &mut WorkbookState,
    bounds: BlockBounds,
    interior: &[BlockBounds],
) -> Result<FormulaGroupChange, DomainError> {
    let clears = |position| interior.iter().any(|area| area.contains(position));
    let mut groups = Vec::new();
    for group in state
        .formula_groups
        .iter()
        .filter(|group| group.sheet == bounds.sheet)
    {
        if !interior.iter().any(|area| {
            intersects(
                group,
                area.first_row,
                area.first_column,
                area.last_row,
                area.last_column,
            )
        }) {
            continue;
        }
        // Validate the entire affected part of the group, even when it spans both areas.
        // Keeping an array's anchor prevents a full clear even if all its cells overlap.
        let clears_anchor = clears((group.sheet, group.anchor.0, group.anchor.1));
        validate_formula_group_change(
            std::slice::from_ref(group),
            bounds.sheet,
            bounds.first_row.max(group.first_row),
            bounds.first_column.max(group.first_column),
            bounds.last_row.min(group.last_row),
            bounds.last_column.min(group.last_column),
            clears_anchor,
        )?;
        validate_shared_formulas(state, group, clears)?;
        groups.push(group.clone());
    }
    Ok(apply_validated_groups(state, &groups))
}

pub fn prepare_table_changes(
    state: &mut WorkbookState,
    sorted_body: Option<BlockBounds>,
    header_shift: usize,
    changed_totals: &[Position],
    unmapped_value_in: impl Fn(BlockBounds) -> Option<Position>,
) -> Result<FormulaGroupChange, DomainError> {
    let mut changes = Vec::new();
    if let Some(mut body) = sorted_body {
        // Validate existing cells before add_table inserts the header.
        body.first_row -= header_shift;
        body.last_row -= header_shift;
        if let Some((_, row, column)) = unmapped_value_in(body) {
            let address = cell_reference(row, column);
            return Err(DomainError::new(format!(
                "cannot sort unsupported source value at {address}"
            )));
        }
        changes.push(body);
    }
    for &(sheet, row, column) in changed_totals {
        changes.push(BlockBounds {
            sheet,
            first_row: row,
            last_row: row,
            first_column: column,
            last_column: column,
        });
    }
    let groups = validated_formula_groups(state, &changes, false)?;
    for group in &groups {
        validate_shared_formulas(state, group, |position| changed_totals.contains(&position))?;
    }
    // Inserting headers materializes moved shared groups itself. Leave them
    // intact until the insertion has passed its own checks.
    if header_shift != 0 {
        return Ok(FormulaGroupChange::default());
    }
    Ok(apply_validated_groups(state, &groups))
}

fn validate_shared_formulas(
    state: &WorkbookState,
    group: &FormulaGroup,
    clears: impl Fn(Position) -> bool,
) -> Result<(), DomainError> {
    if let FormulaGroupKind::Shared(members) = &group.kind {
        for &(row, column) in members {
            let position = (group.sheet, row, column);
            if clears(position) {
                continue;
            }
            if let Some(CellValue::Formula(expression)) = state.values.get(&position) {
                // Shared groups only come from opened workbooks, patched verbatim.
                validate_length_at(
                    expression,
                    &state.worksheets[group.sheet],
                    row,
                    column,
                    None,
                )?;
            }
        }
    }
    Ok(())
}

pub fn unmerge(
    state: &mut WorkbookState,
    sheet: usize,
    first_row: usize,
    first_column: usize,
    last_row: usize,
    last_column: usize,
) -> Result<(), DomainError> {
    let index = state
        .merges
        .iter()
        .position(|merge| {
            merge.sheet == sheet
                && (
                    merge.first_row,
                    merge.first_column,
                    merge.last_row,
                    merge.last_column,
                ) == (first_row, first_column, last_row, last_column)
        })
        .ok_or_else(|| DomainError::new("range is not merged"))?;
    state.merges.remove(index);
    Ok(())
}

fn format_source_row(row: usize, format_from: &str) -> Option<usize> {
    match format_from {
        "above" => row.checked_sub(1),
        _ => Some(row),
    }
}

/// Move cells after validating the insertion. In each column, rows spaced
/// `count` apart form a chain ending at the first vacant destination.
pub fn shift_cell_rows<T>(
    cells: &mut HashMap<Position, T>,
    sheet: usize,
    row: usize,
    count: usize,
) {
    // Find every start before changing the map. A predecessor above the
    // insertion stays in place, so it cannot displace the current cell.
    let mut starts = Vec::new();
    for &(index, r, column) in cells.keys() {
        if index != sheet || r < row {
            continue;
        }
        if r < row + count || !cells.contains_key(&(sheet, r - count, column)) {
            starts.push((r, column));
        }
    }
    for (mut r, column) in starts {
        let mut next = cells.remove(&(sheet, r, column));
        while let Some(value) = next {
            r += count;
            next = cells.insert((sheet, r, column), value);
        }
    }
}

/// Shift existing cells and return the inherited row once, keyed by column.
pub fn insert_style_rows<T: Clone>(
    styles: &mut HashMap<Position, T>,
    sheet: usize,
    row: usize,
    count: usize,
    format_from: &str,
) -> HashMap<usize, T> {
    let source_row = format_source_row(row, format_from);
    let mut inherited = HashMap::new();
    for (&(style_sheet, style_row, column), style) in styles.iter() {
        if style_sheet == sheet && Some(style_row) == source_row {
            inherited.insert(column, style.clone());
        }
    }
    shift_cell_rows(styles, sheet, row, count);
    inherited
}

pub fn style_with_number_format(mut style: StyleData, number_format: String) -> StyleData {
    if let Some(source) = &mut style.source {
        source.number_format_changed = true;
    }
    style.number_format = number_format;
    style.number_format_origin = NumberFormatOrigin::Automatic;
    style
}

pub enum FormatOrigin {
    Batch,
    Template,
}

pub fn apply_inferred_format(
    state: &mut WorkbookState,
    position: Position,
    value: &CellValue,
    origin: FormatOrigin,
    default_style: fn() -> StyleData,
) {
    let Some(code) = state.defaults.inferred_number_format(value) else {
        return;
    };
    let existing = state.direct_style(position, default_style);
    if matches!(value, CellValue::Number(_)) && existing.is_some() {
        return;
    }
    if let (FormatOrigin::Template, Some(style)) = (origin, existing.as_ref()) {
        let (sheet, row, column) = position;
        // After clear(), a font-only patch has neither a Table format nor a
        // source XF. With an XF, XLSX cannot distinguish the two General codes.
        let table_format =
            style.number_format_origin == NumberFormatOrigin::Table || style.source.is_some();
        if style.has_explicit_number_format()
            || table_format
                && state.tables.iter().any(|table| {
                    table.sheet == sheet && table.body_format_at(row, column) == Some("General")
                })
        {
            return;
        }
    }
    let base = existing.unwrap_or_else(default_style);
    state
        .styles
        .insert(position, style_with_number_format(base, code.to_owned()));
}

pub fn apply_table_column_formats(
    state: &mut WorkbookState,
    table: &TableData,
    previous: Option<&TableData>,
    default_style: fn() -> StyleData,
) {
    let rows = table.body_rows();
    let previous_rows = previous.map(TableData::body_rows).unwrap_or_default();
    for (offset, header) in table.headers.iter().enumerate() {
        let column = table.first_column + offset;
        let format = table.column_formats.get(header);
        let old_format = previous.and_then(|old| {
            let name = old.headers.get(column.checked_sub(old.first_column)?)?;
            old.column_formats.get(name)
        });
        if format == old_format && (format.is_none() || previous_rows == rows) {
            continue;
        }
        for row in rows.clone() {
            // Applying an unrelated Table change must not restore a cleared cell
            // or overwrite a direct format chosen after creating the Table.
            let prior = old_format.filter(|_| previous_rows.contains(&row));
            if format == prior {
                continue;
            }
            let position = (table.sheet, row, column);
            let source = state.source_styles.get(&position);
            let style = state.styles.get(&position).or(source);
            let updated = if let Some(code) = format {
                let mut updated = style_with_number_format(
                    style.cloned().unwrap_or_else(default_style),
                    code.clone(),
                );
                updated.number_format_origin = NumberFormatOrigin::Table;
                updated
            } else {
                let inherited = |s: &StyleData| {
                    Some(&s.number_format) == prior
                        && s.number_format_origin != NumberFormatOrigin::Explicit
                };
                let Some(style) = style.filter(|s| inherited(s)) else {
                    continue;
                };
                if let Some(original) = source.filter(|s| !inherited(s)) {
                    // Reuse the original XF number format without undoing other patches.
                    let mut restored = style.clone();
                    restored.number_format.clone_from(&original.number_format);
                    restored.number_format_origin = original.number_format_origin;
                    if let Some(xf) = &mut restored.source {
                        xf.number_format_changed = false;
                    }
                    restored
                } else {
                    style_with_number_format(style.clone(), default_style().number_format)
                }
            };
            state.styles.insert(position, updated);
        }
    }
}

pub fn updated_table_last_row(
    current: &TableData,
    updated: &TableData,
    context: &str,
) -> Result<usize, DomainError> {
    // Work with an exclusive end so a source with only a totals row can start at A1.
    let end = updated.last_row + 1 - usize::from(current.totals.is_some());
    let last_row = end
        .checked_add(usize::from(updated.totals.is_some()))
        .filter(|_| end >= updated.first_body_row())
        .and_then(|end| end.checked_sub(1))
        .ok_or_else(|| DomainError::new(format!("{context}: invalid range for totals row")))?;
    validate_range(
        context,
        updated.first_row,
        updated.first_column,
        last_row,
        updated.last_column,
    )?;
    Ok(last_row)
}

pub fn table_totals_source_row(table: &TableData, header_shift: usize) -> Option<usize> {
    // An inserted header pushes the row below the original body into the totals row.
    table.totals.as_ref().map(|_| table.last_row - header_shift)
}

pub enum TableCell {
    Blank,
    Value(CellValue),
    Unmapped,
}

pub fn prepare_table_headers(
    current: &TableData,
    updated: &TableData,
    groups: &[FormulaGroup],
    value_at: impl Fn(Position) -> TableCell,
) -> Result<Vec<(Position, CellValue)>, DomainError> {
    if !updated.has_header_row {
        return Ok(Vec::new());
    }
    let row = updated.first_row;
    let mut writes = Vec::new();
    for (offset, header) in updated.headers.iter().enumerate() {
        let column = updated.first_column + offset;
        let position = (updated.sheet, row, column);
        let previous = if row == current.first_row {
            column
                .checked_sub(current.first_column)
                .and_then(|index| current.headers.get(index))
        } else {
            None
        };
        if previous == Some(header) {
            continue;
        }
        validate_formula_group_change(groups, updated.sheet, row, column, row, column, false)?;
        match value_at(position) {
            TableCell::Value(CellValue::Text(text)) if text == *header => continue,
            TableCell::Blank => {}
            TableCell::Value(CellValue::Text(text)) if previous == Some(&text) => {}
            TableCell::Value(CellValue::Formula(_)) if current.total_at(row, column).is_some() => {}
            _ => return Err(DomainError::new("header row is occupied")),
        }
        writes.push((position, CellValue::Text(header.clone())));
    }
    Ok(writes)
}

pub fn validate_table_totals(
    table: &TableData,
    source_row: usize,
    current: Option<&TableData>,
    groups: &[FormulaGroup],
    value_at: impl Fn(Position) -> TableCell,
) -> Result<(), DomainError> {
    let existing_totals = current.filter(|old| old.totals.is_some() && old.last_row == source_row);
    for column in table.first_column..=table.last_column {
        let cell = value_at((table.sheet, source_row, column));
        // An unmapped value can stay under the same function even after a rename.
        if existing_totals.is_some_and(|old| {
            let previous = old.total_at(source_row, column);
            let requested = table.total_at(table.last_row, column);
            (old.first_column..=old.last_column).contains(&column)
                && (requested.is_none()
                    || requested == previous
                    || (previous.is_some() && !matches!(cell, TableCell::Unmapped)))
        }) {
            continue;
        }
        validate_formula_group_change(
            groups,
            table.sheet,
            source_row,
            column,
            source_row,
            column,
            false,
        )?;
        if !matches!(cell, TableCell::Blank) {
            return Err(DomainError::new("totals row is occupied"));
        }
    }
    Ok(())
}

pub struct RowInsertion {
    pub moved_tables: Vec<(usize, String)>,
    pub changed_formulas: HashSet<Position>,
    pub inherited_styles: HashMap<usize, StyleData>,
    pub inherited_source_styles: HashMap<usize, StyleData>,
}

pub fn pivot_output_after_insert(
    source: Option<BlockBounds>,
    output: BlockBounds,
    sheet: usize,
    row: usize,
    count: usize,
) -> Result<BlockBounds, DomainError> {
    let moves = output.sheet == sheet && row <= output.first_row;
    if moves && count >= MAX_ROWS - output.last_row {
        return Err(DomainError::new(
            "insert_rows: insertion exceeds worksheet bounds",
        ));
    }
    if source.is_some_and(|range| range.sheet == sheet && row <= range.last_row)
        || (output.sheet == sheet && output.first_row < row && row <= output.last_row)
    {
        return Err(DomainError::new(
            "insert_rows: range intersects a Pivot source or output",
        ));
    }
    if !moves {
        return Ok(output);
    }
    Ok(BlockBounds {
        first_row: output.first_row + count,
        last_row: output.last_row + count,
        ..output
    })
}

pub fn insert_rows(
    state: &mut WorkbookState,
    sheet: usize,
    row: usize,
    count: usize,
    format_from: &str,
    stored_length: Option<StoredFormulaLength>,
) -> Result<RowInsertion, DomainError> {
    let exceeds_bounds = |value_row: usize| value_row >= MAX_ROWS - count;
    let moved_pane = state
        .freeze_panes
        .get(&sheet)
        .copied()
        .filter(|&(rows, _)| rows >= row);
    let mut styled_cells = state.styles.keys().chain(state.source_styles.keys());
    if state.values.keys().any(|(value_sheet, value_row, _)| {
        *value_sheet == sheet && *value_row >= row && exceeds_bounds(*value_row)
    }) || styled_cells.any(|(style_sheet, style_row, _)| {
        *style_sheet == sheet && *style_row >= row && exceeds_bounds(*style_row)
    }) || state.row_heights.keys().any(|(height_sheet, height_row)| {
        *height_sheet == sheet && *height_row >= row && exceeds_bounds(*height_row)
    }) || state.merges.iter().any(|merge| {
        merge.sheet == sheet && merge.last_row >= row && exceeds_bounds(merge.last_row)
    }) || state.tables.iter().any(|table| {
        table.sheet == sheet && table.first_row >= row && exceeds_bounds(table.last_row)
    }) || state.formula_groups.iter().any(|group| {
        group.sheet == sheet && group.last_row >= row && exceeds_bounds(group.last_row)
    }) || moved_pane.is_some_and(|(rows, _)| exceeds_bounds(rows))
    {
        return Err(DomainError::new(
            "insert_rows: insertion exceeds worksheet bounds",
        ));
    }
    if state
        .merges
        .iter()
        .any(|merge| merge.sheet == sheet && merge.first_row < row && row <= merge.last_row)
        || state
            .formula_groups
            .iter()
            .any(|group| group.sheet == sheet && group.first_row < row && row <= group.last_row)
    {
        return Err(DomainError::new(
            "insert_rows: range intersects a merge or formula group",
        ));
    }
    if state
        .tables
        .iter()
        .any(|table| table.sheet == sheet && table.first_row < row && row <= table.last_row)
    {
        return Err(DomainError::new(
            "insert_rows: range intersects an Excel Table",
        ));
    }

    let shift_position = |(value_sheet, value_row, column): Position| {
        (
            value_sheet,
            if value_sheet == sheet && value_row >= row {
                value_row + count
            } else {
                value_row
            },
            column,
        )
    };
    // A reference on any sheet can change or invalidate the insertion.
    // Stage only rewritten formulas, keyed by their original positions.
    let mut rewrites = HashMap::new();
    let mut changed_sources = HashSet::new();
    for (&position, value) in &state.values {
        let CellValue::Formula(formula) = value else {
            continue;
        };
        let shifted = shift_rows(
            formula,
            &state.worksheets[position.0],
            &state.worksheets[sheet],
            row,
            count,
            &state.worksheets,
            &state.tables,
        )?;
        if shifted != *formula {
            changed_sources.insert(position);
            rewrites.insert(position, CellValue::Formula(shifted));
        }
    }
    // Moving a shared group or rewriting any member emits every member as a
    // standalone formula, even when its own expression did not change.
    for group in &state.formula_groups {
        let moved = group.sheet == sheet && group.first_row >= row;
        if let FormulaGroupKind::Shared(members) = &group.kind {
            let positions = members.iter().map(|&(r, c)| (group.sheet, r, c));
            if moved
                || positions
                    .clone()
                    .any(|position| changed_sources.contains(&position))
            {
                changed_sources.extend(positions);
            }
        } else if moved {
            changed_sources.insert((sheet, group.anchor.0, group.anchor.1));
        }
    }
    let mut changed_formulas = HashSet::new();
    for &source in &changed_sources {
        let value = rewrites.get(&source).or_else(|| state.values.get(&source));
        if let Some(CellValue::Formula(expression)) = value {
            validate_length_at(
                expression,
                &state.worksheets[source.0],
                source.1,
                source.2,
                stored_length,
            )
            .map_err(|error| DomainError::new(format!("insert_rows: {error}")))?;
            changed_formulas.insert(shift_position(source));
        }
    }
    // All checks have passed. Rewrite in the original coordinates before
    // moving the affected cells and their caches together.
    for (source, value) in rewrites {
        state.values.insert(source, value);
    }
    state.dense.shift_rows(sheet, row, count);
    shift_cell_rows(&mut state.values, sheet, row, count);
    shift_cell_rows(&mut state.formula_caches, sheet, row, count);
    let source_row = format_source_row(row, format_from);
    let mut row_heights = std::collections::HashMap::new();
    for (&(height_sheet, height_row), &height) in &state.row_heights {
        row_heights.insert(
            (
                height_sheet,
                if height_sheet == sheet && height_row >= row {
                    height_row + count
                } else {
                    height_row
                },
            ),
            height,
        );
    }
    if let Some(source_row) = source_row {
        if let Some(&height) = state.row_heights.get(&(sheet, source_row)) {
            for inserted_row in row..row + count {
                row_heights.insert((sheet, inserted_row), height);
            }
        }
    }
    for merge in &mut state.merges {
        if merge.sheet == sheet && merge.first_row >= row {
            merge.first_row += count;
            merge.last_row += count;
        }
    }
    for table in &mut state.tables {
        if table.sheet == sheet && table.first_row >= row {
            table.first_row += count;
            table.last_row += count;
        }
    }
    let moved_tables = state
        .tables
        .iter()
        .filter(|table| table.sheet == sheet && table.first_row >= row)
        .map(|table| (table.sheet, table.name.clone()))
        .collect();
    state.formula_groups.retain_mut(|group| {
        if matches!(group.kind, FormulaGroupKind::Shared(_)) {
            return !changed_sources.contains(&(group.sheet, group.anchor.0, group.anchor.1));
        }
        if group.sheet == sheet && group.first_row >= row {
            group.first_row += count;
            group.last_row += count;
            group.anchor.0 += count;
        }
        true
    });
    if let Some((rows, columns)) = moved_pane {
        state.freeze_panes.insert(sheet, (rows + count, columns));
    }
    state.row_heights = row_heights;
    Ok(RowInsertion {
        moved_tables,
        changed_formulas,
        inherited_styles: insert_style_rows(&mut state.styles, sheet, row, count, format_from),
        inherited_source_styles: insert_style_rows(
            &mut state.source_styles,
            sheet,
            row,
            count,
            format_from,
        ),
    })
}

fn validated_formula_groups(
    state: &WorkbookState,
    areas: &[BlockBounds],
    clear: bool,
) -> Result<Vec<FormulaGroup>, DomainError> {
    for area in areas {
        validate_formula_group_change(
            &state.formula_groups,
            area.sheet,
            area.first_row,
            area.first_column,
            area.last_row,
            area.last_column,
            clear,
        )?;
    }
    Ok(state
        .formula_groups
        .iter()
        .filter(|group| {
            areas.iter().any(|area| {
                group.sheet == area.sheet
                    && intersects(
                        group,
                        area.first_row,
                        area.first_column,
                        area.last_row,
                        area.last_column,
                    )
            })
        })
        .cloned()
        .collect())
}

fn apply_validated_groups(
    state: &mut WorkbookState,
    groups: &[FormulaGroup],
) -> FormulaGroupChange {
    let mut change = FormulaGroupChange::default();
    for group in groups {
        let sheet = group.sheet;
        match &group.kind {
            FormulaGroupKind::Shared(members) => {
                change
                    .materialized_shared
                    .extend(members.iter().map(|&(row, column)| (sheet, row, column)));
            }
            FormulaGroupKind::Spill => {
                let spill = BlockBounds {
                    sheet,
                    first_row: group.first_row,
                    first_column: group.first_column,
                    last_row: group.last_row,
                    last_column: group.last_column,
                };
                let anchor = (sheet, group.anchor.0, group.anchor.1);
                change.spill_ranges.push(spill);
                clear_values(
                    state,
                    |position| position != anchor && spill.contains(position),
                    |position| change.cleared_spills.push(position),
                );
            }
            FormulaGroupKind::Array => {}
        }
    }
    state.formula_groups.retain(|group| {
        !groups.iter().any(|changed| {
            group.sheet == changed.sheet
                && group.anchor == changed.anchor
                && group.kind == changed.kind
        })
    });
    change
}

fn intersects(
    group: &FormulaGroup,
    first_row: usize,
    first_column: usize,
    last_row: usize,
    last_column: usize,
) -> bool {
    if let FormulaGroupKind::Shared(members) = &group.kind {
        return members.iter().any(|&(row, column)| {
            (first_row..=last_row).contains(&row) && (first_column..=last_column).contains(&column)
        });
    }
    group.first_row <= last_row
        && first_row <= group.last_row
        && group.first_column <= last_column
        && first_column <= group.last_column
}

fn matches(
    group: &FormulaGroup,
    first_row: usize,
    first_column: usize,
    last_row: usize,
    last_column: usize,
) -> bool {
    (
        group.first_row,
        group.first_column,
        group.last_row,
        group.last_column,
    ) == (first_row, first_column, last_row, last_column)
}

#[cfg(test)]
mod tests {
    use super::{
        clear_range, clear_worksheet, insert_rows, merge, pivot_output_after_insert,
        validate_formula_group_change, BlockBounds,
    };
    use crate::values::CellValue;
    use crate::workbook::{FormulaGroup, FormulaGroupKind, Merge, WorkbookDefaults, WorkbookState};

    fn state() -> WorkbookState {
        let mut state = WorkbookState::empty(Default::default(), WorkbookDefaults::default());
        state.worksheets.push("Sheet1".to_owned());
        state
    }

    #[test]
    fn pivot_insertion_protects_the_source_and_moves_the_whole_output() {
        let output = BlockBounds {
            sheet: 1,
            first_row: 3,
            first_column: 2,
            last_row: 6,
            last_column: 4,
        };
        let source = BlockBounds { sheet: 0, ..output };
        let insert = |sheet, row| pivot_output_after_insert(Some(source), output, sheet, row, 2);

        assert!(insert(0, 3).is_err());
        assert!(insert(1, 4).is_err());
        assert_eq!(insert(0, 7).unwrap(), output);
        assert_eq!(
            insert(1, 3).unwrap(),
            BlockBounds {
                first_row: 5,
                last_row: 8,
                ..output
            }
        );
    }

    #[test]
    fn freeze_panes_keeps_the_previous_split_on_error_and_resets_on_zero_counts() {
        let mut state = state();
        super::freeze_panes(&mut state, 0, 1, 2).unwrap();
        assert!(super::freeze_panes(&mut state, 0, 1_048_576, 0).is_err());
        assert!(super::freeze_panes(&mut state, 0, 0, 16_384).is_err());
        assert_eq!(state.freeze_panes.get(&0), Some(&(1, 2)));

        super::freeze_panes(&mut state, 0, 0, 0).unwrap();
        assert!(!state.freeze_panes.contains_key(&0));
    }

    #[test]
    fn array_group_must_be_cleared_as_a_whole() {
        let group = FormulaGroup {
            sheet: 0,
            first_row: 1,
            first_column: 2,
            last_row: 2,
            last_column: 3,
            anchor: (1, 2),
            kind: FormulaGroupKind::Array,
        };
        assert!(validate_formula_group_change(&[group.clone()], 0, 1, 2, 2, 3, true).is_ok());
        assert!(validate_formula_group_change(&[group], 0, 1, 2, 1, 2, true).is_err());
    }

    #[test]
    fn clear_reports_only_stored_cells_in_sparse_ranges_and_spills() {
        for last in [2, 8] {
            for spill in [false, true] {
                let mut state = state();
                state
                    .values
                    .insert((0, 0, 0), CellValue::Formula("=SEQUENCE(3)".into()));
                state.values.insert((0, 2, 0), CellValue::Number(3.0));
                state.values.insert((0, 9, 0), CellValue::Number(10.0));
                if spill {
                    state.formula_groups.push(FormulaGroup {
                        sheet: 0,
                        first_row: 0,
                        first_column: 0,
                        last_row: last,
                        last_column: last,
                        anchor: (0, 0),
                        kind: FormulaGroupKind::Spill,
                    });
                }
                let end = if spill { 0 } else { last };
                let range = super::BlockBounds {
                    sheet: 0,
                    first_row: 0,
                    first_column: 0,
                    last_row: end,
                    last_column: end,
                };
                let mut removed = Vec::new();

                let change =
                    clear_range(&mut state, range, |position| removed.push(position)).unwrap();
                removed.extend(change.cleared_spills);
                removed.sort_unstable();

                assert_eq!(removed, [(0, 0, 0), (0, 2, 0)]);
                assert_eq!(state.values.len(), 1);
                assert!(state.values.contains_key(&(0, 9, 0)));
            }
        }
    }

    #[test]
    fn read_only_workbook_rejects_mutation() {
        assert!(super::ensure_writable(false).is_ok());
        assert!(super::ensure_writable(true).is_err());
    }

    #[test]
    fn materializes_fill_as_all_cells() {
        let mut positions = Vec::new();
        super::materialize_write_block(
            super::WriteBlock::Fill {
                sheet: 0,
                first_row: 1,
                first_column: 2,
                last_row: 2,
                last_column: 3,
                value: crate::values::CellValue::Number(7.0),
                formula_cache: None,
            },
            |position, value, cache| {
                assert!(matches!(value, crate::values::CellValue::Number(7.0)));
                assert!(cache.is_none());
                positions.push(position);
            },
        );
        assert_eq!(positions, [(0, 1, 2), (0, 1, 3), (0, 2, 2), (0, 2, 3)]);
    }

    #[test]
    fn splitting_a_block_keeps_each_surrounding_cell_once() {
        let block = super::BlockBounds {
            sheet: 0,
            first_row: 0,
            first_column: 0,
            last_row: 2,
            last_column: 2,
        };
        let middle = super::BlockBounds {
            sheet: 0,
            first_row: 1,
            first_column: 1,
            last_row: 1,
            last_column: 1,
        };

        let (intersection, outside) = block.split_intersection(middle).unwrap();
        let mut cells = Vec::new();
        for piece in outside {
            for row in piece.first_row..=piece.last_row {
                for column in piece.first_column..=piece.last_column {
                    cells.push((row, column));
                }
            }
        }
        cells.sort_unstable();

        assert_eq!(intersection, middle);
        assert_eq!(
            cells,
            [
                (0, 0),
                (0, 1),
                (0, 2),
                (1, 0),
                (1, 2),
                (2, 0),
                (2, 1),
                (2, 2)
            ]
        );
        assert!(block
            .split_intersection(super::BlockBounds { sheet: 1, ..middle })
            .is_none());
    }

    #[test]
    fn detects_only_overlapping_merges_on_same_sheet() {
        let merge = |sheet, first_row, last_row| Merge {
            sheet,
            first_row,
            first_column: 0,
            last_row,
            last_column: 1,
        };
        assert!(super::merges_intersect(&merge(0, 1, 2), &merge(0, 2, 3)));
        assert!(!super::merges_intersect(&merge(0, 1, 2), &merge(1, 1, 2)));
    }

    #[test]
    fn rejects_invalid_or_duplicate_worksheet_names() {
        let worksheets = vec!["Data".to_owned()];
        assert!(super::validate_worksheet_name("data", &worksheets).is_err());
        assert!(super::validate_worksheet_name("bad/name", &worksheets).is_err());
        assert!(super::validate_worksheet_name("Report", &worksheets).is_ok());
    }

    #[test]
    fn merge_and_clear_remove_interior_domain_values() {
        let mut state = state();
        state
            .values
            .insert((0, 0, 0), CellValue::Text("anchor".to_owned()));
        state
            .values
            .insert((0, 0, 1), CellValue::Text("interior".to_owned()));
        merge(
            &mut state,
            Merge {
                sheet: 0,
                first_row: 0,
                first_column: 0,
                last_row: 0,
                last_column: 1,
            },
            |_| {},
        )
        .unwrap();
        assert!(state.values.contains_key(&(0, 0, 0)));
        assert!(!state.values.contains_key(&(0, 0, 1)));
        let anchor = super::BlockBounds {
            sheet: 0,
            first_row: 0,
            first_column: 0,
            last_row: 0,
            last_column: 0,
        };
        clear_range(&mut state, anchor, |_| {}).unwrap();
        assert!(!state.values.contains_key(&(0, 0, 0)));
    }

    #[test]
    fn shifting_cells_keeps_dense_columns_and_separate_runs_across_gaps() {
        let positions = [
            (0, 0, 0),
            (0, 1, 0),
            (0, 2, 0),
            (0, 3, 0),
            (0, 4, 0),
            (0, 7, 0),
            (0, 9, 0),
            (0, 1, 1),
            (0, 3, 1),
            (1, 1, 0),
        ];
        for (row, count) in [(0, 1), (1, 2), (3, 4)] {
            let mut cells = positions.into_iter().map(|pos| (pos, pos)).collect();

            super::shift_cell_rows(&mut cells, 0, row, count);

            assert_eq!(cells.len(), positions.len());
            for source @ (sheet, r, column) in positions {
                let destination = if sheet == 0 && r >= row { r + count } else { r };
                assert_eq!(cells[&(sheet, destination, column)], source);
            }
        }
    }

    #[test]
    fn inserting_rows_materializes_only_existing_shared_formulas() {
        let mut state = state();
        state.worksheets.push("Other".to_owned());
        state.formula_groups.push(FormulaGroup {
            sheet: 1,
            first_row: 0,
            first_column: 0,
            last_row: 3,
            last_column: 0,
            anchor: (0, 0),
            kind: FormulaGroupKind::Shared(vec![(0, 0), (3, 0)]),
        });
        state
            .values
            .insert((1, 0, 0), CellValue::Formula("=Sheet1!A1".to_owned()));
        state.values.insert((1, 1, 0), CellValue::Number(7.0));
        state
            .values
            .insert((1, 3, 0), CellValue::Formula("=Sheet1!A4".to_owned()));

        let insertion = insert_rows(&mut state, 0, 1, 1, "above", None).unwrap();

        assert_eq!(insertion.changed_formulas, [(1, 0, 0), (1, 3, 0)].into());
        assert!(state.formula_groups.is_empty());
        assert!(matches!(
            state.values.get(&(1, 1, 0)),
            Some(CellValue::Number(7.0))
        ));
        assert!(!state.values.contains_key(&(1, 2, 0)));
    }

    #[test]
    fn inserting_rows_moves_values_and_rewrites_formulas() {
        let mut state = state();
        state
            .values
            .insert((0, 0, 0), CellValue::Formula("=A2".to_owned()));
        state
            .values
            .insert((0, 1, 0), CellValue::Text("moved".to_owned()));
        insert_rows(&mut state, 0, 1, 1, "above", None).unwrap();
        assert!(
            matches!(state.values.get(&(0, 0, 0)), Some(CellValue::Formula(formula)) if formula == "=A3")
        );
        assert!(
            matches!(state.values.get(&(0, 2, 0)), Some(CellValue::Text(value)) if value == "moved")
        );
    }

    #[test]
    fn clearing_worksheet_removes_its_domain_data() {
        let mut state = state();
        state
            .values
            .insert((0, 0, 0), CellValue::Text("value".to_owned()));
        state.row_heights.insert((0, 0), 20.0);
        clear_worksheet(&mut state, 0).unwrap();
        assert!(state.values.is_empty());
        assert!(state.row_heights.is_empty());
    }
}
