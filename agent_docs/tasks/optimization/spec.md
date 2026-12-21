# Ruxcel optimizations

Status: ready-for-agent

## Problem Statement

A comparison with another library shows how much a workload costs. It
leaves two questions open. Which part of Ruxcel slows it down? Would
speeding up that part reduce the total time? We need a reproducible way to
analyze every measured path and discard any added complexity that brings
no benefit.

## Solution

For each series, trace the observed result to specific parts of Ruxcel.
Before changing code, measure an internal baseline and verify the source
of the cost. Compare variants on the original workload and record which
changes to accept or reject. The [library acceptance criteria](../excel-engine/spec.md#testing-decisions)
take precedence.

## User Stories

1. As the owner, I want to see a decision for each tested part of Ruxcel so that fast and slow workloads get equal attention.
2. As a developer, I want to separate conversion time from materialization and ZIP processing so that I can change code with a measurable impact.
3. As a report author, I want optimizations to preserve valid XLSX output so that I keep all values, types and formatting.
4. As a streaming user, I want to understand how a faster full scan affects time to the first row and memory usage so that reading stays predictable.
5. As a maintainer, I want to test a shared hypothesis once across all affected pairs so that I can avoid duplicate work.
6. As a reviewer, I want to see matching inputs and build settings and the raw runs before and after each change so that I can distinguish the effect from noise.
7. As a developer, I want to limit the number of attempts so that I can finish the investigation without adding complexity indefinitely.
8. As a user, I want to keep the proven implementation when there is no gain so that I avoid unnecessary risk.
9. As a maintainer, I want a record of failed attempts so that I can avoid repeating them without new evidence.

## Implementation Decisions

- Take a reproducible measurement before every optimization. Use the
  [catalog](../../../benchmarks/README.md) and actual results to identify
  work. Fix any confirmed contract violation under bug-fixes before continuing.
- Keep the report for a library pair independent of the comparison between
  two Ruxcel revisions. One code path can affect several pairs. W1 prioritizes
  total time to valid bytes. Show peak RSS and file size alongside it. Set
  the objective for other cases in advance.
- A gain requires identical inputs, equivalent release builds, the same
  environment and unchanged public semantics. Never skip checks, shrink the
  input, move work outside the timer, add a benchmark-specific path or
  reduce compression without validation.
- If the gain is unconfirmed, keep the original code. Record the results
  and the reason for stopping.

### Attempt budget

Allow **up to three distinct hypotheses per code path and objective**.
Each attempt covers one change and checks every affected combination.
Count a shared hypothesis once regardless of the number of pairs, profiles
or sizes. Repeated measurements and bug fixes do not count toward the budget.
You may stop early if the objective is met or no hypotheses remain. Record
the reason.

For large workbook reads and writes, check all significant sources of cost.
After the first gain, continue within budget while measurable costs and
well-founded hypotheses remain. Check the combined effect of changes on
smaller reproducible inputs. Exclude the one-time local [I8 check](../benchmarks/issues/11-large-xlsx-4gb.md)
from repeated runs and gain estimates.

### Acceptance criterion

Keep a change only if it reproducibly improves the target metric beyond
the noise threshold. Verify correctness and check for significant regressions
in other metrics and related workloads. Track total time, peak RSS, XLSX
size and operation-specific metrics such as time to the first row. A
trade-off between metrics requires a separate decision from the owner for
that workload. Until then, keep the last verified implementation. There is
no universal threshold. Use baseline data to define the noise estimate and
threshold before reviewing the candidate. See [Measuring noise](#measuring-noise).

### I5 compression checks

First measure the baseline with the current settings. Test Deflate with
explicitly fixed parameters for changed parts and copy the original
compressed data for unchanged parts without recompressing it. Account for
indirect changes, including relationships and recalculation settings. Check
CRC, ZIP/XML structure, compression methods and part sizes, `LoadLimits`,
time, peak RSS and the semantics of every sheet. Apply the [acceptance criterion](#acceptance-criterion).
Use only verified Deflate streams for unchanged parts. Compress changed
parts at level 6.

### Verification procedure

1. Record the combinations, objective and metrics that must not regress
   against the baseline revision. Estimate baseline variability without
   changing the code. Set the minimum detectable effect before testing the
   candidate. If the environment is unstable, address the noise first.
   Avoid a universal percentage.
2. Establish the contribution of the code path by profiling or running a
   short control case. Keep diagnostics separate from the final measurement.
   Test the first well-founded hypothesis with a minimal change, run the
   correctness checks and repeat the same cases. Alternate baseline and
   candidate builds on the same machine.
3. If there is no gain, remove your own change and record the reason. Use
   a different, justifiable hypothesis for each of the second and third
   attempts. Confirm any gain with an independent series of repeat runs.
   Follow the [O1 rules](#attempt-budget) for early stopping.
4. Finally, check the combined effect of accepted changes against the
   baseline revision. Keep the last proven version if the gain falls within
   the noise threshold, related cases regress significantly or the result
   changes. Remove experimental execution paths and flags intended for
   possible future use.

### Measuring noise

Before testing candidates, run two baseline series, A and B, on small
diagnostic inputs in the same order. For each input and metric separately,
let a and b be the medians of five measurements per series. Exclude warm-up
runs. MAD is the median of the absolute deviations from the median within
one series. Set the threshold in the units of the metric.

```text
D = max(abs(a - b), MAD(A), MAD(B))
```

This empirical threshold accounts for drift and typical variation within a
series. It serves as a diagnostic and offers no statistical guarantee. The
first check must improve the median by more than D. An independent series
must show a shift in the same direction greater than D relative to the
control run. Alternate builds for repeated runs, compare identical inputs
and keep distinct IDs. If drift between control series exceeds D, raise
the threshold to the measured drift. Never lower it based on the candidate
results. Draw no conclusion if the results move in opposite directions.
Also check for regressions in time, peak RSS, sizes and time to the first
row. Investigate sustained losses beyond the noise threshold separately.

As the owner clarified, run expensive comparisons on the baseline and final
builds. Screen hypotheses on smaller inputs with the same operations.
Keep Ruxcel measurements for the two W1 pairs separate. The difference
between them for the same mode and input can help estimate drift. Never
reuse measurements across participants or series.

## Testing Decisions

- Primarily check the installed public API, read state between calls, reopen
  the workbook and independently validate ZIP/XML. Preserve snapshot
  behavior, ordering, atomicity, warnings and errors.
- Use the existing end-to-end tests for the installed package and focused
  Rust tests to isolate issues. For I6 and I7, reuse the original parameters
  and refresh the baseline on the current revision. If the RSS measurement
  method changes, remeasure both variants.
- When speeding up an internal stage, check the end-to-end operation, an
  adjacent size and profile, and other affected paths. For example, test a
  materialization speedup on W1, overlapping writes and Template.
- For each valid combination, report before and after medians, variability,
  raw runs, peak RSS and size. For a positive baseline, the relative time
  reduction is `100 × (before − after) / before`. Report skipped, failed and
  incomplete series separately without drawing conclusions about speedups.

## Out of Scope

Adding public API for performance, changing Workbook semantics, pursuing
first place at any cost and setting an automatic CI threshold before
studying noise. Functional fixes are separate from the attempt budget.

## Further measurements

After each accepted change, repeat the affected regular comparisons on
the new revision. Check the combined effect of changes against the baseline
build. Profile data preparation, materialization, saving and streaming reads
separately from the full user workflow. For bulk writes, measure time to
a complete, valid XLSX file while preserving editability. Compare memory
use on identical inputs with fixed modes. Run W1 pilots separately for
each pair.

[Performance hotspots](https://github.com/JaysesS/ruxcel/blob/b10777dd4d07eee1bf7d1063a92d3e37c50a7b06/benchmarks/results/o20/hotspots.md) ·
[Measurement protocol](../../../benchmarks/README.md) ·
[Correctness checks](../excel-engine/spec.md#testing-decisions)
