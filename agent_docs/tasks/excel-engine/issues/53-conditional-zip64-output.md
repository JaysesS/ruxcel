# 53. Check the conditions for enabling ZIP64 after acceptance of both write paths

Type: task
Status: ready-for-agent
Blocked by: none

## What to build

Use the [small sample](../desktop-excel-checklist.md#small-zip64-samples) results
to check the [conditions for enabling ZIP64](../spec.md#large-xlsx-parts-and-zip64).
Keep the atomic failure behavior from B108 until both write paths pass.

## Acceptance criteria

- [ ] Record the OS version, Excel version and build, and results for each write
  path and ZIP64 variant. If Excel rejects or repairs a file or loses data,
  keep B108 and document why. A missing result does not count as a pass.
- [ ] Only if both paths pass on small samples, test automatic format selection
  in the candidate build using actual part sizes, offsets, central directory size
  and entry count. Keep classic ZIP whenever it suffices. Do not add a public
  switch. Account for early packaging by rust_xlsxwriter, ExcelError replacement,
  final metadata processing, the source package and both render paths.
- [ ] Test synthetic boundary cases, small samples, CRC, headers and the central
  directory, XML, relationships, reopening, write errors and archive finalization
  errors on the candidate build. Check paths and bytes, preservation of the
  previous file and logical Workbook state, and the ability to retry after failure.
- [ ] Before enabling ZIP64, verify that desktop Excel opens the **final** archives
  from both paths without repair or loss of values, formulas or styles. Repeat
  the affected acceptance checks on the updated revision. Keep B108 if final
  packaging could not be verified. Update the limitations, docstrings and test
  matrix. Do not extrapolate to other operating systems or untested sizes.

## Comments

The [owner's confirmation for E46](https://github.com/JaysesS/ruxcel/blob/b10777dd4d07eee1bf7d1063a92d3e37c50a7b06/agent_docs/tasks/excel-engine/issues/46-desktop-excel-acceptance.md#answer)
lacks results for individual ZIP64 samples. Keep B108 until those results are available.

Repacking samples separately isolates differences in ZIP structure. It does
not verify the entire write path with automatic format selection.
