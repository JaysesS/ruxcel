# Ruxcel benchmarks

[Paired W1](results/w1-pre001.md) ·
[Archived pre-release report · December 20](https://github.com/JaysesS/ruxcel/blob/02fa74f90d4ce529e37455c385bf244aa73a778d/benchmarks/results/pre001.md) ·
[Archived infographic](https://github.com/JaysesS/ruxcel/blob/02fa74f90d4ce529e37455c385bf244aa73a778d/benchmarks/results/pre001/infographic.html)

The `pre001` series measures Ruxcel 0.1.0, build `5486a88`. Git preserves
[all pre001 runs and the w1-o20-repeat series](https://github.com/JaysesS/ruxcel/tree/02fa74f90d4ce529e37455c385bf244aa73a778d/benchmarks/results)
at revision `02fa74f`.
[Earlier series and reports](https://github.com/JaysesS/ruxcel/tree/b10777dd4d07eee1bf7d1063a92d3e37c50a7b06/benchmarks/results)
are available in Git at revision `b10777d`.

This guide covers scenarios, inputs, timing boundaries and result checks.
[run.py](run.py) supports I1–I7, W1, the cache check and diagnostics O09, O13 and O14.
I6 and I7 also have separate scripts in [insert_rows.py](internal/insert_rows.py)
and [template_blocks.py](internal/template_blocks.py).
The [specification](../agent_docs/tasks/benchmarks/spec.md) records decisions
and the [map](../agent_docs/tasks/benchmarks/map.md) tracks tasks.

Under the [acceptance procedure](../agent_docs/tasks/benchmarks/spec.md#p5),
run internal measurements I1, I2 and optional I3 after automated code checks.
If [Excel verification](../agent_docs/tasks/excel-engine/desktop-excel-checklist.md)
requires fixes, repeat the affected measurements. Before paired W1 series,
verify [functionality](../agent_docs/tasks/excel-engine/spec.md#testing-decisions)
and run the small control. Then review each measured Ruxcel code path
using the [optimization guidelines](../agent_docs/tasks/optimization/spec.md).
If you find a bug, pause affected measurements until the fix has been verified.

## How a pair is organized

Each Python library has its own folder, `requirements.txt` and environment.
Each file compares Ruxcel with that library in one scenario. Parameters
control sizes, profiles and repetitions. Under [P1](../agent_docs/tasks/benchmarks/spec.md#p1),
`run.py` is the single entry point and `common/` contains the shared generator
and validator. The target layout below includes future stages.

```text
benchmarks/
├── README.md
├── run.py
├── common/
├── internal/
│   ├── materialization.py
│   ├── streaming.py
│   ├── scalar.py
│   ├── multisheet.py
│   ├── insert_rows.py
│   └── template_blocks.py
├── openpyxl/
│   ├── requirements.txt
│   ├── write_matrix.py
│   ├── read_rows.py
│   ├── stream_rows.py
│   └── edit.py
├── xlsxwriter/
│   ├── requirements.txt
│   ├── write_matrix.py
│   └── styled_report.py
├── python-calamine/
│   ├── requirements.txt
│   └── read_rows.py
└── fastexcel/
    ├── requirements.txt
    └── read_rows.py
```

The [small control](#setup-and-execution) tests all four profiles at 16 × 20.
Each pair's files load only in its own venv. Shared utilities handle
[generation](common/data.py), [caching](common/cache.py),
[ZIP/XML](common/validate.py), [processes](common/series.py) and [mode selection](common/pairs.py).
Both pairs use the same Ruxcel [writer](common/writer.py).

### Setup and execution

Run from the repository root on Linux. Set `RUXCEL_WHEEL` to the path of a
verified release wheel compatible with CPython 3.14. Both pairs require the
same Python and wheel. Use fresh IDs for each rerun.

```bash
uv venv --python 3.14 benchmarks/openpyxl/.venv
uv venv --python 3.14 benchmarks/xlsxwriter/.venv
uv pip install --python benchmarks/xlsxwriter/.venv/bin/python -r benchmarks/xlsxwriter/requirements.txt "$RUXCEL_WHEEL"
uv pip install --python benchmarks/openpyxl/.venv/bin/python -r benchmarks/openpyxl/requirements.txt "$RUXCEL_WHEEL"
python3 benchmarks/run.py --pair openpyxl --case W1 --check --series local-control --wheel "$RUXCEL_WHEEL"
python3 benchmarks/run.py --pair openpyxl --case W1 --pilot --series local-pilots --wheel "$RUXCEL_WHEEL"
python3 benchmarks/run.py --pair openpyxl --case W1 --from-pilot local-pilots --series local-main --wheel "$RUXCEL_WHEEL"
python3 benchmarks/run.py --summary local-main
```

For XlsxWriter, use `--pair xlsxwriter` and new series names. You can run
both pairs sequentially in separate venvs with the suffixes `-openpyxl`
and `-xlsxwriter` on each ID.

```bash
python3 benchmarks/run.py --all-pairs --case W1 --check --series small --wheel "$RUXCEL_WHEEL"
python3 benchmarks/run.py --all-pairs --case W1 --pilot --series pilots --wheel "$RUXCEL_WHEEL"
python3 benchmarks/run.py --all-pairs --case W1 --from-pilot pilots --series main --wheel "$RUXCEL_WHEEL"
```

The command switches to the pair's interpreter and checks the installed
Ruxcel files against the wheel. Each write process imports its own participant.
For each combination, a shared preparation process restores or generates the
input. Raw data labels it `prepare` and counts it separately from write processes.
The fields `prepare_ns`, `elapsed_ns`, `validation_ns` and `process_ns` store
load, write, validation and total process times in nanoseconds.
Preparation is timed separately from writing. For each participant, pilots
select the mode with the shortest total time to a correct result. Participant
order alternates between successive repetitions. Measurements never carry
over between series.

The [openpyxl](openpyxl/write_matrix.py) comparison tests normal and write_only
modes with append. It passes empty TEXT and strings starting with `=` through
the public CellRichText API as a single fragment. Both modes create temporary
XML files in `target/benchmark-cache`. Ruxcel tests a single write_matrix call
and batches of 1 000 rows with a commit after each batch. Batching limits
the number of deferred blocks. Write time includes preparing slices and
calling commit.

The [XlsxWriter](xlsxwriter/write_matrix.py) comparison tests normal,
constant_memory and in_memory modes. The first two write temporary XML files
to disk. The last keeps them in memory. Combining it with constant_memory
would disable streaming writes. The input type determines whether to use
write_string or write_number. The runner checks return codes and includes
Workbook close time.

Each process creates a new XLSX. After timing, the [check](common/recheck.py)
recomputes the typed matrix hash, checks CRCs, parses each XML file and
hashes part names and uncompressed contents. It checks the XML in
docProps/core.xml but allows the creation timestamp to vary. During warm-up
and on any hash mismatch, the [independent validator](common/validate.py)
compares all coordinates, types, values, styles and relationships against
expected results. A matching SHA-256 digest for the verified warm-up of
the same participant, mode, input and series confirms that all these data
are identical. Raw results store `check_method`, `xml_sha256` and the
reference warm-up hash `warmup_xml_sha256`. Every Ruxcel result is also
reopened through the public API to check every cell.

Run small checks in an environment with Ruxcel and pytest installed.
Internal series require the same installed wheel. For I5 and O14, the
parent process samples allocated disk blocks in a dedicated output
directory every 10 ms. Brief peaks between samples may be higher.
The input cache is separate.

```bash
PYTHONPATH=benchmarks python -m pytest -q benchmarks/tests
python benchmarks/run.py --case cache --wheel "$RUXCEL_WHEEL" --series local-cache
python benchmarks/run.py --case I4 --variant new --series local-new --wheel "$RUXCEL_WHEEL"
python benchmarks/run.py --case I4 --variant edit --series local-edit --wheel "$RUXCEL_WHEEL"
python benchmarks/run.py --case I5 --variant control --series local-control-i5 --wheel "$RUXCEL_WHEEL"
python benchmarks/run.py --case I5 --variant normal --series local-normal --wheel "$RUXCEL_WHEEL"
python benchmarks/run.py --case I5 --variant stress --series local-stress --wheel "$RUXCEL_WHEEL"
python benchmarks/run.py --case I6 I7 --series local-structural --wheel "$RUXCEL_WHEEL"
python benchmarks/run.py --case O13 --series local-read --wheel "$RUXCEL_WHEEL"
python benchmarks/run.py --case O13 --variant split --series local-multipart --wheel "$RUXCEL_WHEEL"
python benchmarks/run.py --case O09 --series local-stages --wheel "$RUXCEL_WHEEL"
python benchmarks/run.py --case O14 --series local-write --wheel "$RUXCEL_WHEEL"
```

By default, O13 varies size, compression and read method. The additional
`--variant split` control distributes 12 MiB across twelve sheets of 1 MiB
each. Comparing this with a single 12 MiB padding block helps distinguish
memory for the entire archive from temporary memory for its largest part.
O09 times the write call, commit and serialization of a 2 000 × 20 matrix
separately.

### Rebuilding reports and rerunning selected inputs

The [W1 summary](results/w1-pre001.md) combines two tables. Rebuilding it
requires only the runner source, manifests and raw data from the main and
pilot series. It starts no measurement processes. For each pair, the runner
verifies the mode against the pilots and the input hash against the other pair.

```bash
python3 benchmarks/run.py --report pre001-main-openpyxl pre001-main-xlsxwriter
```

Use `--reference ID` to repeat internal measurements. The command checks
parameters, input order and hashes against the original series. For a
selective rerun, pass zero-based indices from the manifest's jobs array
to `--jobs`. This example uses the `local-new` series created above.

```bash
python benchmarks/run.py --case I4 --variant new --series local-probe --reference local-new --jobs 0 1 --wheel "$RUXCEL_WHEEL"
```

To return to a previous build, run the command in an environment with the
old wheel. If its SHA-256 matches `--reference`, the source hash comes from
the original series. The current working tree is then recorded separately
as `working_sources_sha256`. For a new build, the working tree sources must
match the built wheel. Compare revisions using identical inputs. Skips and
new datasets require a separate series.

## Paired scenarios

| ID and stage | Candidate libraries | Input and timed operation | Required result |
| --- | --- | --- | --- |
| W1 · first stage | openpyxl, XlsxWriter | Prepared Python matrix → new Workbook → closed XLSX as bytes | One sheet, identical coordinates, values, types and date formats |
| R1 · later | openpyxl, python-calamine, fastexcel | Identical bytes → open, select a sheet and materialize all Python rows | Identical bounds, gaps, order and types, including conversion time |
| R2 · later | openpyxl, others after streaming API verification | Same sparse sheet → first available row, then full consumption with equal batch sizes | Time to first row and completion, row count, gaps and checksum, without accumulating results |
| W2 · later | openpyxl, XlsxWriter | Matrix → report with fixed Style, formats, dimensions, merges and frozen panes → bytes | Values and every required formatting element, excluding unsupported modes |
| W3 · later | openpyxl, XlsxWriter | Tabular data → Excel Table and Formula → bytes | Range, headers, Formula, required Table parts and relationships |
| E1 · later | openpyxl | Source XLSX → open_edit → save as bytes, separately unchanged and with A2 replaced | Required edit and preservation of other cells, Style, Table, Pivot and sortState per fixture |
| E2 · later | openpyxl if output is equivalent | Two-sheet XLSX → insert before row 2 → bytes | Shifted A1 references, layout, links and coordinates, including formulas on the other sheet |
| T1 · later | openpyxl with application code | Template and context → final report as bytes | Matching rows, types and formatting. Time Ruxcel compilation and repeated rendering separately |
| D1 · candidate | pandas, Polars with an explicitly named engine | Prepared DataFrame → XLSX bytes | Headers, types, nulls and no index, including adaptation costs |
| D2 · candidate | fastexcel, python-calamine if outputs match | XLSX → preselected Arrow or DataFrame representation | Types and nulls, including all conversions to an equivalent result |

W1 is approved. The other rows describe possible extensions. First verify
support in the specific version on a small fixture. Do not compare different
output representations or a manual workflow with a single API call.
Use a separate series for path I/O and specify a file cache policy. The
[feature overlap matrix](../agent_docs/tasks/benchmarks/spec.md#feature-overlap-matrix)
identifies operations that need separate checks.

### W1 bulk writing

Start with a prepared rectangular `list[list[...]]`. Use a single Worksheet
named `Data`, starting at A1 with no extra header. Each participant runs
eight combinations of four profiles and two sizes, 10 000 × 20 and
100 000 × 20. Run the small control fixture separately. Time from Workbook
creation to availability of the final bytes. Include input conversion for
the participant's API, sheet creation, writing, materialization, date formats,
compression, save/close and reading the output from a temporary file if
needed. Disclose temporary I/O. Exclude source matrix generation, imports
and independent validation from timing.

**Generator under [P3](../agent_docs/tasks/benchmarks/spec.md#p3) dated 2026-12-18.**
Rows `r` and columns `c` are zero-based, with `i = 20r + c`. Use identical
row order and values across processes. Record the generator version and
the hash of the typed sequence.

| Profile | Contents |
| --- | --- |
| numbers | Integer `i − 100000`. The control also includes 0 and a 15-digit boundary value |
| repeated | Prefix `item-` followed by decimal `i mod 256`, zero-padded to 10 digits |
| unique | The same prefix and decimal `i` of the same length. Only the number of distinct strings changes |
| mixed | A–D as in numbers, E–H repeated, I–L unique with prefix `uniq-`, M–N bool (`True` for even `r+c`), O–P date, Q–R datetime, S `None`, T `""`. Date is 2020-01-01 plus `(r+c) mod 366` days, time is 12:34:56 without a time zone |

Both text formats are 15 characters long. In mixed, verify that the E–H and
I–L dictionaries are disjoint. For example, I1 contains `uniq-0000000008`
and E14 contains `item-0000000008`. Using the same prefix would cause
52 collisions.

Supplement the small control, for example 16 × 20, with Unicode, leading and
trailing spaces, `&`, `<`, empty text next to Blank, a leap day, midnight and
text resembling a Formula or URL. Reproduce errors with a minimal example.
Do not simplify mixed after the fact to accommodate a participant that loses
types. A missing unstyled empty cell may count as Blank. Empty text must
remain TEXT. Compare integers exactly. For dates, check the serial against
the date system, time to the second and the meaning of the number format.
Ignore style IDs, ZIP order and timestamps. Use `unsupported` for known
limitations and `incorrect` for unexpected data or type loss. Both outcomes
exclude the combination from speed comparisons. Check other profiles separately.

#### Local input cache

As the owner proposed on 2026-12-18, store W1 inputs locally outside Git
after initial generation. The main series needs eight datasets per generator
version and parameter set. Both pairs use them for warm-ups and repetitions.
Store the small control separately.

- Prepare inputs in a separate process before starting participants. The key
  includes the scenario, generator and cache format versions, profile,
  dimensions and remaining generation parameters. Store the SHA-256 and
  typed sequence hash for each input. Regenerate and recheck the input if
  the key changes or the file is missing or corrupt.
- Each fresh process restores its own Python matrix in the same way before
  timing, including the first run. Preserve types, order and consistent
  representation of repeated strings. Avoid a second full copy during
  loading. Check the input against the generator's reference data.
- Record RSS with the matrix ready and the process peak before validation,
  including loading. Separately compare the time and memory costs of
  generation and verified cache reads. [Measurements at 10 000 × 20](https://github.com/JaysesS/ruxcel/blob/b10777dd4d07eee1bf7d1063a92d3e37c50a7b06/benchmarks/results/w1-cache-10k-v1/summary.md)
  showed a lower median preparation time only for unique, from 85.77 to
  68.76 ms. For the other profiles, checking and decoding JSONL took longer
  than generating and hashing the inputs. The cache ensures identical inputs.
- Each write creates a fresh Workbook and XLSX. Processes never reuse
  measurements or output files.

Under [P3.1 dated 2026-12-18](../agent_docs/tasks/benchmarks/spec.md#p31),
store one immutable source XLSX per dataset for reading and editing.
In the one-time I8 check, several operations use one original. Before starting,
check available space for the original, output and temporary files.
Verify source parameters, version and SHA-256 outside the timed interval.
Restore and recheck corrupt inputs. Always save to a separate path. Hash
verification can warm the OS file cache. Record conditions for each series.
When measuring reads from a path, include file opening in the timed interval.
Do not substitute bytes read in advance.

## Storing results

Under [S1 dated 2026-12-18](../agent_docs/tasks/benchmarks/spec.md#s1),
keep compact results for each new benchmark series in Git.
Use `benchmarks/results/<series-id>/` and a fresh ID for every rerun.
The site and [its tests](../scripts/test_site_w1.py) share the two main
`pre001` series listed in [site.json](results/site.json) and their two
pilot series. The [W1 report](results/w1-pre001.md) links to all four.
The [fixed-mode script](results/o19/fixed.py) can recalculate archived runs.
[Measurement tests](tests/test_phases.py) use [phases.py](results/o19/phases.py)
and [probe.py](results/o20/probe.py).

| File | Contents |
| --- | --- |
| `raw.jsonl` | One row per process, including warm-ups, pilots, failures and reasons. Use a separate status for skips before launch. The [protocol](#running-a-series) lists fields |
| `manifest.json` | ID, revision, environment versions and settings, commands, order, modes, limits, generator version, input parameters and hashes, SHA-256 digests of the build and `raw.jsonl` |
| `summary.md` | Summary, commands to reproduce and recalculate by ID, links to raw data, limitations and skips |

In a clean checkout, locate the directory by ID, check the SHA-256 of
`raw.jsonl` against the manifest and rebuild the summary without running
the benchmark. To repeat a measurement, reconstruct inputs from parameters
and check their hashes. Keep XLSX files, the local cache, temporary files
and venvs out of Git. Store only environment settings needed to reproduce
the run. Exclude secrets and full environment dumps.

## Internal scenarios

| ID | Input, operation and timing boundaries | Checks and rationale |
| --- | --- | --- |
| I1 · required | Prepared WriteBlock, separate `commit()` and first read of an overlapping Cell on different Workbooks | Time and peak RSS, snapshot and values before/after. Control read outside the block. |
| I2 · required | One XLSX → `scan_batches` → access `next(batches).rows[0]`, then continue to the last row | First-row latency at batch_size=1, first-batch latency at 1 000 separately, peak RSS, gaps, count, metadata on/off, path and bytes separately |
| I3 · optional | Prepared 1 000 × 20 matrix → `write_matrix` → `to_bytes` on a new Workbook | Median total time, peak RSS, size and independent XLSX verification. Separate from I1 |
| I4 · after acceptance | Same 1 000 values in A1:A1000 via a scalar loop, `write_column` or `write_matrix`, each through final bytes | Equivalent values and formats, time and peak RSS. Separate new and opened workbooks. |
| I5 · after E40 | Three sheets, separate `open_read`, `open_edit`, saving unchanged and saving after one edit | Time, peak RSS and output size for save. Link, merge and dimension preservation under [M1](#i5-multi-sheet-workbook) |
| I6 · implemented | 0, 2 000, 8 000 cells on another sheet, plain and Style + Formula. 24 insertions with commits versus one count=24 insertion with a commit | Time insertion and commit only. Peak RSS includes preparation. Check the digest before and after the XLSX round trip. |
| I7 · implemented | 32 slots, 1, 8 or 32 Repeating rows with three items each. Second sheet with 0, 2 000, 8 000 or 50 000 cells. Only `Template.render` | Exclude compilation and saving, reset the peak before rendering. Check rows, Style, the second sheet and an unchanged source. |

The proposed I1–I3 profiles are numbers and mixed, with 1 000 × 20 for
writing and 10 000 × 20 for streaming with controlled gaps and a link.
For I2, start timing before calling `scan_batches`, including source opening,
without reading from the iterator in advance. Verify a full pass independently
of early exit. Keep historical three-repetition I6 and I7 series separate
from each other and from new series. Refresh baselines after fixes.

### Running I1–I3

Run from the repository root on Linux with CPython 3.12+ and a release
wheel installed in a virtual environment. For a new series, use an unused ID
and pass the path to the installed wheel. Recalculation needs only the
standard library.

```bash
python benchmarks/run.py --case I1 I2 I3 --wheel path/to/ruxcel.whl --series local-v1
python benchmarks/run.py --summary local-v1
```

The launcher checks installed files against the wheel. The source SHA-256
covers Cargo.toml, Cargo.lock, pyproject.toml, ruxcel.pyi, py.typed and src.
The benchmark code hash covers Python files in benchmarks. In both cases,
sort the names from `git ls-files -co --exclude-standard` and calculate
SHA-256 over the output of `sha256sum` for that list. For matrices, hash
`repr(row)` lines encoded as UTF-8 with LF endings. The numbers and mixed
profiles follow P3.

Each process measures time with `perf_counter_ns`, pre-operation RSS with
VmRSS and the process peak before validation with VmHWM from `/proc/self/status`.
The peak includes the interpreter, imports, data and native allocations.
In I1, preparation also includes writing and mutating the source lists to
test snapshot behavior. After the first read, all cells are checked before
and after commit. In I3, timing runs from Workbook creation to final bytes.
Checks cover ZIP, XML, relationships, values, types and formats, both
independently and by reopening the result.

In I2, the Data sheet has gaps at rows 2, 1 000, 1 001 and 9 999,
and T1 contains a link labeled Details. Timestamps in core.xml and the ZIP
are set to fixed dates. Parts are sorted and recompressed with zipfile.
The `target/benchmark-cache` cache is checked before each run. SHA-256
calculation precedes timing and may warm the file cache. For bytes,
file reading finishes before timing. For path, timing includes opening.
The first mode measures access to the first row of the first batch. The full
mode times a separate pass to iterator exhaustion and checks each batch's
bounds. Peak memory includes closing. After recording the peak, checks
verify closure and typed values from the retained batch or a second full
pass over the same source with the same settings.

### I5 multi-sheet workbook

Under [M1 dated 2026-12-18](../agent_docs/tasks/benchmarks/spec.md#m1),
use three sheets with identical layouts. Each sheet measures 16 × 20 for
the small control, 10 000 × 20 for the main series and 100 000 × 20 for
the separate stress test. The control checks correctness before the two
measured series.

Number sheets, rows and columns from one. On sheets `Data1`–`Data3`,
use `n = 10_000_000*s + 20*(r-1) + c` at position `(s, r, c)`.
Write the integer `n` in odd columns and the text `item-{n}` in even columns.
On each sheet merge A1:B1 and D1:E1, leaving B1 and E1 empty.
Set C2 to the link `https://example.com/sheet-{s}`, column C width to
18 and row 2 height to 24. When editing, replace only `Data2!A3` with `-1`.

Using one verified source, time opening from a path separately for reading
and editing. In both save series, open a fresh workbook for editing before
starting each timer. In the second series, change A3 before timing.
Time `save(path)` to a separate file. Check all three sheets, including
unchanged ones, as well as metadata, relationships and ZIP/XML. The original
series recompressed every part. The [combined build](https://github.com/JaysesS/ruxcel/blob/b10777dd4d07eee1bf7d1063a92d3e37c50a7b06/benchmarks/results/internal-changes.md)
compresses changed parts with Deflate level 6 and reuses suitable Deflate
streams from the input archive for unchanged parts after verification.
Compare time, peak RSS, part compression methods and sizes, and XLSX size.

## One-time local I8 check

**Only at the owner's separate request.** Under [M1.3](../agent_docs/tasks/benchmarks/spec.md#m13),
the owner initiates I8 at the very end, after regular benchmarks, optimizations
and final verification. Until then, do not create extreme inputs or run the check.

On 2026-12-18 the owner clarified that extreme sizes are excluded from
regular benchmarks, the full run and repeat comparisons. Perform one local
check, running each combination of operation and size once. Omit the
warm-up and five repetitions. In a separate report, record the result for
the tested revision and machine. A single observation cannot establish
variability or confirm a speedup. Use smaller inputs with the same data
structure for reproducible measurements before and after optimizations.

Under [M1.1 dated 2026-12-18](../agent_docs/tasks/benchmarks/spec.md#m11),
check final on-disk XLSX sizes of about 4 000 000 000 bytes, strictly above
4 294 967 296 bytes as a separate case, and about 8 000 000 000 bytes.
Calibrate using cell data. Record the tolerance, sheet contents and actual
size. Check the ZIP format, largest part and uncompressed size separately.

Under [issue 11](../agent_docs/tasks/benchmarks/issues/11-large-xlsx-4gb.md),
measure five operations separately. These are regular reading, a full pass
in batches, creation with `save(path)`, creation with Python bytes output
and editing followed by saving a copy.
Use one verified source for reads even if Ruxcel could not create such a
workbook. Check row count, types and checksum. For streaming, measure time
to first batch. For every operation, record time, peak RSS, disk usage and
correctness or the reason for failure. The L4 conditions in
[Large XLSX parts and ZIP64](../agent_docs/tasks/excel-engine/spec.md#large-xlsx-parts-and-zip64)
still apply. This check has yet to run.

Under [M1.2 dated 2026-12-18](../agent_docs/tasks/benchmarks/spec.md#m12),
record a separate time and RAM budget for each I8 operation in advance.
Estimate costs from smaller control workbooks, available memory, process
limits and disk space, allowing room for the OS, original, output and
temporary files. If reserves are insufficient, skip the operation and explain
why. Stop it if it reaches its budget. Distinguish both outcomes from Ruxcel
failures. Regular series retain limits of 10 minutes and 16 GiB per process.
Record process budgets separately from trusted-input `LoadLimits` settings.

## Running a series

The following protocol covers W1. For new internal baselines, the proposed
repetition schedule is the same, with the timing boundaries in the I1–I7
table. The one-time I8 check follows separate rules.

Under [P2 dated 2026-12-18](../agent_docs/tasks/benchmarks/spec.md#p2),
run a separate Ruxcel series in each pair's environment. Use the same
release wheel and eight inputs. For each combination, alternate participant
order between repetitions and record the actual order. This lets you rerun
each pair independently and reduces the effect of changes in machine load.
If all combinations qualify, each pair needs 96 processes (2 participants ×
8 inputs × 6 runs). Together the pairs need 192 processes, including
32 warm-ups and 160 measured runs. Count controls, pilots and repeat series
separately.

1. **Record the environment.** Include Linux, CPU, RAM, OS, Python, Rust,
   revision, release wheel and hash, participant and backend versions, thread
   count, compression, cache and fixture settings. Save the exact command and order.
2. **Qualify modes.** Compare control results with independently computed
   expectations. For W1, test available public modes such as openpyxl's
   normal and write-only modes and XlsxWriter's normal and constant-memory
   modes. Under [P4](../agent_docs/tasks/benchmarks/spec.md#p4),
   use pilots to select the fastest correct mode by total time to bytes for
   each participant, profile and size separately. Record the options considered
   and reasons for rejection. Fix the mode before the main series and list it
   in each report row. Exclude pilots from statistics. Start a new series
   if the mode changes.
3. **Measure.** For W1, run one uncounted warm-up per combination and participant,
   followed by five measured runs. Run strictly sequentially, each in a new
   process. Alternate participant order according to the recorded schedule.
   Limit each process to 10 minutes and 16 GiB peak RSS. Record RSS with the
   input ready before the operation and the peak for the entire process before
   validation, including native allocations. The difference between two peaks
   does not measure allocated memory.
4. **Validate each result outside the timed interval.** Under [P6](../agent_docs/tasks/benchmarks/spec.md#p6),
   compare all coordinates, values, types and formats in each XLSX against
   the generator's reference data. Check ZIP/XML and relationship targets
   independently of the writer. For Ruxcel, also reopen the bytes through
   the public API. Exclude validator memory from the participant's peak.
5. **Record all outcomes.** For each process, record the series ID, pair,
   case, profile, size, input hash, participant, mode, phase, run number,
   time, RSS, XLSX size if available, status, reason and validation result.
   Suggested statuses are `ok`, `unsupported`, `incorrect`, `timeout`, `oom`
   and `error`. Do not label an unexplained crash as OOM without confirmation.
6. **Report results.** For each pair and combination, show raw results,
   median, min/max, peak RSS and XLSX size. Divide the other library's time
   by Ruxcel's. A ratio above one means Ruxcel is faster. Report it only when
   both sides have five successful measurements out of five. Keep all 16
   rows, including failures and skips with reasons. Reruns after a failure
   get a new series ID. Never fill gaps with successful runs from another
   series. Investigate noise first when results vary. Do not combine
   different cases into an overall score.
7. **Review Ruxcel.** Link each row to code and its original baseline.
   After testing hypotheses, rerun affected cases and record the adopted
   option or the reason for keeping the original implementation.
