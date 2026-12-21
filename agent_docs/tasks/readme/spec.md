# Ruxcel README for GitHub and PyPI

Status: resolved

[Issues](map.md) · [Current README](../../../README.md)

**Owner's decision, December 20, 2026.** The owner approved variant A in full.
The [cover](variants/assets/cover.svg), [status badges](variants/assets/status.svg),
section order and example match that design.

## Problem Statement

Python developers need to decide whether Ruxcel suits their task, install
an available version and create their first XLSX file. The example must
produce the worksheet shown in the README.

## Solution

The English README opens with an “Excel files, from Python.” cover in
the style of the [documentation site](../tech-debt/docs-site/spec.md).
Readers install the package, run a single script, open the resulting
workbook and compare the Bugs sheet with the table on the page. They can
then choose a guide, an integration or the Python API reference. Contributors
can find development instructions at the end of the page.

## User Stories

1. As a Python developer, I want to see right away that Ruxcel creates, reads and edits XLSX files so that I can decide whether it suits my needs.
2. As a documentation reader, I want to recognize the cover and example from the site so that I can follow the same steps in the repository.
3. As a reader with images disabled, I want the name, purpose and installation requirements in text so that I can get started without graphics.
4. As a new user, I want to know whether I can install a release from PyPI or need to build from source so that I can choose a command that works.
5. As a user before the first release, I want to know the Python, Rust and working directory requirements so that I can install the package from a local checkout.
6. As a user of a released version, I want a link to the verified package page so that I can install it without cloning the repository.
7. As a report author, I want to copy a complete script with no extra dependencies so that I can create my first workbook in an empty directory.
8. As an Excel user, I want to compare the filename, sheet, cells and value types with the example so that I can verify the result.
9. As a reader, I want to understand where the number 24 on the cover comes from so that I can connect the Python data to cell B2.
10. As a user of an existing workbook, I want to choose between reading and editing so that I can avoid accidentally changing the original.
11. As someone editing a workbook, I want to understand the limits of Best-effort edit and the meaning of its warnings up front so that I can save the result as a separate copy.
12. As an author of recurring reports, I want a Template example so that I can reuse a prepared layout.
13. As a pandas, Arrow or Polars user, I want to install only the extra I need to export my table.
14. As a developer, I want to go from the quickstart to signatures and runnable examples so that I can check a call against my version.
15. As a reader after the site launches, I want a link to the interactive Create guide so that I can trace a cell back to Python.
16. As a reader on a phone, I want to see the table and use the navigation so that I can study the example on a narrow screen.
17. As a contributor, I want to find instructions for environment setup, checks, building and releasing a wheel so that I can reproduce the development workflow.
18. As a maintainer, I want to compare the README with the built package description so that GitHub and PyPI users get consistent instructions.

## Implementation Decisions

### Cover and navigation

- Keep the order from variant A. Start with a wide graphite cover that reads
  “Excel files, from Python.” Show an isometric stack of sheets and highlight
  cell B2 with the value 24. Use `#0E100F` for the background and `#C0FA75`
  for the accent. Follow the cover with a text heading, Ruxcel, and one
  sentence about Python, XLSX and Rust.
- Below the description, place the Python 3.12+ and MIT badges and a link
  to the package on PyPI. Check the Python range and license against package
  metadata before copying them over. Keep the internal links to Quickstart,
  Guides and API Reference in that order.
- Use standard Markdown with alt text for graphics. Internal links must
  work from the root README. The package description needs verified public
  URLs for repository materials and direct HTTPS URLs for images.

### Quickstart and expected output

- Until the release is confirmed, show how to install from the root of a
  local checkout in an active virtual environment. State the Python and
  Rust requirements. Use a separate empty directory to run the example.
- Keep one copyable Python block from variant A in Write your first bug
  report. It creates a Workbook, explicitly adds the Bugs Worksheet, writes
  a matrix starting at A1 with Worksheet.write_matrix and saves `bugs.xlsx`.
  The base package is sufficient. Signatures must match the installed version.
