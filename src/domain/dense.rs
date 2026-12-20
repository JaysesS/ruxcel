//! Row-major scalar snapshots. The slot is both a type tag and a block-local
//! index. Text shares a UTF-8 arena, so even unique strings need no allocation
//! per resident cell. Blocks are shared until an explicit clear changes a slot.
use std::sync::Arc;

use crate::operations::{style_with_number_format, BlockBounds, Position};
use crate::styles::StyleData;
use crate::values::{CellValue, DateTimeValue, DateValue};
use crate::workbook::{WorkbookDefaults, WorkbookState};

const MAX_ROWS: usize = 256;
const MAX_CELLS: usize = u16::MAX as usize;
const MAX_TEXT: usize = 256 * 1024;

#[derive(Clone, Copy)]
enum Slot {
    Cleared,
    EmptyText(u16),
    Blank,
    Boolean(bool),
    Number(u16),
    Text(u16),
    Date(u16),
    DateTime(u16),
}

#[derive(Clone, Copy)]
pub enum Scalar<'a> {
    Blank,
    Boolean(bool),
    Number(f64),
    Text(&'a str),
    Date(&'a DateValue),
    DateTime(&'a DateTimeValue),
}

impl<'a> Scalar<'a> {
    pub fn from_cell(value: &'a CellValue) -> Option<Self> {
        Some(match value {
            CellValue::Blank => Self::Blank,
            CellValue::Boolean(v) => Self::Boolean(*v),
            CellValue::Number(v) if v.is_finite() => Self::Number(*v),
            CellValue::Text(v) => Self::Text(v),
            CellValue::Date(v) => Self::Date(v),
            CellValue::DateTime(v) => Self::DateTime(v),
            _ => return None,
        })
    }

    pub fn to_cell(self) -> CellValue {
        match self {
            Self::Blank => CellValue::Blank,
            Self::Boolean(v) => CellValue::Boolean(v),
            Self::Number(v) => CellValue::Number(v),
            Self::Text(v) => CellValue::Text(v.to_owned()),
            Self::Date(v) => CellValue::Date(v.clone()),
            Self::DateTime(v) => CellValue::DateTime(v.clone()),
        }
    }

    pub fn format(self, defaults: &WorkbookDefaults) -> Option<&str> {
        match self {
            Self::Date(_) => Some(&defaults.date),
            Self::DateTime(_) => Some(&defaults.datetime),
            Self::Number(_) if defaults.number != "General" => Some(&defaults.number),
            _ => None,
        }
    }
}

#[derive(Clone)]
struct Block {
    bounds: BlockBounds,
    slots: Vec<Slot>,
    numbers: Vec<f64>,
    dates: Vec<DateValue>,
    times: Vec<DateTimeValue>,
    text: String,
    offsets: TextOffsets,
}

// Index physical strings only. Slots keep their original indices even
// when H5 reuses text, or an edit removes one occurrence from the block.
#[derive(Clone)]
enum TextOffsets {
    Fixed {
        count: usize,
        step: usize,
        hint: usize,
    },
    Variable(Vec<u32>),
}

impl TextOffsets {
    fn count(&self) -> usize {
        match self {
            Self::Fixed { count, .. } => *count,
            Self::Variable(offsets) => offsets.len() - 1,
        }
    }

    #[expect(
        clippy::cast_possible_truncation,
        reason = "push_row bounds the arena by MAX_TEXT or one string fitting u32, including every prefix"
    )]
    fn append(&mut self, width: usize, end: usize) {
        match self {
            Self::Fixed { count, step, hint } => {
                if *count == 0 || *step == width {
                    *step = width;
                    *count += 1;
                    return;
                }
                // A width change is possible only inside the bounded arena.
                // Reconstruct the fixed prefix once, never on a read or clear.
                let mut offsets = Vec::with_capacity((*hint).max(*count + 2));
                offsets.extend((0..=*count).map(|i| (i * *step) as u32));
                offsets.push(end as u32);
                *self = Self::Variable(offsets);
            }
            Self::Variable(offsets) => offsets.push(end as u32),
        }
    }
}

