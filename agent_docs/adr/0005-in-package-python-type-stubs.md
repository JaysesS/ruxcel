# Bundled Python type stubs

Ruxcel supports mypy and Pyright by shipping a complete `ruxcel.pyi` and
`py.typed`. The Rust API is authoritative. Update the stubs alongside it
to specify the exact types of supported tabular inputs and enforce exactly one
semantic alias in `Worksheet.write`. This requires neither a Python runtime
facade nor separate TypedCell classes.
