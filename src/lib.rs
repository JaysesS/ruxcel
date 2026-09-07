use std::cell::RefCell;
use std::collections::HashMap;
use std::path::{Path, PathBuf};
use std::rc::Rc;

use calamine::{Data, Reader, Xlsx};
use pyo3::exceptions::{PyRuntimeError, PyTypeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyAny, PyBool, PyBytes, PyDict, PyType};
use rust_xlsxwriter::{Workbook as XlsxWorkbook, XlsxError};

#[pyclass(unsendable)]
struct Workbook {
    state: Rc<RefCell<WorkbookState>>,
}

struct WorkbookState {
    worksheets: Vec<String>,
    values: HashMap<(usize, usize, usize), CellValue>,
}

#[derive(Clone)]
enum CellValue {
    Text(String),
    Number(f64),
    Boolean(bool),
    Blank,
}

#[pyclass(unsendable)]
struct ReadWorkbook {
    state: Rc<RefCell<WorkbookState>>,
}

#[pyclass(unsendable)]
struct Worksheet {
    index: usize,
    state: Rc<RefCell<WorkbookState>>,
}

#[pyclass(unsendable)]
struct Cell {
    value: String,
    number: Option<f64>,
    boolean: Option<bool>,
    kind: &'static str,
}

#[pymethods]
impl Workbook {
    #[classmethod]
    fn new(_: &Bound<'_, PyType>) -> Self {
        Self {
            state: Rc::new(RefCell::new(WorkbookState {
                worksheets: Vec::new(),
                values: HashMap::new(),
            })),
        }
    }

    #[classmethod]
    fn open_read_bytes(_: &Bound<'_, PyType>, bytes: &[u8]) -> PyResult<ReadWorkbook> {
        let mut workbook = Xlsx::new(std::io::Cursor::new(bytes))
            .map_err(|error| PyValueError::new_err(error.to_string()))?;
        Ok(ReadWorkbook {
            state: Rc::new(RefCell::new(WorkbookState::from_xlsx(&mut workbook)?)),
        })
    }

    #[classmethod]
    fn open_read(_: &Bound<'_, PyType>, path: PathBuf) -> PyResult<ReadWorkbook> {
        let file =
            std::fs::File::open(path).map_err(|error| PyValueError::new_err(error.to_string()))?;
        let mut workbook =
            Xlsx::new(file).map_err(|error| PyValueError::new_err(error.to_string()))?;
        Ok(ReadWorkbook {
            state: Rc::new(RefCell::new(WorkbookState::from_xlsx(&mut workbook)?)),
        })
    }

    fn add_worksheet(&mut self, name: String) -> PyResult<Worksheet> {
        let mut state = self.state.borrow_mut();
        validate_worksheet_name(&name, &state.worksheets)?;
        let index = state.worksheets.len();
        state.worksheets.push(name);
        Ok(Worksheet {
            index,
            state: Rc::clone(&self.state),
        })
    }

    fn to_bytes<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py, PyBytes>> {
        let bytes = self
            .build_xlsx()
            .and_then(|mut workbook| workbook.save_to_buffer())
            .map_err(|error| PyRuntimeError::new_err(error.to_string()))?;
        Ok(PyBytes::new(py, &bytes))
    }

    fn save(&self, path: PathBuf) -> PyResult<()> {
        self.save_to_path(&path).map_err(PyRuntimeError::new_err)
    }
}

impl Workbook {
    fn build_xlsx(&self) -> Result<XlsxWorkbook, XlsxError> {
        let state = self.state.borrow();
        let mut workbook = XlsxWorkbook::new();

        for (index, name) in state.worksheets.iter().enumerate() {
            let worksheet = workbook.add_worksheet();
            worksheet.set_name(name)?;
            for (&(worksheet_index, row, column), value) in &state.values {
                if worksheet_index == index {
                    match value {
                        CellValue::Text(value) => {
                            worksheet.write_string(row as u32, column as u16, value)?;
                        }
                        CellValue::Number(value) => {
                            worksheet.write_number(row as u32, column as u16, *value)?;
                        }
                        CellValue::Boolean(value) => {
                            worksheet.write_boolean(row as u32, column as u16, *value)?;
                        }
                        CellValue::Blank => {}
                    }
                }
            }
        }

        Ok(workbook)
    }

    fn save_to_path(&self, path: &Path) -> Result<(), String> {
        let temporary_path = path.with_extension(format!(
            "{}.tmp",
            path.extension()
                .and_then(|extension| extension.to_str())
                .unwrap_or_default()
        ));
        let mut workbook = self.build_xlsx().map_err(|error| error.to_string())?;

        if let Err(error) = workbook.save(&temporary_path) {
            let _ = std::fs::remove_file(&temporary_path);
            return Err(error.to_string());
        }

        std::fs::rename(&temporary_path, path).map_err(|error| {
            let _ = std::fs::remove_file(&temporary_path);
            error.to_string()
        })
    }
}

