use std::collections::{HashMap, HashSet};

use ruxcel_domain::formulas::{
    cell_reference, references_rows, validate_length_at, StoredFormulaLength,
};
use ruxcel_domain::operations::{BlockBounds, Position};
use ruxcel_domain::template::{
    find_blocks, repeat_entries, repeat_row_entries, repeat_set, shifted_row, target_rows,
    TemplateBlock, UntouchedCells,
};
use ruxcel_domain::values::{CellValue, FormulaCache};
use ruxcel_domain::workbook::WorkbookState;

use crate::workbook_service::{OpenedWorkbook, WorkbookCodec};

pub trait TemplateContext {
    type Item;
    type Error;

    fn error(&self, message: String) -> Self::Error;
    fn collection(
        &self,
        sheet: &str,
        block: &TemplateBlock,
    ) -> Result<Vec<Self::Item>, Self::Error>;
    fn render_text(
        &self,
        text: &str,
        item: Option<&Self::Item>,
        source: (&str, usize, usize),
    ) -> Result<(CellValue, FormulaCache), Self::Error>;
    fn render_formula(
        &self,
        expression: &str,
        source: (&str, usize, usize),
    ) -> Result<String, Self::Error>;
}

pub trait TemplateMetadata {
    type Untouched;

    fn has_origin(&self) -> bool;
    fn has_unmapped_value_in_row(&self, sheet: usize, row: usize) -> bool;
    fn formula_patches(&self) -> Vec<((usize, usize, usize), String)>;
    fn prepare_template(&mut self, state: &WorkbookState, first_rows: &HashMap<usize, usize>);
    fn take_untouched(&mut self, first_rows: &HashMap<usize, usize>) -> Self::Untouched;
    fn restore_untouched(&mut self, untouched: Self::Untouched);
    fn repeat_block(&mut self, block: &TemplateBlock, count: usize) -> Result<(), String>;
    fn exceeds_bounds(&self, block: &TemplateBlock, count: usize) -> Result<bool, String>;
    fn insert_patch(&mut self, position: (usize, usize, usize), value: CellValue);
    fn finish_template(
        &mut self,
        state: &WorkbookState,
        first_rows: &HashMap<usize, usize>,
        repeats: &[(&TemplateBlock, usize)],
    ) -> Result<(), String>;
}

pub struct TemplateService;

