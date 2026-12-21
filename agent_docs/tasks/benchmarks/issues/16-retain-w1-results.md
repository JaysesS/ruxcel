# 16. Keep only the W1 results used by the site and tests

Type: task
Status: resolved
Blocked by: none

## Acceptance criteria

- Keep the four W1 series, the combined report and `site.json` (1,451 lines in cloc).
- Use the reviewed site data in the rebuild test and link to archived results in Git.
- Verify the tests and compare the rendered W1 sections for both releases before and after cleanup.

## Answer

The [Git archive](https://github.com/JaysesS/ruxcel/tree/02fa74f90d4ce529e37455c385bf244aa73a778d/benchmarks/results)
preserves the 53 removed files. The [site test](../../../../scripts/test_site_w1.py)
now reads [site.json](../../../../benchmarks/results/site.json). The 14 remaining
data and report files total 1,451 lines in cloc. All 103 tests passed, the
four summaries and combined report matched, and the W1 HTML for 0.1.0 and
0.1.1 was byte-for-byte identical to the previous output.