- Immediately after the script, give the workbook and sheet names, show
  A1:C4 in Markdown and explain how 24 reports relate to 48 cups of coffee.

| Bug | Reports | Coffees |
| :--- | ---: | ---: |
| Off by one | **24** | 48 |
| CSS gremlin | 18 | 36 |
| Haunted CI | 32 | 96 |

### Guides, API Reference and Contributing

- Guides shows three short examples. Use ReadWorkbook for reading.
  For Best-effort edit, explain warnings about limited support and how to
  save a copy. For Template, show how to compile once and get an independent
  result from each render.
- Data integrations maps pandas DataFrame, Arrow Table or RecordBatch and
  Polars DataFrame to their respective extras. Check the installation commands
  and the Worksheet.write_dataframe example for each input type.
- API Reference links to the Python signatures shipped with the package
  and to working examples. Contributing provides a short route to environment
  setup, checks, documentation builds, wheel and sdist builds, dependencies
  and licensing. Keep detailed developer instructions accessible from here.
- Remove empty configuration and dependency tables. Keep library comparisons
  and numerical results in Benchmarks on the site.

### When to replace placeholders

| State | What the reader sees | Condition for the next step |
| --- | --- | --- |
| Before release confirmation | PyPI pending without a link, installation from source for the base package and extras | Public release and clean installation verified |
| After the package release | Package link, verified PyPI installation commands for the base package and extras | Check the site status separately |
| Before the site launches | Hosted docs pending without a link, working links to signatures and examples | Published pages for the stable version verified |
| After the site launches | Links to stable Guides, interactive Create and API Reference | Keep internal README links |

Update each placeholder independently. Recheck URL availability on every
change. Changes to the repository text appear in the package description
when the next distribution is built.

## Testing Decisions

Follow the reader's steps through the finished README and the built package
description. Check what readers see, what the commands do and what the
XLSX file contains.

1. **First run.** Follow the installation instructions in a clean environment.
   Copy the Python block from the rendered page, run it in an empty directory
   and reopen the workbook. Verify that Bugs is the only sheet and check all
   12 values and types in A1:C4, including the number 24 in B2 and the text
   CSS gremlin in A3. See the [site example checks](../tech-debt/docs-site/spec.md#checks).
2. **Links and integrations.** Follow the three internal links and the links
   to the API, development instructions and license. Run the commands for
   each extra in isolation, write a small table of each supported type and
   check it after reopening. Before each release, verify that readers cannot
   mistake placeholders for working links.
3. **Both platforms.** Check GitHub in light and dark themes at 375 and
   1280 px and test separately with the [PyPA renderer](https://github.com/pypa/readme_renderer#readme).
   Compare the section order with variant A. Check for overlaps and horizontal
   scrolling of the entire page. Verify readability without images and public
   access to the graphics under the [PyPA guidelines](https://packaging.python.org/en/latest/guides/making-a-pypi-friendly-readme/#adding-images).
4. **Distribution.** Run the [existing metadata check](../../../scripts/check_release.py)
   on a fresh build. The text/markdown description must match the current
   README. Record the revision, installation method, package tested and
   results in the issue. Distinguish a local preview from verification of
   the published page.

## Out of Scope

Redesigning the Python API or engine, adding an interactive editor or
JavaScript to the README, implementing MkDocs, publishing the site or
package, running benchmarks and moving the full reference into the README.

## Further Notes

- Development instructions remain in [CONTRIBUTING](../../../.github/CONTRIBUTING.md).
- Terminology follows the [glossary](../../CONTEXT.md), [ADR 0002](../../adr/0002-patch-opened-xlsx-packages.md)
  and [ADR 0005](../../adr/0005-in-package-python-type-stubs.md).
- The [PyPI release](../excel-engine/issues/42-publish-first-release-to-pypi.md)
  and [site launch](../tech-debt/docs-site/issues/46-enable-pages.md) only
  affect replacement of their respective placeholders. Checking the README
  with a local wheel verifies neither installation from source nor availability
  of these services.
