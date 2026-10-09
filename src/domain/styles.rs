#[derive(Clone, Debug, PartialEq)]
pub struct StyleData {
    pub number_format: String,
    pub font: FontData,
    pub fill: FillData,
    pub border: BorderData,
    pub alignment: AlignmentData,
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
    pub source_color: Option<String>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct FillData {
    pub pattern: Option<String>,
    pub color: Option<String>,
    pub source_color: Option<String>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct BorderSideData {
    pub style: Option<String>,
    pub color: Option<String>,
    pub source_color: Option<String>,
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