impl Block {
    fn new((sheet, row, column): Position, width: usize, previous: Option<&Self>) -> Self {
        let mut block = Self {
            bounds: BlockBounds {
                sheet,
                first_row: row,
                last_row: row,
                first_column: column,
                last_column: column + width - 1,
            },
            slots: Vec::new(),
            numbers: Vec::new(),
            dates: Vec::new(),
            times: Vec::new(),
            text: String::new(),
            offsets: TextOffsets::Fixed {
                count: 0,
                step: 0,
                hint: 0,
            },
        };
        // Full blocks of the same matrix usually have a similar type mix.
        // Use occupied lengths, never propagate slack or a single oversized row.
        if let Some(prev) =
            previous.filter(|b| b.width() == width && b.slots.len() == width * MAX_ROWS)
        {
            block.slots.reserve_exact(prev.slots.len());
            block.numbers.reserve_exact(prev.numbers.len());
            block.dates.reserve_exact(prev.dates.len());
            block.times.reserve_exact(prev.times.len());
            block.text.reserve_exact(prev.text.len());
            if let TextOffsets::Fixed { hint, .. } = &mut block.offsets {
                *hint = prev.offsets.count() + 1;
            }
        }
        block
    }

    fn width(&self) -> usize {
        self.bounds.last_column - self.bounds.first_column + 1
    }

    fn start(&self) -> Position {
        let b = self.bounds;
        (b.sheet, b.first_row, b.first_column)
    }

    fn end(&self) -> Position {
        let b = self.bounds;
        (b.sheet, b.last_row, b.last_column)
    }

    fn text_at(&self, index: usize) -> &str {
        match &self.offsets {
            TextOffsets::Fixed { step, .. } => &self.text[index * step..(index + 1) * step],
            TextOffsets::Variable(offsets) => {
                &self.text[offsets[index] as usize..offsets[index + 1] as usize]
            }
        }
    }

    // Empty strings have no arena entry. Carry the prediction through
    // them so a repeated run can continue across any number of empties.
    fn next_text(&self) -> Option<usize> {
        match self.slots.last()? {
            Slot::Text(id) => {
                let next = usize::from(*id) + 1;
                Some(if next < self.offsets.count() { next } else { 0 })
            }
            Slot::EmptyText(next) => Some(usize::from(*next)),
            _ => None,
        }
    }

    #[expect(
        clippy::cast_possible_truncation,
        reason = "MAX_CELLS bounds indices, push_row checks text lengths against u32::MAX"
    )]
    fn push_text(&mut self, text: &str) -> u16 {
        let count = self.offsets.count();
        if let Some(candidate) = self.next_text().filter(|_| count != 0) {
            if self.text_at(candidate) == text {
                return candidate as u16;
            }
        }
        self.text.push_str(text);
        self.offsets.append(text.len(), self.text.len());
        count as u16
    }

    fn push(&mut self, value: Scalar<'_>) {
        #[expect(
            clippy::cast_possible_truncation,
            reason = "each pool has at most MAX_CELLS slots"
        )]
        fn append<T>(pool: &mut Vec<T>, value: T) -> u16 {
            let index = pool.len() as u16;
            pool.push(value);
            index
        }
        let slot = match value {
            Scalar::Blank => Slot::Blank,
            Scalar::Boolean(v) => Slot::Boolean(v),
            Scalar::Number(v) => Slot::Number(append(&mut self.numbers, v)),
            Scalar::Date(v) => Slot::Date(append(&mut self.dates, v.clone())),
            Scalar::DateTime(v) => Slot::DateTime(append(&mut self.times, v.clone())),
            #[expect(
                clippy::cast_possible_truncation,
                reason = "next_text returns zero or a physical string index below MAX_CELLS"
            )]
            Scalar::Text("") => Slot::EmptyText(self.next_text().unwrap_or(0) as u16),
            Scalar::Text(s) => Slot::Text(self.push_text(s)),
        };
        self.slots.push(slot);
    }

    fn value(&self, slot: Slot) -> Option<Scalar<'_>> {
        Some(match slot {
            Slot::Cleared => return None,
            Slot::Blank => Scalar::Blank,
            Slot::EmptyText(_) => Scalar::Text(""),
            Slot::Boolean(b) => Scalar::Boolean(b),
            Slot::Number(i) => Scalar::Number(self.numbers[i as usize]),
            Slot::Date(i) => Scalar::Date(&self.dates[i as usize]),
            Slot::DateTime(i) => Scalar::DateTime(&self.times[i as usize]),
            Slot::Text(i) => Scalar::Text(self.text_at(usize::from(i))),
        })
    }

    fn cells(&self) -> impl Iterator<Item = (Position, Scalar<'_>)> {
        let (sheet, row, col) = self.start();
        let width = self.width();
        self.slots.iter().enumerate().filter_map(move |(i, slot)| {
            Some((
                (sheet, row + i / width, col + i % width),
                self.value(*slot)?,
            ))
        })
    }
}

