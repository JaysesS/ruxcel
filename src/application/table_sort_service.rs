use ruxcel_domain::table_sort::{apply_table_sort, TableSort};
use ruxcel_domain::workbook::WorkbookState;

pub trait TableSortMetadata {
    fn prepare_sorted_rows(&mut self, state: &mut WorkbookState, sort: &TableSort<'_>);
}

pub struct TableSortService;

impl TableSortService {
    pub fn sort<M: TableSortMetadata>(
        state: &mut WorkbookState,
        metadata: &mut M,
        sort: &TableSort<'_>,
    ) {
        if sort.table.sort_by.is_empty() {
            return;
        }
        apply_table_sort(state, sort);
        metadata.prepare_sorted_rows(state, sort);
    }
}
