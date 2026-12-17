use std::collections::HashSet;

use ruxcel_domain::formulas::references_rows;
use ruxcel_domain::template::{
    find_blocks, repeat_entries, repeat_row_entries, repeat_set, shifted_row, target_rows,
    TemplateBlock,
};
use ruxcel_domain::values::{CellValue, FormulaCache};
use ruxcel_domain::workbook::WorkbookState;

use crate::workbook_service::OpenedWorkbook;

pub trait TemplateContext {
    type Item;
    type Error;

    fn error(&self, message: String) -> Self::Error;
    fn collection(&self, name: &str) -> Result<Vec<Self::Item>, Self::Error>;
    fn render_text(&self, text: &str, item: Option<&Self::Item>) -> Result<CellValue, Self::Error>;
    fn formula_cache(&self, text: &str) -> Result<FormulaCache, Self::Error>;
    fn render_formula(&self, expression: &str) -> Result<String, Self::Error>;
}

pub trait TemplateMetadata {
    fn has_origin(&self) -> bool;
    fn formula_patches(&self) -> Vec<((usize, usize, usize), String)>;
    fn prepare_template(&mut self, state: &mut WorkbookState, sheets: &HashSet<usize>);
    fn repeat_block(&mut self, block: &TemplateBlock, count: usize) -> Result<(), String>;
    fn exceeds_bounds(&self, block: &TemplateBlock, count: usize) -> Result<bool, String>;
    fn insert_patch(&mut self, position: (usize, usize, usize), value: CellValue);
    fn finish_template(&mut self, state: &WorkbookState, sheets: &HashSet<usize>);
}

pub struct TemplateService;

impl TemplateService {
    pub fn render<M: TemplateMetadata, C: TemplateContext>(
        workbook: &mut OpenedWorkbook<M>,
        context: &C,
        render_formulas: bool,
        mut repeat_styles: impl FnMut(&TemplateBlock, usize) -> Result<(), String>,
    ) -> Result<(), C::Error> {
        let mut blocks = find_blocks(&workbook.state).map_err(|error| context.error(error))?;
        let sheets = blocks
            .iter()
            .map(|block| block.sheet)
            .collect::<HashSet<_>>();
        if workbook.metadata.has_origin() {
            workbook
                .metadata
                .prepare_template(&mut workbook.state, &sheets);
        }
        blocks.sort_by_key(|block| (block.sheet, std::cmp::Reverse(block.first_row)));
        for block in &blocks {
            Self::render_block(workbook, context, block, &mut repeat_styles)?;
        }
        let mut caches = Vec::new();
        for (position, value) in &mut workbook.state.values {
            let CellValue::Text(text) = value else {
                continue;
            };
            let rendered = context.render_text(text, None)?;
            if let Some(cache) = context.formula_cache(text)? {
                caches.push((*position, cache));
            }
            if workbook.metadata.has_origin() && text.contains("{{") {
                workbook.metadata.insert_patch(*position, rendered.clone());
            }
            *value = rendered;
        }
        for (position, cache) in caches {
            match cache {
                Some(value) => {
                    workbook.state.formula_caches.insert(position, value);
                }
                None => {
                    workbook.state.formula_cache_absent.insert(position);
                }
            }
        }
        if render_formulas {
            let formulas = workbook
                .state
                .values
                .iter()
                .filter_map(|(position, value)| match value {
                    CellValue::Formula(formula)
                        if formula.contains("{{") || formula.contains("}}") =>
                    {
                        Some((*position, context.render_formula(formula)))
                    }
                    _ => None,
                })
                .collect::<Vec<_>>();
            for (position, formula) in formulas {
                let value = CellValue::Formula(formula?);
                workbook.state.values.insert(position, value.clone());
                if workbook.metadata.has_origin() {
                    workbook.metadata.insert_patch(position, value);
                }
            }
        }
        // A typed replacement or a formula placeholder can introduce a new reference.
        for block in &blocks {
            Self::validate_formulas(workbook, context, block)?;
        }
        if workbook.metadata.has_origin() {
            workbook.metadata.finish_template(&workbook.state, &sheets);
        }
        Ok(())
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
    ) -> Result<(), C::Error> {
        Self::validate_formulas(workbook, context, block)?;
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
        let items = context.collection(&block.name)?;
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
        let values = std::mem::take(&mut workbook.state.values);
        for ((sheet, row, column), value) in values {
            for (target_row, item) in
                target_rows(block, sheet, row, items.len()).map_err(|error| context.error(error))?
            {
                let value = match (&value, item) {
                    (CellValue::Text(text), Some(index)) => {
                        context.render_text(text, Some(&items[index]))?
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
        workbook.state.formula_cache_absent = repeat_set(
            std::mem::take(&mut workbook.state.formula_cache_absent),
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
        Ok(())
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