/// A snapshot starts private to one matrix. Committed spans are ordered and
/// disjoint even in the gaps between two rows, for binary search and streaming.
#[derive(Clone, Default)]
pub struct Dense {
    blocks: Vec<Arc<Block>>,
}

impl Dense {
    pub fn is_empty(&self) -> bool {
        self.blocks.is_empty()
    }

    pub fn cells(&self) -> impl Iterator<Item = (Position, Scalar<'_>)> {
        self.blocks.iter().flat_map(|b| b.cells())
    }

    pub fn sheet_cells(&self, sheet: usize) -> impl Iterator<Item = (Position, Scalar<'_>)> {
        let start = self.blocks.partition_point(|b| b.bounds.sheet < sheet);
        self.blocks[start..]
            .iter()
            .take_while(move |b| b.bounds.sheet == sheet)
            .flat_map(|b| b.cells())
    }

    /// Physical strings for sizing the SST prefilter. The exact pass
    /// iterates cells, including every reference to a reused string.
    pub fn stored_text_count(&self) -> usize {
        self.blocks.iter().map(|b| b.offsets.count()).sum()
    }

    pub fn get(&self, pos: Position) -> Option<Scalar<'_>> {
        let i = self.blocks.partition_point(|b| b.end() < pos);
        let block = self.blocks.get(i)?;
        let b = block.bounds;
        if !b.contains(pos) {
            return None;
        }
        block.value(block.slots[(pos.1 - b.first_row) * block.width() + pos.2 - b.first_column])
    }

    pub fn clear(&mut self, range: BlockBounds) {
        self.blocks.retain_mut(|block| {
            let b = block.bounds;
            if range.sheet != b.sheet
                || range.last_row < b.first_row
                || b.last_row < range.first_row
                || range.last_column < b.first_column
                || b.last_column < range.first_column
            {
                return true;
            }
            if range.contains(block.start()) && range.contains(block.end()) {
                return false;
            }
            let block = Arc::make_mut(block);
            let width = block.width();
            for row in b.first_row.max(range.first_row)..=b.last_row.min(range.last_row) {
                let offset = (row - b.first_row) * width;
                let start = offset + range.first_column.max(b.first_column) - b.first_column;
                let end = offset + range.last_column.min(b.last_column) - b.first_column;
                block.slots[start..=end].fill(Slot::Cleared);
            }
            true
        });
    }

    pub(crate) fn shift_rows(&mut self, sheet: usize, row: usize, count: usize) {
        for block in &mut self.blocks {
            if block.bounds.sheet == sheet && block.bounds.first_row >= row {
                let b = &mut Arc::make_mut(block).bounds;
                b.first_row += count;
                b.last_row += count;
            }
        }
    }

    pub fn clear_sheet(&mut self, sheet: usize) {
        self.blocks.retain(|b| b.bounds.sheet != sheet);
    }

    fn insert(&mut self, snapshot: Self) -> Result<(), Self> {
        let (Some(first), Some(last)) = (snapshot.blocks.first(), snapshot.blocks.last()) else {
            return Err(snapshot);
        };
        let start = first.start();
        let end = last.end();
        let i = self.blocks.partition_point(|b| b.end() < start);
        if self.blocks.get(i).is_some_and(|b| b.start() <= end) {
            return Err(snapshot);
        }
        self.blocks.splice(i..i, snapshot.blocks);
        Ok(())
    }

    /// Rows wider than the text budget are split horizontally. An oversized
    /// individual string remains intact until normal write-time validation.
    pub fn push_row(&mut self, (sheet, row, col): Position, values: &[CellValue]) -> bool {
        if values.is_empty()
            || values.len() > crate::limits::MAX_COLUMNS
            || values.iter().any(|v| {
                Scalar::from_cell(v).is_none()
                    || matches!(v, CellValue::Text(s) if s.len() > u32::MAX as usize)
            })
        {
            return false;
        }
        let mut start = 0;
        while start < values.len() {
            let mut end = start;
            let mut bytes = 0;
            for value in &values[start..] {
                if let CellValue::Text(s) = value {
                    if end != start && bytes + s.len() > MAX_TEXT {
                        break;
                    }
                    bytes += s.len();
                }
                end += 1;
            }
            let width = end - start;
            let extend = self.blocks.last().is_some_and(|b| {
                b.bounds.last_row + 1 == row
                    && b.bounds.first_column == col + start
                    && b.width() == width
                    && row - b.bounds.first_row < MAX_ROWS
                    && b.slots.len() + width <= MAX_CELLS
                    && b.text.len() + bytes <= MAX_TEXT
                    && start == 0
                    && end == values.len()
            });
            if !extend {
                let block = Block::new(
                    (sheet, row, col + start),
                    width,
                    self.blocks.last().map(Arc::as_ref),
                );
                self.blocks.push(Arc::new(block));
            }
            #[expect(
                clippy::unwrap_used,
                reason = "an existing block was extended or a new one was just pushed"
            )]
            let block = Arc::make_mut(self.blocks.last_mut().unwrap());
            block.bounds.last_row = row;
            for value in &values[start..end] {
                #[expect(
                    clippy::unwrap_used,
                    reason = "all immutable input cells passed the scalar check before mutation"
                )]
                block.push(Scalar::from_cell(value).unwrap());
            }
            start = end;
        }
        true
    }
}