impl WorkbookState {
    fn from_xlsx<R: std::io::Read + std::io::Seek>(workbook: &mut Xlsx<R>) -> PyResult<Self> {
        let worksheets = workbook.sheet_names().to_vec();
        let mut values = HashMap::new();

        for (worksheet, name) in worksheets.iter().enumerate() {
            let range = workbook
                .worksheet_range(name)
                .map_err(|error| PyValueError::new_err(error.to_string()))?;
            let Some((start_row, start_column)) = range.start() else {
                continue;
            };

            for (row, cells) in range.rows().enumerate() {
                for (column, cell) in cells.iter().enumerate() {
                    let value = match cell {
                        Data::String(value) => Some(CellValue::Text(value.clone())),
                        Data::Int(value) => Some(CellValue::Number(*value as f64)),
                        Data::Float(value) => Some(CellValue::Number(*value)),
                        Data::Bool(value) => Some(CellValue::Boolean(*value)),
                        _ => None,
                    };
                    if let Some(value) = value {
                        values.insert(
                            (
                                worksheet,
                                start_row as usize + row,
                                start_column as usize + column,
                            ),
                            value,
                        );
                    }
                }
            }
        }

        Ok(Self { worksheets, values })
    }
}

#[pymethods]
impl ReadWorkbook {
    fn worksheet(&self, name: String) -> PyResult<Worksheet> {
        let index = self
            .state
            .borrow()
            .worksheets
            .iter()
            .position(|worksheet| worksheet == &name)
            .ok_or_else(|| {
                PyValueError::new_err(format!("worksheet: worksheet not found: {name}"))
            })?;

        Ok(Worksheet {
            index,
            state: Rc::clone(&self.state),
        })
    }
}

#[pymethods]
impl Worksheet {
    #[getter]
    fn name(&self) -> String {
        self.state.borrow().worksheets[self.index].clone()
    }

    fn cell(&self, address: String) -> PyResult<Cell> {
        let (row, column) = cell_position(&address)?;
        let value = self
            .state
            .borrow()
            .values
            .get(&(self.index, row, column))
            .cloned();
        Ok(match value {
            Some(CellValue::Text(value)) => Cell {
                value,
                number: None,
                boolean: None,
                kind: "TEXT",
            },
            Some(CellValue::Number(number)) => Cell {
                value: number.to_string(),
                number: Some(number),
                boolean: None,
                kind: "NUMBER",
            },
            Some(CellValue::Boolean(boolean)) => Cell {
                value: boolean.to_string().to_uppercase(),
                number: None,
                boolean: Some(boolean),
                kind: "BOOLEAN",
            },
            Some(CellValue::Blank) => Cell {
                value: String::new(),
                number: None,
                boolean: None,
                kind: "EMPTY",
            },
            None => Cell {
                value: String::new(),
                number: None,
                boolean: None,
                kind: "EMPTY",
            },
        })
    }

    #[pyo3(signature = (address, **aliases))]
    fn write(&self, address: String, aliases: Option<&Bound<'_, PyDict>>) -> PyResult<()> {
        let (row, column) = cell_position(&address)?;
        let Some(aliases) = aliases else {
            return Err(PyTypeError::new_err(
                "write: exactly one semantic alias is required",
            ));
        };
        if aliases.len() != 1 {
            return Err(PyTypeError::new_err(
                "write: exactly one semantic alias is required",
            ));
        }
        let (alias, value) = aliases.iter().next().unwrap();
        let alias = alias.extract::<String>()?;
        let value = match alias.as_str() {
            "text" if value.is_none() => CellValue::Blank,
            "text" => CellValue::Text(value.extract::<String>()?),
            "number" if value.is_none() => CellValue::Blank,
            "number" => CellValue::Number(number_from_python(&value)?),
            "boolean" if value.is_none() => CellValue::Blank,
            "boolean" => CellValue::Boolean(value.extract::<bool>()?),
            "blank" if value.extract::<bool>()? => CellValue::Blank,
            "blank" => return Err(PyTypeError::new_err("write: blank must be True")),
            _ => return Err(PyTypeError::new_err("write: unknown semantic alias")),
        };
        self.state
            .borrow_mut()
            .values
            .insert((self.index, row, column), value);
        Ok(())
    }
}

fn number_from_python(value: &Bound<'_, PyAny>) -> PyResult<f64> {
    if value.is_instance_of::<PyBool>() {
        return Err(PyTypeError::new_err("write: number must not be bool"));
    }
    let number = value.extract::<f64>()?;
    let digits = value
        .str()?
        .to_str()?
        .split(['e', 'E'])
        .next()
        .unwrap()
        .chars()
        .filter(char::is_ascii_digit)
        .collect::<String>();
    let significant_digits = digits.trim_start_matches('0').trim_end_matches('0').len();

    if !number.is_finite() || significant_digits > 15 {
        return Err(PyValueError::new_err(
            "write: number must be finite with at most 15 significant digits",
        ));
    }
    Ok(number)
}

#[pymethods]
impl Cell {
    #[getter]
    fn value(&self) -> String {
        self.value.clone()
    }

    #[getter]
    fn get_type(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        Ok(PyModule::import(py, "ruxcel")?
            .getattr("CellType")?
            .getattr(self.kind)?
            .unbind())
    }