impl TemplateService {
    /// Return only typed replacements that need a format after pending styles are resolved.
    pub fn render<M: TemplateMetadata, C: TemplateContext>(
        workbook: &mut OpenedWorkbook<M>,
        codec: &impl WorkbookCodec<Metadata = M>,
        context: &C,
        render_formulas: bool,
        stored_length: Option<StoredFormulaLength>,
        mut repeat_styles: impl FnMut(&TemplateBlock, usize) -> Result<(), String>,
    ) -> Result<HashSet<Position>, C::Error> {
        let mut replacements = HashSet::new();
        let mut blocks = find_blocks(&workbook.state, |sheet, row| {
            workbook.metadata.has_unmapped_value_in_row(sheet, row)
        })
        .map_err(|error| context.error(error))?;
        if !blocks.is_empty() && workbook.metadata.has_origin() {
            // The group range can reach a marker even when that row has no formula cells.
            codec
                .hydrate_formula_groups(&mut workbook.state, &mut workbook.metadata)
                .map_err(|error| context.error(format!("Template.render: {error}")))?;
        }
        blocks.sort_by_key(|block| (block.sheet, std::cmp::Reverse(block.first_row)));
        let mut first_rows = HashMap::new();
        for block in &blocks {
            Self::validate_formulas(workbook, context, block)?;
            // Blocks render bottom-up, so the last entry per sheet is its first affected row.
            first_rows.insert(block.sheet, block.first_row);
        }
        if workbook.metadata.has_origin() {
            workbook
                .metadata
                .prepare_template(&workbook.state, &first_rows);
        }
        for (position, value) in &mut workbook.state.values {
            let (sheet, row, column) = *position;
            let sheet_name = &workbook.state.worksheets[sheet];
            let (rendered, cache) = match value {
                CellValue::Text(text) if text.contains("{{") || text.contains("}}") => {
                    // Render block bodies only when their item is available.
                    if blocks.iter().any(|block| {
                        block.sheet == sheet && (block.first_row..=block.last_row).contains(&row)
                    }) {
                        continue;
                    }
                    context.render_text(text, None, (sheet_name, row, column))?
                }
                CellValue::Formula(formula)
                    if render_formulas && (formula.contains("{{") || formula.contains("}}")) =>
                {
                    let rendered = context.render_formula(formula, (sheet_name, row, column))?;
                    if rendered == *formula {
                        continue;
                    }
                    (CellValue::Formula(rendered), None)
                }
                _ => continue,
            };
            BlockBounds {
                sheet,
                first_row: row,
                first_column: column,
                last_row: row,
                last_column: column,
            }
            .validate_table_write(&workbook.state.tables)
            .map_err(|error| {
                let address = cell_reference(row, column);
                context.error(format!("Template.render: {sheet_name}!{address}: {error}"))
            })?;
            if let CellValue::Formula(expression) = &rendered {
                validate_length_at(expression, sheet_name, row, column, stored_length)
                    .map_err(|error| context.error(format!("Template.render: {error}")))?;
                if let Some(cache) = cache {
                    workbook.state.formula_caches.insert(*position, cache);
                }
            }
            if workbook.metadata.has_origin() {
                workbook.metadata.insert_patch(*position, rendered.clone());
            }
            if workbook
                .state
                .defaults
                .inferred_number_format(&rendered)
                .is_some()
            {
                replacements.insert(*position);
            }
            *value = rendered;
        }
        // Only the suffix starting at the first marker can move on each sheet.
        // Both formula checks and the final OOXML pass need the complete workbook.
        let state = &mut workbook.state;
        let values = UntouchedCells::take(&mut state.values, &first_rows);
        let styles = UntouchedCells::take(&mut state.styles, &first_rows);
        let source_styles = UntouchedCells::take(&mut state.source_styles, &first_rows);
        let caches = UntouchedCells::take(&mut state.formula_caches, &first_rows);
        let metadata = workbook.metadata.take_untouched(&first_rows);
        let repeats = blocks
            .iter()
            .map(|block| {
                Self::render_block(
                    workbook,
                    context,
                    block,
                    &mut repeat_styles,
                    &mut replacements,
                )
                .map(|count| (block, count))
            })
            .collect::<Result<Vec<_>, _>>();
        let state = &mut workbook.state;
        values.restore(&mut state.values);
        styles.restore(&mut state.styles);
        source_styles.restore(&mut state.source_styles);
        caches.restore(&mut state.formula_caches);
        workbook.metadata.restore_untouched(metadata);
        let repeats = repeats?;
        // A typed replacement or a formula placeholder can introduce a new reference.
        for block in &blocks {
            Self::validate_formulas(workbook, context, block)?;
        }
        if workbook.metadata.has_origin() {
            workbook
                .metadata
                .finish_template(&workbook.state, &first_rows, &repeats)
                .map_err(|error| context.error(error))?;
        }
        Ok(replacements)
    }

    fn validate_formulas<M: TemplateMetadata, C: TemplateContext>(
        workbook: &OpenedWorkbook<M>,
        context: &C,
        block: &TemplateBlock,
    ) -> Result<(), C::Error> {
        let state = &workbook.state;
        let conflicts = |sheet, row, formula: &str| {
            (sheet == block.sheet && row >= block.first_row)
                || references_rows(formula, sheet, block, &state.worksheets, &state.tables)
        };
        let has_formula = state.values.iter().any(|(&(sheet, row, _), value)| {
            matches!(value, CellValue::Formula(formula) if conflicts(sheet, row, formula))
        }) || workbook
            .metadata
            .formula_patches()
            .into_iter()
            .any(|((sheet, row, _), formula)| conflicts(sheet, row, &formula));
        if has_formula
            || state
                .formula_groups
                .iter()
                .any(|group| group.sheet == block.sheet && group.last_row >= block.first_row)
        {
            return Err(context.error(format!(
                "Template.render: {}!{}:{} repeating rows conflict with a formula",
                state.worksheets[block.sheet],
                block.first_row + 1,
                block.last_row + 1,
            )));
        }
        Ok(())
    }