impl WorkbookState {
    pub fn commit_dense(&mut self, bounds: BlockBounds, snapshot: Dense) -> Result<(), Dense> {
        let cells = (bounds.last_row - bounds.first_row + 1)
            * (bounds.last_column - bounds.first_column + 1);
        if !self.tables.is_empty() || cells < 1024 {
            return Err(snapshot);
        }
        self.dense.insert(snapshot)?;
        // Older sparse writes lose their value and cache. Retain the style,
        // with the same date/time alias priority as apply_inferred_format.
        self.values.retain(|&pos, _| !bounds.contains(pos));
        self.formula_caches.retain(|&pos, _| !bounds.contains(pos));
        for (&pos, style) in &mut self.styles {
            if bounds.contains(pos) {
                let code = match self.dense.get(pos) {
                    Some(Scalar::Date(_)) => &self.defaults.date,
                    Some(Scalar::DateTime(_)) => &self.defaults.datetime,
                    _ => continue,
                };
                *style = style_with_number_format(style.clone(), code.clone());
            }
        }
        Ok(())
    }

    pub fn direct_style(&self, pos: Position, default: fn() -> StyleData) -> Option<StyleData> {
        self.styles
            .get(&pos)
            .or_else(|| self.source_styles.get(&pos))
            .cloned()
            .or_else(|| {
                let code = self.dense.get(pos)?.format(&self.defaults)?;
                Some(style_with_number_format(default(), code.to_owned()))
            })
    }

    /// Structural edits and the general XLSX writer require ordinary maps.
    /// A sparse value shadows the slot but keeps its format until cleared.
    pub fn expand_dense(&mut self, default: fn() -> StyleData) {
        self.expand_blocks(default, |_| true);
    }

    /// Only the block cut by an insertion and the row supplying inherited
    /// styles need ordinary cells. Inspect individual live slots near the
    /// sheet limit, since clears may have removed the tail of a block.
    pub fn prepare_dense_insert(
        &mut self,
        sheet: usize,
        row: usize,
        count: usize,
        default: fn() -> StyleData,
    ) {
        self.expand_blocks(default, |b| {
            b.sheet == sheet
                && ((b.first_row <= row && b.last_row >= row.saturating_sub(1))
                    || (b.last_row >= row && b.last_row >= crate::limits::MAX_ROWS - count))
        });
    }

    /// A marker in the sparse layer can move an entire dense suffix. A
    /// brace pair across arena entries can only cause extra expansion.
    pub fn expand_template_sheets(&mut self, default: fn() -> StyleData) {
        if self.dense.is_empty() {
            return;
        }
        let marker = |s: &str| s.contains("{{") || s.contains("}}");
        let mut affected = std::collections::HashSet::new();
        for block in &self.dense.blocks {
            if marker(&block.text) {
                affected.insert(block.bounds.sheet);
            }
        }
        for (&(sheet, _, _), value) in &self.values {
            if matches!(value, CellValue::Text(s) if marker(s)) {
                affected.insert(sheet);
            }
        }
        self.expand_blocks(default, |b| affected.contains(&b.sheet));
    }