    #[getter]
    fn number(&self) -> PyResult<f64> {
        self.number
            .ok_or_else(|| PyTypeError::new_err("cell.number: cell is not NUMBER"))
    }

    #[getter]
    fn boolean(&self) -> PyResult<bool> {
        self.boolean
            .ok_or_else(|| PyTypeError::new_err("cell.boolean: cell is not BOOLEAN"))
    }
}

fn validate_worksheet_name(name: &str, worksheets: &[String]) -> PyResult<()> {
    if name.is_empty()
        || name.chars().count() > 31
        || name.contains([':', '\\', '/', '?', '*', '[', ']'])
        || worksheets
            .iter()
            .any(|worksheet| worksheet.eq_ignore_ascii_case(name))
    {
        return Err(PyValueError::new_err(
            "add_worksheet: invalid worksheet name",
        ));
    }

    Ok(())
}

fn cell_position(address: &str) -> PyResult<(usize, usize)> {
    let split = address
        .find(|character: char| character.is_ascii_digit())
        .unwrap_or(0);
    let (column, row) = address.split_at(split);
    let valid_column = !column.is_empty()
        && column.len() <= 3
        && column
            .bytes()
            .all(|character| character.is_ascii_uppercase());
    let column_number = valid_column.then(|| {
        column.bytes().fold(0_usize, |number, character| {
            number * 26 + usize::from(character - b'A' + 1)
        })
    });
    let valid = valid_column
        && !row.is_empty()
        && row.bytes().all(|character| character.is_ascii_digit())
        && row
            .parse::<u32>()
            .is_ok_and(|number| (1..=1_048_576).contains(&number))
        && column_number.is_some_and(|number| number <= 16_384);

    if valid {
        Ok((
            row.parse::<usize>().unwrap() - 1,
            column_number.unwrap() - 1,
        ))
    } else {
        Err(PyValueError::new_err(format!(
            "cell: invalid address: {address}"
        )))
    }
}

#[cfg(test)]
mod tests {
    use std::cell::RefCell;
    use std::collections::HashMap;
    use std::io::Cursor;
    use std::rc::Rc;

    use calamine::{Reader, Xlsx};
    use rust_xlsxwriter::Workbook as XlsxWorkbook;

    use super::{CellValue, Workbook, WorkbookState};

    #[test]
    fn serializes_named_worksheet() {
        let workbook = Workbook {
            state: Rc::new(RefCell::new(WorkbookState {
                worksheets: vec!["Report".to_owned()],
                values: HashMap::new(),
            })),
        };

        let bytes = workbook.build_xlsx().unwrap().save_to_buffer().unwrap();
        let reader = Xlsx::new(Cursor::new(bytes)).unwrap();

        assert_eq!(reader.sheet_names(), ["Report"]);
    }

    #[test]
    fn saves_named_worksheet() {
        let workbook = Workbook {
            state: Rc::new(RefCell::new(WorkbookState {
                worksheets: vec!["Report".to_owned()],
                values: HashMap::new(),
            })),
        };
        let path = std::env::temp_dir().join(format!("ruxcel-save-{}.xlsx", std::process::id()));

        workbook.save_to_path(&path).unwrap();
        let reader = Xlsx::new(std::fs::File::open(&path).unwrap()).unwrap();

        assert_eq!(reader.sheet_names(), ["Report"]);
        std::fs::remove_file(path).unwrap();
    }

    #[test]
    fn preserves_target_when_serialization_fails() {
        let workbook = Workbook {
            state: Rc::new(RefCell::new(WorkbookState {
                worksheets: vec!["Report".to_owned(), "REPORT".to_owned()],
                values: HashMap::new(),
            })),
        };
        let path =
            std::env::temp_dir().join(format!("ruxcel-save-error-{}.xlsx", std::process::id()));
        std::fs::write(&path, b"existing workbook").unwrap();

        assert!(workbook.save_to_path(&path).is_err());
        assert_eq!(std::fs::read(&path).unwrap(), b"existing workbook");

        std::fs::remove_file(path).unwrap();
    }

    #[test]
    fn reads_text_cell() {
        let mut workbook = XlsxWorkbook::new();
        workbook
            .add_worksheet()
            .set_name("Report")
            .unwrap()
            .write_string(0, 0, "Hello")
            .unwrap();
        let bytes = workbook.save_to_buffer().unwrap();
        let mut reader = Xlsx::new(Cursor::new(bytes)).unwrap();

        let state = WorkbookState::from_xlsx(&mut reader).unwrap();

        assert!(matches!(
            state.values.get(&(0, 0, 0)),
            Some(CellValue::Text(value)) if value == "Hello"
        ));
    }
}

#[pymodule]
fn ruxcel(py: Python<'_>, module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add("__version__", env!("CARGO_PKG_VERSION"))?;
    module.add_class::<ReadWorkbook>()?;
    module.add_class::<Workbook>()?;
    module.add_class::<Worksheet>()?;
    module.add_class::<Cell>()?;
    module.add(
        "CellType",
        PyModule::import(py, "enum")?
            .getattr("Enum")?
            .call1(("CellType", "EMPTY TEXT NUMBER BOOLEAN"))?,
    )
}
