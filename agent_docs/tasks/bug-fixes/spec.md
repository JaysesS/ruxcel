# Ruxcel bug fixes

Status: ready-for-agent

## Problem Statement

After an operation succeeds, users expect to see the same data when they
read, render and reopen the XLSX file. A missing adjacent table, a stale
reference or a result that depends on read order can go unnoticed until
the report is shared. Invalid input must leave the Workbook usable.

## Solution

Reproduce each suspected discrepancy on a minimal Workbook through the
public API. For confirmed bugs, restore the behavior specified in the
Excel Engine contract and keep a reproducible regression test. If the
behavior matches the contract, record the verified counterexample and
leave the code unchanged.

## User Stories

1. As a report author, I want to delete one Excel Table while keeping all other tables and their references valid.
2. As a report author, I want to read overlapping ranges in any order and always see the latest write and Style change.
3. As a template author, I want to compile a Template immediately after a batch write so that the result includes all pending data and styles.
4. As an analyst, I want to insert rows next to a Formula so that A1 references update and Table column names stay intact.
5. As an analyst, I want cross-sheet references to be correct after reopening so that the saved Workbook matches the visible model.
6. As a report author, I want to preserve formatting in inserted and shifted rows so that the original Style follows the data.
7. As a template author, I want range references to Repeating rows to be rejected so that I avoid sending a report with an incorrect calculation.
8. As a user working with an open Workbook, I want to save a new Worksheet so that I can extend an existing workbook without losing its objects.
9. As a developer, I want to distinguish argument errors from save errors so that I can handle failures correctly and preserve the original file.
10. As an Excel Table user, I want an invalid write to fail as a whole so that headers and data rows never change partially.
11. As a RowBatch consumer, I want to distinguish an empty Formula cache from a missing one so that I can interpret the data correctly.
12. As a user of a sparse Worksheet, I want to clear a range without creating an entry for every empty coordinate so that the work scales with the data.

## Implementation Decisions

- Best-effort edit must apply supported operations to both existing and
  missing cells. It must not defer an error until `to_bytes()`.
- After `Worksheet.clear()` followed by writes, only the new values remain.
  The previous Worksheet contents are gone.
- Serialize direct `Style` assignments on both creation and best-effort edit.
- Merge and layout operations and serial datetime conversion must never
  produce an invalid XLSX file or Python datetime.
- For large ranges, bound resource use or fail cleanly before allocating
  unbounded memory or traversing the entire sheet.
- Best-effort edit accepts valid OOXML regardless of attribute order.
- Preserve the division of responsibility between the new Workbook writer
  and the patcher for opened XLSX files. Keep the explicit commit for
  structural changes and make successful operations immediately observable.
- A single Range.fill operation is limited to 1,000,000 cells. This limit
  does not apply to Range.clear. A missing Formula cache is distinct from
  an empty string.

## Testing Decisions

- Use the public Python API of the installed package as the primary check.
  On fresh Workbooks, compare results before and after commit, serialization
  and reopening. For an invalid call, compare state before and after failure.
- Use the existing end-to-end tests for Table, Template, Range, Formula and
  streaming in the installed package. For writes, independently verify XML
  contents, references and relationships between package parts. For streaming,
  compare against a regular read of the same known input, accounting for the
  BatchCell contract.
- Use focused domain tests to isolate reference parsing issues. Safe, sparse
  examples suffice for large ranges. Test observable behavior without relying
  on the internal structure of the queue or IR.

## Out of Scope

New Excel features, Formula recalculation and optional performance improvements.
Discuss any change to public behavior in Excel Engine before adopting it.

Check for regressions against the [contract](../excel-engine/spec.md) and
[acceptance criteria](../excel-engine/spec.md#testing-decisions). Exceeding
standard ZIP limits must still cause an [atomic failure](../excel-engine/spec.md#large-xlsx-parts-and-zip64).
