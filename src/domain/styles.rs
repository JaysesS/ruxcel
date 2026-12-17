#[derive(Clone, Debug, PartialEq)]
pub struct StyleData {
    pub number_format: String,
    pub font: FontData,
    pub fill: FillData,
    pub border: BorderData,
    pub alignment: AlignmentData,
    pub source: SourceStyle,
}

// A patch retains these properties. A detached public Style has none of them.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct SourceStyle {
    pub base_style: usize,
    pub quote_prefix: Option<bool>,
    pub pivot_button: Option<bool>,
    pub apply_protection: Option<bool>,
    pub protection: Option<Protection>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Protection {
    pub locked: Option<bool>,
    pub hidden: Option<bool>,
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

#[derive(Clone, Debug, PartialEq)]
pub struct BorderSideData {
    pub style: Option<String>,
    pub color: Option<String>,
    pub source_color: Option<SourceColor>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct BorderData {
    pub left: BorderSideData,
    pub right: BorderSideData,
    pub top: BorderSideData,
    pub bottom: BorderSideData,
    pub diagonal: BorderSideData,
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