    fn render_block<M: TemplateMetadata, C: TemplateContext>(
        workbook: &mut OpenedWorkbook<M>,
        context: &C,
        block: &TemplateBlock,
        repeat_styles: impl FnOnce(&TemplateBlock, usize) -> Result<(), String>,
        replacements: &mut HashSet<Position>,
    ) -> Result<usize, C::Error> {
        let state = &workbook.state;
        if state.merges.iter().any(|merge| {
            merge.sheet == block.sheet
                && merge.first_row <= block.last_row
                && block.first_row <= merge.last_row
        }) || state.tables.iter().any(|table| {
            table.sheet == block.sheet
                && table.first_row <= block.last_row
                && block.first_row <= table.last_row
        }) {
            return Err(context.error(
                "Template: repeating rows cannot intersect merge, table, or formula".to_owned(),
            ));
        }
        let items = context.collection(&state.worksheets[block.sheet], block)?;
        let body_rows = block.last_row - block.first_row - 1;
        if block.first_row + items.len() * body_rows > 1_048_576
            || Self::exceeds_bounds(&workbook.state, block, items.len())
            || workbook
                .metadata
                .exceeds_bounds(block, items.len())
                .map_err(|error| context.error(error))?
        {
            return Err(
                context.error("Template: repeating rows exceed worksheet bounds".to_owned())
            );
        }
        repeat_styles(block, items.len()).map_err(|error| context.error(error))?;
        *replacements = repeat_set(std::mem::take(replacements), block, items.len())
            .map_err(|error| context.error(error))?;
        let values = std::mem::take(&mut workbook.state.values);
        for ((sheet, row, column), value) in values {
            for (target_row, item) in
                target_rows(block, sheet, row, items.len()).map_err(|error| context.error(error))?
            {
                let value = match (&value, item) {
                    (CellValue::Text(text), Some(index)) => {
                        let source = (workbook.state.worksheets[sheet].as_str(), row, column);
                        let (rendered, _) =
                            context.render_text(text, Some(&items[index]), source)?;
                        if workbook
                            .state
                            .defaults
                            .inferred_number_format(&rendered)
                            .is_some()
                        {
                            replacements.insert((sheet, target_row, column));
                        }
                        rendered
                    }
                    _ => value.clone(),
                };
                workbook
                    .state
                    .values
                    .insert((sheet, target_row, column), value);
            }
        }
        workbook.state.styles = repeat_entries(
            std::mem::take(&mut workbook.state.styles),
            block,
            items.len(),
        )
        .map_err(|error| context.error(error))?;
        workbook.state.source_styles = repeat_entries(
            std::mem::take(&mut workbook.state.source_styles),
            block,
            items.len(),
        )
        .map_err(|error| context.error(error))?;
        workbook.state.formula_caches = repeat_entries(
            std::mem::take(&mut workbook.state.formula_caches),
            block,
            items.len(),
        )
        .map_err(|error| context.error(error))?;
        workbook.state.row_heights = repeat_row_entries(
            std::mem::take(&mut workbook.state.row_heights),
            block,
            items.len(),
        )
        .map_err(|error| context.error(error))?;
        workbook
            .metadata
            .repeat_block(block, items.len())
            .map_err(|error| context.error(error))?;
        for merge in &mut workbook.state.merges {
            if merge.sheet == block.sheet && merge.first_row > block.last_row {
                merge.first_row = shifted_row(block, merge.first_row, items.len())
                    .map_err(|error| context.error(error))?;
                merge.last_row = shifted_row(block, merge.last_row, items.len())
                    .map_err(|error| context.error(error))?;
            }
        }
        for table in &mut workbook.state.tables {
            if table.sheet == block.sheet && table.first_row > block.last_row {
                table.first_row = shifted_row(block, table.first_row, items.len())
                    .map_err(|error| context.error(error))?;
                table.last_row = shifted_row(block, table.last_row, items.len())
                    .map_err(|error| context.error(error))?;
            }
        }
        Ok(items.len())
    }

    fn exceeds_bounds(state: &WorkbookState, block: &TemplateBlock, count: usize) -> bool {
        let exceeds = |row| {
            row > block.last_row && shifted_row(block, row, count).is_ok_and(|row| row >= 1_048_576)
        };
        state
            .values
            .keys()
            .any(|(sheet, row, _)| *sheet == block.sheet && exceeds(*row))
            || state
                .styles
                .keys()
                .chain(state.source_styles.keys())
                .any(|(sheet, row, _)| *sheet == block.sheet && exceeds(*row))
            || state
                .row_heights
                .keys()
                .any(|(sheet, row)| *sheet == block.sheet && exceeds(*row))
            || state
                .merges
                .iter()
                .any(|merge| merge.sheet == block.sheet && exceeds(merge.last_row))
            || state
                .tables
                .iter()
                .any(|table| table.sheet == block.sheet && exceeds(table.last_row))
    }
}
