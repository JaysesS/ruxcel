# 11. Run a one-time local check of Ruxcel with XLSX files of 4 GB and larger

Type: task
Status: ready-for-human
Blocked by: none

## What to build

**Run only at the owner's explicit request at the very end of the work.**
The owner initiates this check on the final revision. Completing the
prerequisites does not authorize a run. Until the owner asks, do not create
extreme inputs, run I8 or prompt the owner for confirmation. The regular
benchmark command, CI and optimization tasks never invoke I8.
The first release does not depend on this check.

**Owner's priority as of 2026-12-18.** Investigate support for XLSX files
of 4 GB and larger. For valid workbooks with enough disk space and explicit
limits for trusted sources, the practical limit should be the machine's
available RAM. Identify and remove artificial limits in Ruxcel. Minimize
memory use and runtime while preserving correctness. These are research
goals. There is no guarantee yet.

Run [one local I8 check](../../../../benchmarks/README.md#one-time-local-i8-check).
Exclude it from the standard suite, the full run and regular comparisons.
Run each of the five operations once at each of the three sizes, without
warm-ups, repetitions or automatic retries on failure. Record observations
and limitations for the revision and machine tested. Track code changes in
optimization and bug-fix issues.

## Agreed scope

Target a final XLSX size on disk of about 4 000 000 000 bytes, a separate
case strictly above 4 GiB and a third of about 8 000 000 000 bytes. Specify
tolerances before the run and keep the size ranges distinct. Record the
uncompressed XML size, the size of the largest part and the archive format
separately. 4 GiB is 4 294 967 296 bytes. XLSX size alone does not establish
ZIP64 use. For format checks, see [Large XLSX parts and ZIP64](../../excel-engine/spec.md#large-xlsx-parts-and-zip64).

| Operation | Timing boundaries | Checks |
| --- | --- | --- |
| Create and save | From creating a new workbook through completion of `save(path)`. Record when saving starts separately | Size, time, RSS, temporary disk usage and independent ZIP/XML parsing |
| In-memory output | Use a separate, identical workbook and time the operation until Python `bytes` are available | Distinguish memory for the final output from temporary buffers |
| Regular read | From `open_read(path)` through traversal of the specified cells | Separate open time, row count, types and checksum |
| Batch read | From `scan_batches(path, ...)` through consumption of all the same rows without accumulating them | Time to first batch, total time, row count, types and the same checksum |
| Edit | Open a separate workbook with `open_edit`, change one cell and save a copy | Open and save times, unchanged content of other sheets and relationships |

## Acceptance criteria

- [x] [M1.1](../spec.md#m11) and the timing boundaries for all five operations are agreed.
- [ ] The owner has explicitly requested the check under [M1.3](../spec.md#m13).
  Regular measurements, hypothesis tests and checks of the combined effect
  of changes are complete on the final revision. Affected scenarios have been verified.
- [ ] Record the budget and check resources under [M1.2](../spec.md#m12).
  Define the generator, seed, sheet count, layout and expected values.
  Reach the target size through cell data without padding the archive.
  Record parameters and the revision before the one-time check.
- [ ] Use smaller control workbooks to test many small parts, a large worksheet
  XML part, repeated and unique strings, and growth in both the archive and
  uncompressed XML. Choose one dataset per extreme size in advance. Do not
  try multiple profiles or regenerate the input to tune its size. Calibrate
  on small datasets.
- [ ] Validate the small control and large input outside the timed interval.
  Use the same verified file for reads, with a SHA-256 digest and explicit
  `LoadLimits` for trusted data. If creation fails, still test reading an
  independently produced reference XLSX.
- [ ] Under [P3.1](../spec.md#p31), cache one original per size outside Git,
  verify parameters, check temporary disk space and confirm the source stays
  unchanged. Save edits to a copy. Account for OS file cache warming.
- [ ] Record the environment, revision, settings, actual sizes in bytes, single
  outcome of each operation and data validation results. Keep the report
  separate from regular series. Do not calculate medians, variability or
  speedups from single observations. Measure operations in separate processes.
  Include data preparation when assessing peak memory. Validate separately.
- [ ] Before each operation, estimate runtime and RAM from smaller workbooks,
  record machine-specific limits, account for process limits and reserve
  spare RAM and disk space. Record a skip if reserves are insufficient.
  Stop the operation at its limit. A budget overrun does not establish a
  library limit. Verify that regular limits are unchanged.
- [ ] For each operation, record the largest size verified and the first failure
  and its cause, if any. Distinguish `LoadLimits`, format and compatibility
  constraints, dependency limits, Ruxcel errors, disk space, RAM and the
  experiment budget. If the cause is unclear, record what evidence is missing.
  Report skips, budget overruns, `OSError` and incorrect results separately.
  Do not count a smaller workbook or a partial pass as a success.
- [ ] For each limitation, document how to reproduce it and, where possible,
  its measured contribution to total time and peak memory. Compare observations
  with the [read measurements](https://github.com/JaysesS/ruxcel/blob/b10777dd4d07eee1bf7d1063a92d3e37c50a7b06/benchmarks/results/o13-read-73d0f95c-final/summary.md)
  and [write measurements](https://github.com/JaysesS/ruxcel/blob/b10777dd4d07eee1bf7d1063a92d3e37c50a7b06/benchmarks/results/o14-write-73d0f95c-final/summary.md).
  State the 8 GB outcome and the conditions for choosing a read mode.
  File confirmed defects under bug-fixes. Verify fixes and measure
  optimizations on smaller reproductions. When an issue occurs only at
  an extreme size, explicitly state that the fix remains unverified at
  that size.
