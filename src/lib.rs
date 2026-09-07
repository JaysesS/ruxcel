use std::cell::RefCell;
use std::rc::Rc;

use pyo3::exceptions::{PyRuntimeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::{PyBytes, PyType};
use rust_xlsxwriter::{Workbook as XlsxWorkbook, XlsxError};

#[pyclass(unsendable)]
struct Workbook {
    state: Rc<RefCell<WorkbookState>>,
}

struct WorkbookState {
    worksheets: Vec<String>,
}

#[pyclass(unsendable)]
struct Worksheet {
    index: usize,
    state: Rc<RefCell<WorkbookState>>,
}

#[pymethods]
impl Workbook {
    #[classmethod]
    fn new(_: &Bound<'_, PyType>) -> Self {
        Self {
            state: Rc::new(RefCell::new(WorkbookState {
                worksheets: Vec::new(),
            })),
        }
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
            .serialize()
            .map_err(|error| PyRuntimeError::new_err(error.to_string()))?;
        Ok(PyBytes::new(py, &bytes))
    }
}

impl Workbook {
    fn serialize(&self) -> Result<Vec<u8>, XlsxError> {
        let state = self.state.borrow();
        let mut workbook = XlsxWorkbook::new();

        for name in &state.worksheets {
            workbook.add_worksheet().set_name(name)?;
        }

        workbook.save_to_buffer()
    }
}

#[pymethods]
impl Worksheet {
    #[getter]
    fn name(&self) -> String {
        self.state.borrow().worksheets[self.index].clone()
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

#[cfg(test)]
mod tests {
    use std::cell::RefCell;
    use std::io::Cursor;
    use std::rc::Rc;

    use calamine::{Reader, Xlsx};

    use super::{Workbook, WorkbookState};

    #[test]
    fn serializes_named_worksheet() {
        let workbook = Workbook {
            state: Rc::new(RefCell::new(WorkbookState {
                worksheets: vec!["Report".to_owned()],
            })),
        };

        let bytes = workbook.serialize().unwrap();
        let reader = Xlsx::new(Cursor::new(bytes)).unwrap();

        assert_eq!(reader.sheet_names(), ["Report"]);
    }
}

#[pymodule]
fn ruxcel(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add("__version__", env!("CARGO_PKG_VERSION"))?;
    module.add_class::<Workbook>()?;
    module.add_class::<Worksheet>()
}
