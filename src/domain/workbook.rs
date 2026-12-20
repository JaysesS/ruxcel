use std::collections::{HashMap, HashSet};
use std::sync::Arc;

use unicase::UniCase;

use super::error::DomainError;
use super::limits::cell_position;
use super::styles::StyleData;
use super::values::{CachedValue, CellValue};

#[derive(Clone)]
pub struct WorkbookDefaults {
    pub timezone: String,
    pub number: String,
    pub money: String,
    pub percent: String,
    pub date: String,
    pub datetime: String,
    pub time: String,
}

impl Default for WorkbookDefaults {
    fn default() -> Self {
        Self {
            timezone: "UTC".to_owned(),
            number: "General".to_owned(),
            money: "$#,##0.00".to_owned(),
            percent: "0.00%".to_owned(),
            date: "yyyy-mm-dd".to_owned(),
            datetime: "yyyy-mm-dd hh:mm:ss".to_owned(),
            time: "hh:mm:ss".to_owned(),
        }
    }
}

impl WorkbookDefaults {
    pub fn inferred_number_format(&self, value: &CellValue) -> Option<&str> {
        match value {
            CellValue::Date(_) => Some(&self.date),
            CellValue::DateTime(_) => Some(&self.datetime),
            CellValue::Number(_) if self.number != "General" => Some(&self.number),
            _ => None,
        }
    }
}

#[derive(Clone)]
pub struct WorkbookState {
    pub dense: crate::dense::Dense,
    pub worksheets: Vec<String>,
    pub date_1904: bool,
    pub values: HashMap<(usize, usize, usize), CellValue>,
    pub styles: HashMap<(usize, usize, usize), StyleData>,
    pub source_styles: HashMap<(usize, usize, usize), StyleData>,
    pub named_styles: HashMap<String, StyleData>,
    pub column_widths: HashMap<(usize, usize), f64>,
    pub row_heights: HashMap<(usize, usize), f64>,
    pub freeze_panes: HashMap<usize, (usize, usize)>,
    pub merges: Vec<Merge>,
    pub tables: Vec<TableData>,
    pub pivot_sources: HashSet<String>,
    pub formula_groups: Vec<FormulaGroup>,
    pub formula_caches: HashMap<(usize, usize, usize), CachedValue>,
    pub read_only: bool,
    pub requires_commit: bool,
    pub defaults: WorkbookDefaults,
}

impl WorkbookState {
    pub fn empty(named_styles: HashMap<String, StyleData>, defaults: WorkbookDefaults) -> Self {
        Self {
            worksheets: Vec::new(),
            dense: Default::default(),
            date_1904: false,
            values: HashMap::new(),
            styles: HashMap::new(),
            source_styles: HashMap::new(),
            named_styles,
            column_widths: HashMap::new(),
            row_heights: HashMap::new(),
            freeze_panes: HashMap::new(),
            merges: Vec::new(),
            tables: Vec::new(),
            pivot_sources: HashSet::new(),
            formula_groups: Vec::new(),
            formula_caches: HashMap::new(),
            read_only: false,
            requires_commit: false,
            defaults,
        }
    }
}

/// In-memory identity shared by a table and its handles, independent of its name and XLSX part.
#[derive(Clone, Default)]
pub struct TableId(Arc<()>);

impl PartialEq for TableId {
    fn eq(&self, other: &Self) -> bool {
        Arc::ptr_eq(&self.0, &other.0)
    }
}

#[derive(Clone)]
pub struct TableData {
    pub id: TableId,
    pub sheet: usize,
    pub first_row: usize,
    pub first_column: usize,
    pub last_row: usize,
    pub last_column: usize,
    pub has_header_row: bool,
    pub headers: Vec<String>,
    pub name: String,
    pub style: Option<String>,
    pub totals: Option<HashMap<String, String>>,
    pub column_formats: HashMap<String, String>,
    pub sort_by: Vec<SortKeyData>,
}

impl TableData {
    pub fn first_body_row(&self) -> usize {
        self.first_row + usize::from(self.has_header_row)
    }

    pub fn body_rows(&self) -> std::ops::Range<usize> {
        self.first_body_row()..self.last_row + 1 - usize::from(self.totals.is_some())
    }

