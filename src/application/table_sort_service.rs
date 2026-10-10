use ruxcel_domain::error::DomainError;
use ruxcel_domain::table_sort::sort_table_rows;
use ruxcel_domain::workbook::{TableData, WorkbookState};

pub trait TableSortMetadata {
    fn prepare_sorted_rows(&mut self, state: &mut WorkbookState, table: &TableData);
}

pub struct TableSortService;

impl TableSortService {
    pub fn sort<M: TableSortMetadata>(
        state: &mut WorkbookState,
        metadata: &mut M,
        table: &TableData,
    ) -> Result<(), DomainError> {
        if table.sort_by.is_empty() {
            return Ok(());
        }
        sort_table_rows(state, table)?;
        metadata.prepare_sorted_rows(state, table);
        Ok(())
    }
}
