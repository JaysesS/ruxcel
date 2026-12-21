# Ruxcel comparative benchmarks

Status: ready-for-human

As of December 20, 2026, [B14 and the protocol review](https://github.com/JaysesS/ruxcel/blob/02fa74f90d4ce529e37455c385bf244aa73a778d/benchmarks/results/pre001.md)
are complete. B11 (I8) remains and requires a separate request from the owner.

## Problem Statement

Users choose a Python library for a specific XLSX task. Timing writes without
saving, comparing materialized rows with an iterator or using different sets
of types cannot answer that question. Ruxcel developers also need reproducible
measurements before and after changes to their own code.

## Solution

Provide a catalog of scenarios and separate benchmarks pairing Ruxcel with
each Python library. Each pair can be rerun in its own environment. Document
measurement conditions and correctness checks for every result. Keep internal
baselines separate. After measurement, decide whether to optimize each
affected Ruxcel code path.

## User Stories

1. As a user, I want all comparisons with one library in one folder so I can quickly choose a scenario.
2. As a reader, I want the root catalog to describe the task, input, output and timing boundaries so I can interpret the numbers without reading the runner.
3. As a developer, I want both public API calls in one file so I can verify that they do equivalent work.
4. As a developer, I want to install dependencies for just one pair so I can reproduce it independently.
5. As a maintainer, I want to use the same release wheel throughout so build differences do not affect conclusions.
6. As a report author, I want to know the time from a prepared matrix to XLSX bytes so I can estimate the full cost of exporting.
7. As an analyst, I want separate results for numbers, two text profiles and mixed data so I can assess the effect of data composition.
8. As a user, I want to see both sizes so I can tell how costs change as the sheet grows.
9. As a user, I want to distinguish Blank from empty text and dates from numbers so a fast export cannot mask data loss.
10. As a reviewer, I want to check each participant's settings and mode selection so I can rule out an obviously slow option.
11. As an operator, I want process time and memory limits so I can control runs on large workbooks.
12. As a reader, I want raw measurements, variability, peak RSS and XLSX size so I can assess the cost of a speedup.
13. As a reader, I want to see unsupported cases and failures so I do not mistake an incomplete comparison for a win.
14. As a maintainer, I want to run one pair or the entire stage so I can repeat only the checks I need.
15. As a developer, I want to distinguish slow materialization from writing and compression so I can choose a testable hypothesis.
16. As a streaming user, I want to see time to the first available row and the cost of a full read so I can assess both usage patterns.
17. As a developer, I want to compare my revisions under identical conditions so I can establish the effect of a change.
18. As the owner, I want the outcome for each measured code path so I can see what got faster and where the code stayed unchanged.

## Implementation Decisions

- The first stage must support internal optimization, regression checks
  and public comparisons with other libraries. Public conclusions
  require reproducible methods, raw measurements and correctness checks.
- The first scenario is bulk writing a new XLSX.
- The input is a prepared Python matrix (`list[list[...]]`).
- The output is the final XLSX `bytes`.
- Use 10 000 × 20 and 100 000 × 20 cells on one Worksheet plus a small
  control fixture to check correctness.
- Use four separate profiles covering numbers, repeated text, unique text
  and mixed types. This gives eight combinations of profile and size per
  participant and mode before repetitions.
- Under <a id="p3"></a>**P3**, use the [W1 generator](../../../benchmarks/README.md#w1-bulk-writing).
  The repeated dictionary contains 256 strings. Strings in repeated and
  unique are 15 characters long with the prefix `item-`. Only in mixed,
  use `uniq-` for unique values to prevent collisions with repeated ones.
  Distinguish Blank in S from empty TEXT in T. If a value, type or position
  is lost, exclude that combination from speed comparisons.
- As the owner proposed on 2026-12-18, use the [local W1 input cache](../../../benchmarks/README.md#local-input-cache)
  after initial generation. Load the verified matrix before timing in every
  process and include preparation in peak RSS. Measure any preparation time
  savings separately. Under <a id="p31"></a>**P3.1**, keep one verified
  original XLSX per dataset locally. Check the version, parameters, SHA-256
  and available space before use. Save edits to a copy. Record the impact
  of OS file cache warming on reads from a path.
- The first stage covers cell values, types and positions, including required
  date formats. Excel Tables, formulas and decorative formatting belong in
  additional scenarios.
- The initial set covers only free libraries that run without an Excel
  installation. The owner selected only openpyxl and XlsxWriter for write
  comparisons. python-calamine and fastexcel remain candidates for future
  read scenarios.
- The feature overlap matrix covers the full target contract in the Excel
  Engine specification. Maintain a separate `Ruxcel ↔ other library` table
  for each of the four candidates. Initial entries reflect documentation.
  Record whether a shared benchmark is possible separately from feature support.
- Compare each library in its most optimized configuration. The main report
  need not compare default and optimized modes separately. Specify the chosen
  APIs and settings. Minimize total time to correct XLSX bytes and report
  peak memory and output size separately.
- Linux is the only benchmark platform.
- Libraries may use internal temporary files. Include that I/O in write
  time and disclose it in the report. Returning bytes does not require the
  entire operation to run in memory.
- For each library, profile and size, run one warm-up excluded from statistics
  and five measured runs. Run sequentially, each in a separate process.
  Report the median, spread and raw results.
- Under <a id="p2"></a>**P2**, measure Ruxcel afresh in each pair's environment
  and alternate participant order. If all combinations qualify, the two
  pairs require 32 warm-ups and 160 measured runs in separate processes.
  Count controls and mode selection separately.
- Under <a id="p4"></a>**P4**, choose each participant's mode by total time
  among correct pilots for each profile and size independently. Fix the
  settings before the main series and disclose them in the report.
- Under <a id="p6"></a>**P6**, compare W1 speed only when both sides have
  five successful measurements. Independently validate each participant's
  entire XLSX outside the timed interval. Also reopen the Ruxcel result
  through its public API. Explain incomplete series and create a separate
  series for any rerun. See the [protocol](../../../benchmarks/README.md#running-a-series).
- Run the first stage manually with one reproducible command on Linux.
  Automated CI runs are outside the first stage.
- Give each comparison library its own folder with venv dependencies and
  one file per paired scenario. Document all cases and procedures in the
  benchmark root. Use the same methods and data across pairs.
- Under <a id="p1"></a>**P1**, use `benchmarks/run.py` to run a single pair
  or all pairs. Share the generator and validator in `common/`. Each pair
  file shows both public API calls. Keep internal scenarios in `internal/`,
  moving I6 and I7 there and updating their commands.
- The owner approved deterministic generation, semantic checks, a separate
  internal scenario comparing 1 000 scalar writes against column and matrix
  writes, and limits of 10 minutes and 16 GiB peak RSS per process. Exclude
  runs over these limits from rankings.
- <a id="p5"></a>**P5.** Measure required I1 and I2 and optional I3 after
  automated acceptance and insertion checks. The owner allows manual Excel
  verification to follow later. Rerun affected measurements after fixes.
  Paired W1 series require functional acceptance. Comparisons and optional
  optimizations do not block release.
- Under <a id="s1"></a>**S1**, store [JSONL, the environment manifest and
  the summary](../../../benchmarks/README.md#storing-results) in Git by
  series ID. Reproduce the summary from the raw rows. Keep caches, XLSX
  files, venvs and temporary files local.
- Under <a id="m1"></a>**M1**, use three 10 000 × 20 sheets for
  [I5](../../../benchmarks/README.md#i5-multi-sheet-workbook) and a separate
  stress test with 100 000 × 20 per sheet. Compare opening for reading and
  editing, saving unchanged and saving after replacing one cell on the
  second sheet. Check links, merges and row and column dimensions on all sheets.
- Under <a id="m11"></a>**M1.1**, [I8](issues/11-large-xlsx-4gb.md) is a
  one-time local study at 4 GB, above 4 GiB and at 8 GB. At each size, run
  each operation once. Test regular reads, batch reads, creation with a save
  to a path, output to bytes and editing followed by a save.
  Exclude I8 from the regular suite,
  the full run, warm-ups, repeat series and comparative rankings. For each
  operation, record file size, uncompressed size, time, peak memory and actual
  outcome. Release conditions remain unchanged.
- Under <a id="m12"></a>**M1.2**, set separate time and RAM limits for I8
  alone based on machine resources and smaller control inputs. Reserve
  memory and disk space. Report resource shortages separately from Ruxcel
  limitations. Regular series limits remain unchanged.
- Under <a id="m13"></a>**M1.3**, run I8 on the final revision at the very
  end and only upon a separate request from the owner. Until then, do not
  prepare extreme inputs or run I8. Complete comparisons and optimizations
  independently of I8.

## Testing Decisions

- Check all operations through the installed package's public Python API.
  For writes, take both operations through final bytes, compare results
  with an independent data specification and check ZIP/XML structure.
  For reads, consume results to the defined boundary. Keep checks independent
  of the internal IR structure.
- Reuse the existing installed-package e2e tests for round trips, package
  relationships and Style, Formula, Table, Pivot and Template fixtures.
  Define an observable comparison criterion for each required property.
- The small control must reject a lost type, shifted coordinate or missing
  part. Use deliberately different outputs to verify that the validator
  distinguishes these errors and accepts equivalent ZIP variants.
- Use a short series to check process isolation, warm-up exclusion, timing
  through save/close, failure handling and summary regeneration from raw data.
  A full run requires a dedicated environment and accepted code.
- Test cache creation and reuse, parameter and version changes, recovery
  from corruption and matching values and types against the generator.
  Verify input hashes and independent measurements within each pair.

## Out of Scope

The first stage excludes CI, automatic release gates based on performance,
overall rankings across unrelated operations, paid libraries and installed
Excel. Do not add Excel Engine features solely to win a comparison. Further
groups in the matrix require their own shared contracts.

## Further Notes

The [catalog and protocol](../../../benchmarks/README.md) list scenarios and commands.
The [map](map.md) tracks remaining work. The reference matrix below describes
the scope of comparisons when candidate libraries were selected.

### Why eight combinations

The original Q5b discussion chose numbers as the baseline and mixed to
exercise numbers, text, bool, dates, datetime and None together. Repeated
and unique strings of equal length reveal sensitivity to the number of
distinct strings. Compare time, peak RSS and size for shared strings and
inline strings when modes use them. Do not infer speed from mode names.
The excluded warm-up prepares the environment and file cache. A new Python
process starts without state from the previous process.

### Project constraints

- Comparisons focus on XLSX and the public Python API. Creating a new
  Workbook and best-effort editing of an opened Workbook use different save paths.
- Formula contains an expression and an optional cached value. Formula
  evaluation is out of scope. A cached value does not prove correct recalculation.
- Check correctness through the public API, a bytes round trip and independent
  ZIP/XML validation. The desktop Excel checklist remains part of release acceptance.
- Check Pivot table and sortState preservation within the agreed contract.
  There is no guarantee of full preservation of arbitrary OOXML.
- Compare Rust optimizations in release builds with a recorded environment,
  repeated measurements and equivalent results.
- Streaming already requires peak memory and first-row latency measurements.
  WriteBlock/materialization requires time and peak memory baselines.
  Numeric thresholds await reproducible measurements.

See [Excel Engine — Testing Decisions and Implementation Requirements](../excel-engine/spec.md#testing-decisions),
the [glossary](../../CONTEXT.md), [ADR-0001](../../adr/0001-full-excel-engine-in-first-release.md),
[ADR-0002](../../adr/0002-patch-opened-xlsx-packages.md).

## Candidate libraries

This list draws on official documentation and makes no performance claims.
Compatibility of specific versions with the selected environment remains unverified.

| Library | Capabilities and role in comparisons | Proposed coverage |
| --- | --- | --- |
| [openpyxl](https://openpyxl.readthedocs.io/en/stable/index.html) | Reads and writes XLSX files and edits existing workbooks. A baseline for the Workbook API. Test object preservation separately. | Writing in stage one, reading and editing later |
| [XlsxWriter](https://xlsxwriter.readthedocs.io/) | Creates XLSX files with values, formulas and formatting. [Cannot read or edit existing workbooks](https://xlsxwriter.readthedocs.io/faq.html). | Writing in the initial set |
| [python-calamine](https://github.com/dimastbk/python-calamine) | Python bindings for Rust calamine. Reads Excel files and returns data to Python. | Future value reading scenario |
| [fastexcel](https://github.com/ToucanToco/fastexcel) | A calamine reader with Arrow-compatible interchange and pandas/Polars integrations. | Future tabular reading with equivalent output |
| [pandas](https://pandas.pydata.org/docs/user_guide/io.html#excel-files) | Reads and exports DataFrames via external Excel engines. | Separate end-to-end DataFrame comparison with a specified engine |
| [Polars](https://docs.pola.rs/api/python/stable/reference/api/polars.read_excel.html) | Reads into DataFrames. The calamine engine uses fastexcel. | Separate DataFrame scenario with a specified engine |
| [xlrd](https://xlrd.readthedocs.io/en/latest/), [pyxlsb](https://github.com/willtrnr/pyxlsb) | Read XLS and XLSB respectively. | Outside the proposed XLSX suite |
| [xlwings](https://docs.xlwings.org/en/stable/installation.html) | Open Source automates installed Excel on Windows/macOS. PRO Reader can read without Excel, including on Linux. | Excluded from the initial set under Q3 |
| [Aspose.Cells for Python via .NET](https://products.aspose.com/cells/python-net/) | Commercial library for processing Excel files without an Excel installation. | Excluded from the initial set under Q3 |

The project already uses calamine as its reader backend. Comparing Ruxcel
with python-calamine or fastexcel may reveal the cost of data representation,
metadata and the Python API on top of a shared family of readers. This is
an architectural hypothesis that measurements have yet to confirm.

## Feature overlap matrix

The matrix maps potential benchmarks without ranking libraries.
Rows group features from the [Excel Engine](../excel-engine/spec.md).
Each library column reflects its public documentation. Specific pinned
versions still need verification. `Yes` means a direct API exists.
`Yes, manually` requires application code on top of that API.
`Yes, with limitations` means documented API restrictions matter for
the case. `Partial` covers only part of the case. `No` indicates that
the necessary read or write path is missing. The outcome column describes
which shared benchmarks are possible. For Ruxcel, the matrix describes
the specification's target contract regardless of implementation status.

### Ruxcel ↔ openpyxl

[W1 writing with openpyxl 3.1.5](https://github.com/JaysesS/ruxcel/blob/b10777dd4d07eee1bf7d1063a92d3e37c50a7b06/benchmarks/results/w1-openpyxl-main-v1/summary.md)
is verified. All eight combinations were tested with Ruxcel 0.1.0, with five
measurements per participant. Other overlaps below require separate checks.

See the [openpyxl documentation](https://openpyxl.readthedocs.io/en/stable/), including
[optimised modes](https://openpyxl.readthedocs.io/en/stable/optimized.html),
[tables](https://openpyxl.readthedocs.io/en/stable/worksheet_tables.html) and
[row insertion](https://openpyxl.readthedocs.io/en/stable/editing_worksheets.html).

| Feature | Shared benchmark case | openpyxl | Outcome |
| --- | --- | --- | --- |
| New workbook and I/O | Create a workbook, save and open XLSX via bytes or a path. | Yes | Compare time, memory and correctness of the final XLSX. |
| Cell values | Write and read text, number, bool, date/datetime, formula, link and error. | Yes | Compare values and Excel types in the final XLSX. |
| Editing an opened workbook | Open XLSX, edit cells and save. | Yes | Compare changes and a specified set of preserved objects. Exclude Ruxcel warnings. |
| Styles and layout | Write styles, formats, dimensions and freeze panes. | Yes | Compare formatting after a round trip, independently of the internal style model. |
| Merge, clear and ranges | Merge, clear and fill ranges. | Yes | Writing and merging can be compared. Limit clear semantics to a specific fixture. |
| Tabular adapters | Accept NumPy, Arrow, pandas or Polars. | Yes, manually | Convert the data to rows manually in openpyxl. Exclude the direct adapter case from overall rankings. |
| Streaming | Read a sheet sequentially with bounded memory. | Yes | A separate case is needed because an openpyxl iterator differs from a Ruxcel RowBatch. |
| Row insertion and formulas | Insert rows into a sheet with formulas and Tables. | Yes, manually | In openpyxl, manually update formulas and Table references after insertion. |
| Excel Tables | Create and read an Excel Table. | Yes | A basic comparison is possible. Check totals, sorting and dependencies separately. |
| Pivot tables | Open a workbook with a Pivot table, edit a cell and save. | Yes, with limitations | Compare preservation of existing Pivot tables only. Creation is excluded. |
| Templates | Fill an XLSX template with data. | Yes, manually | Populate template cells manually in openpyxl. Template compilation and reuse are a separate Ruxcel-only case. |
| Compatibility | Open and save a set of complex XLSX fixtures. | Yes, with limitations | Explicitly list all objects that must be preserved. |

### Ruxcel ↔ XlsxWriter

[W1 writing with XlsxWriter 3.3.7](https://github.com/JaysesS/ruxcel/blob/b10777dd4d07eee1bf7d1063a92d3e37c50a7b06/benchmarks/results/w1-xlsxwriter-main-v1/summary.md)
is verified. All eight combinations were tested with Ruxcel 0.1.0, with five
measurements per participant. Other overlaps below require separate checks.

See the [XlsxWriter documentation](https://xlsxwriter.readthedocs.io/),
[FAQ](https://xlsxwriter.readthedocs.io/faq.html),
[tables](https://xlsxwriter.readthedocs.io/working_with_tables.html) and
[constant-memory mode](https://xlsxwriter.readthedocs.io/working_with_memory.html).

| Feature | Shared benchmark case | XlsxWriter | Outcome |
| --- | --- | --- | --- |
| New workbook and I/O | Create a new workbook and obtain XLSX via BytesIO or a path. | Yes | Compare bulk writing of a new XLSX. |
| Reading XLSX | Open an existing workbook and read cells. | No | No shared case because XlsxWriter only writes files. |
| Values, formulas and links | Write values, formats, formulas and hyperlinks. | Yes | Compare writing a new XLSX and its final values. |
| Editing an opened workbook | Open, edit and save an existing XLSX. | No | No shared case. |
| Styles, layout and merge | Format and merge cells in a new workbook. | Yes | Possible outside constant_memory mode, which restricts merging. |
| Ranges and bulk writing | Write a matrix to a range. | Yes | Suitable for writing a new XLSX. Clearing an existing workbook is excluded. |
| Tabular adapters | Accept NumPy, Arrow, pandas or Polars. | Yes, manually | For XlsxWriter, manually convert the input to rows and write them via the API. |
| Streaming | Read rows with bounded memory. | No | No shared case because the library only writes XLSX files. |
| Row insertion and formulas | Change the structure of a sheet containing formulas. | Partial | Can write formulas but lacks an editing or insertion workflow. |
| Excel Tables | Create an Excel Table. | Yes | Creation is possible outside constant_memory mode. Editing an existing Table is excluded. |
| Pivot tables | Preserve a Pivot table after editing. | No | No shared case. |
| Templates and compatibility | Render a template or safely resave an XLSX. | No | No shared case. |

### Ruxcel ↔ python-calamine

See the [python-calamine README](https://github.com/dimastbk/python-calamine) and
[public API types](https://github.com/dimastbk/python-calamine/blob/master/python/python_calamine/_python_calamine.pyi).

| Feature | Shared benchmark case | python-calamine | Outcome |
| --- | --- | --- | --- |
| Opening XLSX and selecting sheets | Open a workbook and select a sheet by name or index. | Yes | A shared read case is possible. |
| Cell values | Read typed values from a sheet. | Partial | Compare materialized values and types. Exclude the lazy Cell read view. |
| New workbook and editing | Create, save or edit an XLSX. | No | No shared case because the library only reads files. |
| Layout and merge metadata | Read dimensions, freeze panes and merged ranges. | Partial | Limit the comparison to reading available metadata. |
| Python rows | Convert a sheet to a list of lists. | Yes | A separate Python row reading case is possible. |
| Streaming | Read rows sequentially. | Partial | `iter_rows()` is available. Verify buffer size and latency through measurement. |
| Formulas | Read expressions, cached values and formula groups. | Partial | No shared case until the required formula contract is confirmed. |
| Excel Tables | Read an XLSX Table. | Yes | A read-only case is possible. |
| Pivot tables, templates and compatibility | Edit a workbook and preserve complex objects. | No | No shared case. |

### Ruxcel ↔ fastexcel

See the [fastexcel README](https://github.com/ToucanToco/fastexcel) and
[public Python API](https://github.com/ToucanToco/fastexcel/blob/main/python/fastexcel/__init__.py).

| Feature | Shared benchmark case | fastexcel | Outcome |
| --- | --- | --- | --- |
| Opening XLSX and selecting sheets | Open a workbook and load a sheet by name or index. | Yes | A shared read case is possible. |
| Cell values | Read materialized tabular values and inferred types. | Yes | Compare tabular results. Exclude the Cell read view and Excel metadata. |
| New workbook and editing | Create, save or edit an XLSX. | No | No shared case because the library only reads files. |
| Arrow, pandas and Polars | Return a sheet as Arrow or a DataFrame. | Yes | Keep the Arrow/DataFrame case separate from Python rows. |
| Streaming | Load and read tabular data lazily. | Partial | Verify buffer size, RowBatch behavior and first-row latency through measurement. |
| Formulas, layout and merge metadata | Read Workbook metadata and formulas. | Partial | No shared case because the API focuses on tabular data. |
| Excel Tables | List and load XLSX Tables. | Yes | A read-only case is possible. |
| Pivot tables, templates and compatibility | Edit a workbook and preserve complex objects. | No | No shared case. |

The matrix was checked against documentation on 2026-09-08. When adding
a benchmark case, pin library versions, mark the relevant cells as
`verified` and link to the fixture and raw result.
