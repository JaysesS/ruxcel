# 15. Remove old series from benchmarks/results

Type: task
Status: resolved
Blocked by: none

## Acceptance criteria

- Keep pre001, the inputs for site builds and tests, and the scripts needed to recalculate results.
- Link to earlier measurements in Git.
- Verify summaries and comparisons without running new benchmarks.

## Answer

[Earlier results](https://github.com/JaysesS/ruxcel/tree/b10777dd4d07eee1bf7d1063a92d3e37c50a7b06/benchmarks/results)
remain in Git. The [files retained at revision `02fa74f`](https://github.com/JaysesS/ruxcel/tree/02fa74f90d4ce529e37455c385bf244aa73a778d/benchmarks/results)
reproduce all 21 series summaries and the combined W1 report. Both release
configurations render 16 comparisons each from the original measurements.
