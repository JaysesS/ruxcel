#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum NumberFormatOrigin {
    Automatic,
    Table,
    // A direct format patch or a nonzero source numFmtId read as General.
    Explicit,
}

#[derive(Clone, Debug)]
pub struct StyleData {
    pub number_format: String,
    pub number_format_origin: NumberFormatOrigin,
    pub font: FontData,
    pub fill: FillData,
    pub border: std::sync::Arc<BorderData>,
    pub alignment: AlignmentData,
    pub source: Option<SourceStyle>,
}

impl StyleData {
    pub fn has_explicit_number_format(&self) -> bool {
        self.number_format != "General" || self.number_format_origin == NumberFormatOrigin::Explicit
    }
}

// The format origin guides typed template replacements, but does not change the
// formatting itself. An explicit General can still equal the default Style.
impl PartialEq for StyleData {
    fn eq(&self, other: &Self) -> bool {
        self.number_format == other.number_format
            && self.font == other.font
            && self.fill == other.fill
            && self.border == other.border
            && self.alignment == other.alignment
            && self.source == other.source
    }
}

// Patches keep the original style and mark only the groups they override.
// A detached public Style carries no source.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct SourceStyle {
    pub id: usize,
    pub number_format_changed: bool,
    pub font_changed: bool,
    pub fill_changed: bool,
    pub border_changed: bool,
    pub alignment_changed: bool,
    pub alignment_reset: bool,
}

#[derive(Clone, Debug, PartialEq)]
pub struct SourceColor {
    pub value: ColorValue,
    pub tint: Option<f64>,
}

#[derive(Clone, Debug, PartialEq)]
pub enum ColorValue {
    Rgb(String),
    Theme(usize),
    Indexed(usize),
}

#[derive(Clone, Debug, PartialEq)]
pub struct FontData {
    pub name: String,
    pub size: f64,
    pub bold: bool,
    pub italic: bool,
    pub underline: Option<String>,
    pub strike: bool,
    pub color: Option<String>,
    pub source_color: Option<SourceColor>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct FillData {
    pub pattern: Option<String>,
    pub color: Option<String>,
    pub source_color: Option<SourceColor>,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct BorderSideData {
    pub style: Option<String>,
    pub color: Option<String>,
    pub source_color: Option<SourceColor>,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct BorderData {
    pub left: BorderSideData,
    pub right: BorderSideData,
    pub top: BorderSideData,
    pub bottom: BorderSideData,
    pub diagonal: BorderSideData,
}

// All unmodified borders can share their five sides, including inferred date styles.
pub fn default_border() -> std::sync::Arc<BorderData> {
    use std::sync::{Arc, LazyLock};
    static EMPTY: LazyLock<Arc<BorderData>> = LazyLock::new(Arc::default);
    Arc::clone(&EMPTY)
}

#[derive(Clone, Debug, PartialEq)]
pub struct AlignmentData {
    pub horizontal: Option<String>,
    pub vertical: Option<String>,
    pub wrap: bool,
    pub shrink: bool,
    pub indent: u32,
    pub rotation: i16,
}
