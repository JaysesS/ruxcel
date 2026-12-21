# 31. Refactor the Ruxcel architecture

Status: needs-triage
Type: task
Blocked by: none

## Goal

Simplify interactions between the Python API, application, domain and XLSX
adapters while preserving public behavior. Account for the existing Workbook IR
separation and [ADR 0006](../../../adr/0006-independent-workbook-ir-before-first-release.md).

## Acceptance criteria

- [x] Identify specific operations where layers share responsibilities or
  duplicate rules. Define the scope and describe changes to module dependencies.
- [ ] Refactor the selected areas. Keep the Workbook IR and domain rules
  independent of PyO3, the file system and XLSX backends.
- [ ] Test affected scenarios in Rust and through the installed Python API.
  Compare operation results, errors and saved XLSX files before and after the changes.

## Comments

The modules to refactor are still undecided. Consider the
[Formula group and Excel Table recommendations](../spec.md#review-recommendations).

## Assessment on 2026-12-20 · 5486a88

The first criterion was assessed after O20 and T30. Implementation and
comparative acceptance are deferred. The 2,984 end-to-end tests reproduced
no contract violations. The boundary in ADR 0006 still holds. The Cargo
manifests show that domain depends only on unicase, application depends on
domain, and adapters depend on both. The internal crates do not use PyO3.

1. **Priority 1, high risk.** In [src/lib.rs](../../../../src/lib.rs),
   `ExcelTable.apply_spec` converts Python values, validates totals,
   column_formats, intersections and Pivot dependencies, prepares headers,
   reads source cells through `state.ooxml.table_cell` and updates metadata.
   For creation, `Worksheet.write_table` calls `prepare_table`. Both paths
   repeat header and format rules. First compare errors and rollback on
   resize, missing body, existing totals, Pivot dependencies and sort_by.
   Then extract shared TableData validation into domain. Keep differences
   between creation and modification explicit. Move the read port call
   and preparation sequence into application. Keep PyValueError conversion
   in the bindings. Leave row sorting where T21 placed it.
2. **Priority 2, high risk.** Separate range, table and Cell mutation paths
   call `ensure_formula_groups`. A missed call makes group protection depend
   on whether a read occurred first. The service already provides
   `hydrate_formula_groups`. Call it before the first mutation for affected
   operations. Preserve lazy reading and `validate_formula_group_change`
   in domain. Cover insertion, merges and Table operations with and without
   prior reads, array, spill and shared formulas, rollback on a late error
   and repeated saves.
3. **Priority 3.** Separate Python context lookup from Template substitution
   rules only when the contract changes. Leave archive ownership, dense
   blocks, the writer and the patcher intact. The risk of extra copies
   outweighs the expected benefit of cosmetic changes.

For each stage, compare the same fixture before and after the change.
Check exceptions, the IR through public reads, ZIP/XML, caches, relationships,
repeated renders and saves to paths and bytes. Run all four Rust test suites,
both installation variants and the affected I4–I7 scenarios. T31 does not
block the first release.
