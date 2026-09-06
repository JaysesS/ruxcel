use pyo3::prelude::*;
use pyo3::types::PyType;

#[pyclass]
struct Workbook;

#[pymethods]
impl Workbook {
    #[classmethod]
    fn new(_: &Bound<'_, PyType>) -> Self {
        Self
    }
}

#[pymodule]
fn ruxcel(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add("__version__", env!("CARGO_PKG_VERSION"))?;
    module.add_class::<Workbook>()
}
