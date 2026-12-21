# Independent Workbook IR before 0.1.0

Before the first production release, separate the Workbook IR and domain logic
from PyO3, file I/O and specific XLSX reader and writer backends. Completing
this internal refactoring before 0.1.0 preserves the architectural boundary
and makes it independently testable without changing user-facing features.