    fn expand_blocks(
        &mut self,
        default: fn() -> StyleData,
        selected: impl Fn(BlockBounds) -> bool,
    ) {
        self.dense.blocks.retain(|block| {
            if !selected(block.bounds) {
                return true;
            }
            for (pos, value) in block.cells() {
                self.values.entry(pos).or_insert_with(|| value.to_cell());
                if let Some(code) = value.format(&self.defaults) {
                    self.styles
                        .entry(pos)
                        .or_insert_with(|| style_with_number_format(default(), code.to_owned()));
                }
            }
            false
        });
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn commit_keeps_scalar_slots_and_clear_is_local_to_the_copy() {
        let mut builder = Dense::default();
        for row in 2..302 {
            let cells = [
                CellValue::Text("same".into()),
                CellValue::Number(f64::from(u16::try_from(row).unwrap())),
                CellValue::Blank,
                CellValue::Date(DateValue {
                    year: 2026,
                    month: 8,
                    day: 3,
                }),
            ];
            assert!(builder.push_row((0, row, 3), &cells));
        }
        let bounds = BlockBounds {
            sheet: 0,
            first_row: 2,
            first_column: 3,
            last_row: 301,
            last_column: 6,
        };
        let mut state = WorkbookState::empty(Default::default(), Default::default());
        assert!(state.commit_dense(bounds, builder).is_ok());
        assert!(state.values.is_empty() && state.styles.is_empty());
        assert_eq!(state.dense.blocks.len(), 2);
        let copy = state.clone();
        assert!(Arc::ptr_eq(&copy.dense.blocks[0], &state.dense.blocks[0]));
        state.dense.clear(BlockBounds {
            first_row: 257,
            last_row: 258,
            first_column: 5,
            ..bounds
        });
        for row in [257, 258] {
            assert!(matches!(copy.dense.get((0, row, 5)), Some(Scalar::Blank)));
            assert!(state.dense.get((0, row, 5)).is_none());
            assert!(
                matches!(state.dense.get((0, row, 4)), Some(Scalar::Number(v)) if v == f64::from(u16::try_from(row).unwrap()))
            );
        }
        assert_eq!(state.dense.cells().count(), 1196);
    }

    #[test]
    fn text_runs_reuse_offsets_without_aliasing_later_edits() {
        let mut data = Dense::default();
        for row in 0..300 {
            let terms = if row == 255 {
                ["界", "a", "b"]
            } else {
                ["界", "ab", ""]
            };
            let cells = terms.map(|s| CellValue::Text(s.to_owned()));
            assert!(data.push_row((0, row, 0), &cells));
        }
        // Four non-empty entries in the first block and two in the tail.
        assert_eq!(data.stored_text_count(), 6);
        assert_eq!(data.cells().count(), 900);
        data.clear(BlockBounds {
            sheet: 0,
            first_row: 0,
            last_row: 0,
            first_column: 0,
            last_column: 2,
        });
        assert!(data.get((0, 0, 0)).is_none());
        assert!(matches!(data.get((0, 254, 0)), Some(Scalar::Text("界"))));
        assert!(matches!(data.get((0, 254, 1)), Some(Scalar::Text("ab"))));
        assert!(matches!(data.get((0, 255, 1)), Some(Scalar::Text("a"))));
        assert!(matches!(data.get((0, 256, 2)), Some(Scalar::Text(""))));
    }

    #[test]
    fn empty_text_keeps_run_prediction_without_allocating_offsets() {
        let mut data = Dense::default();
        for row in 0..256 {
            let cells = ["", "", "ab", "", "", "cd", ""].map(|s| CellValue::Text(s.to_owned()));
            assert!(data.push_row((0, row, 0), &cells));
        }
        assert_eq!(data.stored_text_count(), 2);
        for col in [0, 1, 3, 4, 6] {
            assert!(matches!(data.get((0, 255, col)), Some(Scalar::Text(""))));
        }
        assert!(matches!(data.get((0, 255, 2)), Some(Scalar::Text("ab"))));
        assert!(matches!(data.get((0, 255, 5)), Some(Scalar::Text("cd"))));
    }

    #[test]
    fn wide_text_splits_at_cell_boundaries_and_retains_row_order() {
        let mut data = Dense::default();
        for row in 1..=2 {
            let values: Vec<_> = (0..20)
                .map(|i| CellValue::Text(format!("{i}{}", "界".repeat(9000))))
                .collect();
            assert!(data.push_row((2, row, 9), &values));
        }
        assert!(data.blocks.iter().all(|block| block.text.len() <= MAX_TEXT));
        assert_eq!(data.cells().count(), 40);
        for (i, (pos, value)) in data.cells().enumerate() {
            assert_eq!(pos, (2, 1 + i / 20, 9 + i % 20));
            assert!(matches!(value, Scalar::Text(s) if s.starts_with(&(i % 20).to_string())));
            assert!(matches!(data.get(pos), Some(Scalar::Text(s)) if s.len() >= 27001));
        }
    }
}
