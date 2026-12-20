#[derive(Clone)]
pub enum CellValue {
    Text(String),
    Number(f64),
    Boolean(bool),
    Blank,
    Date(DateValue),
    DateTime(DateTimeValue),
    Formula(String),
    Link(LinkData),
    Error(&'static str),
}

#[derive(Clone)]
pub enum CachedValue {
    Text(String),
    Number(f64),
    Boolean(bool),
    Error(&'static str),
}

pub type FormulaCache = Option<CachedValue>;
pub type FormulaCacheRows = Vec<Vec<FormulaCache>>;

#[derive(Clone)]
pub struct LinkData {
    pub url: String,
    pub display_text: Option<String>,
    pub internal: bool,
}

impl LinkData {
    pub fn from_url(url: String, display_text: Option<String>) -> Self {
        Self {
            internal: url.starts_with('#'),
            url,
            display_text,
        }
    }
}

#[derive(Clone)]
pub struct DateValue {
    pub year: i32,
    pub month: u8,
    pub day: u8,
}

#[derive(Clone)]
pub struct DateTimeValue {
    pub date: DateValue,
    pub hour: u8,
    pub minute: u8,
    pub second: u8,
    pub microsecond: u32,
}
