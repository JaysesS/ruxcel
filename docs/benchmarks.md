---
title: Benchmarks
---

W1 measures one export from a ready Python matrix to XLSX bytes in memory.
Each workbook contains one sheet named Data and no extra header. The timer
includes workbook creation, writing, temporary I/O and compression. Generating
inputs and validating the output happen outside the timer.

We measure 10,000 and 100,000 rows of 20 columns for numbers, repeated text,
unique text and mixed data. Each comparison uses its own Ruxcel run. A pilot
selects a mode for each participant. One warm-up precedes five measured
exports. Every file must pass validation. Export time shows the median and
range in seconds. Peak memory is process peak RSS including the input, in MiB.
XLSX size is the final compressed archive in MiB.

Ruxcel keeps earlier rows editable even after saving. Streaming writers can
use less memory on large sheets. Results apply to these inputs and modes.