    pub fn same_schema(&self, other: &Self) -> bool {
        self.first_row == other.first_row
            && self.first_column == other.first_column
            && self.last_row == other.last_row
            && self.last_column == other.last_column
            && self.has_header_row == other.has_header_row
            && self.headers == other.headers
            && self.column_formats == other.column_formats
    }

    pub fn validate_body(&self, previous: Option<&Self>) -> Result<(), DomainError> {
        // A source table may already be empty. Only its name and style can change.
        if !self.body_rows().is_empty()
            || previous.is_some_and(|old| {
                self.same_schema(old) && self.totals == old.totals && self.sort_by.is_empty()
            })
        {
            return Ok(());
        }
        Err(DomainError::new("table requires at least one data row"))
    }

    pub fn body_format_at(&self, row: usize, column: usize) -> Option<&str> {
        if !self.body_rows().contains(&row) {
            return None;
        }
        let header = self.headers.get(column.checked_sub(self.first_column)?)?;
        self.column_formats.get(header).map(String::as_str)
    }

    pub fn total_at(&self, row: usize, column: usize) -> Option<&str> {
        if row != self.last_row {
            return None;
        }
        let header = self.headers.get(column.checked_sub(self.first_column)?)?;
        self.totals.as_ref()?.get(header).map(String::as_str)
    }

    pub fn keeps_total(&self, previous: &Self, column: usize) -> bool {
        let Some(function) = self.total_at(self.last_row, column) else {
            return false;
        };
        let offset = column - self.first_column;
        self.name == previous.name
            && self.first_row == previous.first_row
            && self.first_column == previous.first_column
            && self.last_row == previous.last_row
            && self.last_column == previous.last_column
            && self.headers.get(offset) == previous.headers.get(offset)
            && previous.total_at(self.last_row, column) == Some(function)
    }

    pub fn prepare_name(&mut self, tables: &[TableData]) -> Result<(), DomainError> {
        let taken = |name: &str| {
            tables
                .iter()
                .any(|table| table.id != self.id && table.name.eq_ignore_ascii_case(name))
        };
        if self.name.is_empty() {
            let mut number = tables.len() + 1;
            loop {
                let name = format!("Table{number}");
                if !taken(&name) {
                    self.name = name;
                    return Ok(());
                }
                number += 1;
            }
        }

        let name = &self.name;
        if name.len() > 255
            || name.starts_with(|c: char| c.is_ascii_digit())
            || !name
                .bytes()
                .all(|byte| byte.is_ascii_alphanumeric() || byte == b'_')
            || cell_position(&name.to_ascii_uppercase()).is_ok()
            || taken(name)
        {
            return Err(DomainError::new("invalid or duplicate table name"));
        }
        Ok(())
    }

    pub fn validate_headers(&self) -> Result<(), DomainError> {
        if self.headers.len() != self.last_column - self.first_column + 1 {
            return Err(DomainError::new("headers length must match range width"));
        }
        let mut names = HashSet::new();
        for header in &self.headers {
            if header.is_empty() {
                return Err(DomainError::new("header row must contain non-empty text"));
            }
            if !names.insert(UniCase::unicode(header.as_str())) {
                return Err(DomainError::new("headers must be unique"));
            }
        }
        Ok(())
    }
}

#[derive(Clone)]
pub struct SortKeyData {
    pub column: SortColumn,
    pub descending: bool,
}

#[derive(Clone)]
pub enum SortColumn {
    Header(String),
    Index(usize),
}

#[derive(Clone, PartialEq)]
pub struct Merge {
    pub sheet: usize,
    pub first_row: usize,
    pub first_column: usize,
    pub last_row: usize,
    pub last_column: usize,
}

#[derive(Clone, PartialEq)]
pub enum FormulaGroupKind {
    Shared(Vec<(usize, usize)>),
    Array,
    Spill,
}

#[derive(Clone)]
pub struct FormulaGroup {
    pub sheet: usize,
    pub first_row: usize,
    pub first_column: usize,
    pub last_row: usize,
    pub last_column: usize,
    pub anchor: (usize, usize),
    pub kind: FormulaGroupKind,
}
