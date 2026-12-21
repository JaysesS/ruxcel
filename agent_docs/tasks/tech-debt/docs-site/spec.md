# Ruxcel documentation site

Status: ready-for-human

[Issues](map.md) · [Building and publishing](publishing.md) · [Theme](../../../../scripts/theme/)

The guides share a report about bugs and coffee. The header includes a [version switcher](#publishing).

## Problem Statement

Python users want to create their first XLSX file, compare the result with
an example and look up a method for their installed version of Ruxcel. An
outdated parameter breaks a copied example. Unverified figures can influence
the choice of library.

## Solution

On the home page, readers see a short script and the finished sheet. They
move from Getting Started to Guides to work with the same workbook. From
an example, they can open the API Reference to see the exact call signature
and the conditions that raise an error. Pages and search are in English.

In Benchmarks, readers first choose the data and workload size, then explore
how time, memory usage or file size changes. Until the W1 results are accepted,
the section explains the methodology and shows the status. The guides can
ship independently of W1.

The documentation is available on [GitHub Pages](#publishing). The stable
release opens by default. Readers can switch to the version of their installed
package or preview changes in development.

## User Stories

1. As a new Python user, I want to find the steps from installation to my first XLSX file so that I can try the library on my computer.
2. As a report author, I want to copy the entire example, including imports, so that I can run it without assembling separate snippets.
3. As a reader, I want to see the file and sheet names so that I can verify the result in Excel.
4. As a developer, I want to move from a cell to its source in Python and back so that I can understand how the code produces the result on the sheet.
5. As a user, I want to see the value and type of B2 so that I can interpret the number correctly.
6. As a user, I want an example of reading text from A3 so that I can choose the right Cell property.
7. As a script author, I want to see which source XLSX file I need for reading and editing so that I can run the recipes in the right order.
8. As someone editing a workbook, I want to save a separate copy and understand the limits of Best-effort edit so that I can preserve the original.
9. As a reader, I want to go from a call to its generated documentation so that I can check the accepted arguments and possible exceptions.
10. As a search user, I want to find an example by operation name so that I can return to it without browsing the entire guide.
11. As a developer, I want to distinguish a prepared illustration from actual code execution so that I know when a file is created.
12. As a report author, I want to create an empty workbook with one sheet so that I can choose the sheet name before writing.
13. As a report author, I want to write a number and text to individual cells so that I can set their types correctly.
14. As a developer, I want to find a standalone example by task so that I can copy just the Ruxcel script I need.
15. As a report author, I want to distinguish a formula from its cached result so that I can understand what I read.
16. As a developer, I want to see the versions and measurement conditions so that I can decide whether the results apply to my case.
17. As a reader of the results, I want to distinguish a missing measurement from a zero result so that I can avoid false conclusions.
18. As a phone user, I want labels and units next to the data so that I can read charts without hovering.
19. As a keyboard user, I want to select chart points without a mouse so that I can compare results for different table sizes.
20. As a reader who prefers reduced motion, I want to disable transitions while retaining all information about the current state.
21. As a maintainer, I want to test the same example readers copy so that I can detect API changes.
22. As a reader, I want an off-by-one example that explains why the last index differs from the number of records.
23. As a report author, I want to create an Excel Table with headers and filters so that I can work with the data in Excel.
24. As a report author, I want to merge title cells, set column widths and freeze rows so that the report is easy to read.
25. As an API developer, I want to get an XLSX file as bytes so that I can send it to a client without saving it to a path.
26. As an analyst, I want to open an example for my DataFrame or Arrow input and check how headers, the index and missing values transfer.
27. As a NumPy user, I want to see the requirements for a two-dimensional buffer so that I can write a numeric matrix to the intended range.
28. As a Benchmarks reader, I want to compare time, memory usage and file size on one dataset and see exact values even on a phone.
29. As an author of recurring reports, I want to fill a template with data so that I can preserve the structure of the original workbook.
30. As a Benchmarks reader, I want to select a chart point and immediately see all three metrics for that row count.
31. As a Benchmarks user, I want to see the verification status before results are published so that I know when the comparison will be available.
32. As a Benchmarks user, I want to choose a profile and table size so that I can assess the export of data like mine.
33. As a reader of the results, I want to know the measurement conditions and open the source data so that I can verify the conclusions.
34. As a reference user, I want to find a method, its parameters, return value and exceptions so that I can check a call without reading the source code.
35. As a Ruxcel user, I want to see the package version next to the API so that I can reproduce the example in the right environment.
36. As a developer, I want to see all method overloads and the conditions for returning an Excel Table so that I can choose the correct call.
37. As a maintainer, I want to detect discrepancies between the documentation and the shipped package before publication so that I can avoid distributing outdated signatures.
38. As a phone user, I want to open an example from the menu and copy it in full so that I can run it on my computer.
39. As a reader of the results, I want to see the versions and modes measured for each pair so that I can reproduce the comparison.
40. As the owner, I want to check the first build against the agreed design so that the move to MkDocs preserves the look and feel.
41. As a user of an older Ruxcel version, I want a permanent link to its reference so that I can avoid parameters unavailable in that version.
42. As a reader, I want to stay on the same method when switching versions so that I can compare the available calls.
43. As a developer, I want to distinguish develop documentation from the stable version so that I know which package an example requires.
44. As a contributor, I want to see the build result in my pull request so that I can fix errors before publication.
45. As a maintainer, I want documentation to update automatically after a PyPI release and earlier versions to remain available if an update fails.
46. As a Benchmarks reader, I want to see the measured build version next to the charts even when viewing the documentation for a newer release.

## Implementation Decisions

<a id="sources"></a>
### Sources and publishing requirements

| Material | Source | Acceptance criteria |
| --- | --- | --- |
| Interface | MkDocs templates and styles | Consistent dark theme, navigation, interaction states and responsive layout |
| API Reference | Public Rust/PyO3 API at the target revision, type stubs and docstrings shipped in the wheel | Confirmed agreement between the installed package and the generated reference |
| Examples | Runnable Python scripts for the same version | Verified code from the page, output and contents of the resulting XLSX file |
| Benchmarks | Accepted, reproducible W1 summary and data approved for publication | Measured versions and conditions listed. Only status and methodology available before acceptance |

Record the revision, version and identifier of the verified wheel and the
versions of Python and optional dependencies. Repeat the API and example
checks whenever the package changes. Block publication of any build containing
inconsistent material. Site implementation and local wheel preparation do
not require publication on PyPI.

### Contracts and language

- Terminology follows the Ruxcel glossary and ADRs 0002, 0005, 0006 and
  0007. The public Workbook contract stays unchanged. Examples use only
  operations implemented in the installed version.
- An **example** is a complete Python script with its input, result and
  prerequisites. An **integration** is an example of exporting a specific
  data type through Ruxcel. Each **paired benchmark** has its own measurement
  and validation rules.
- Use English for both public pages and the internal issue tracker.

### Sections and navigation

The logo returns to Home. The header lists Getting Started, Guides,
Benchmarks and API Reference in that order. Narrow screens have a dropdown
menu. The active section is visible even on direct entry. Keep only these
four items. Remove Concepts, Walkthrough, Compare, paired API examples,
migration links and Compatibility notes from navigation, pages and search.
Retain important limitations from the previous documentation alongside the
relevant methods and in the guides.

| Section | What readers find |
| --- | --- |
| Home | Isometric sheet, Get started and Benchmarks links, first report code beside its output, Open guide, Data integrations and API Reference |
| Getting Started | Installation, saving the first XLSX file in 5–10 minutes, checking the result and continuing to Create |
| Guides | Create, Read, Edit, Templates, More examples and Integrations. Choose from a sidebar or a list on a phone |
| Benchmarks | W1 methodology and status, followed after verification by Overview and Scaling on one page |
| API Reference | A choice of class or module functions, expandable entries with signatures, parameters, return values and exceptions |

Open search with the button or the `/` key. Use the arrow keys to select a
result, Enter to open the page at the relevant example or method and Escape
to close search. Show a clear message when there are no results. Build the
index from published materials. The search shortcut must never intercept
typing in input fields.

<a id="api"></a>
### API Reference

Under ADR 0005, public Rust/PyO3 behavior is authoritative. Mkdocstrings
reads the shipped declarations and documentation statically, preserving
overloads. Check them against the installed extension separately. Derive
the displayed version from the verified package.

Check public object names and kinds, parameters, order, defaults, positional
and keyword argument restrictions, overloads, return type and documented
exceptions. Distinguish property reads from writes. For overloaded methods,
check both call behavior and the static contract. One runtime signature
may cover multiple overloads. If introspection is incomplete, verify with
a public call or check the binding.

Under the [contract](../../excel-engine/spec.md#loadlimits-constructor),
LoadLimits accepts positional, keyword and mixed arguments. Check this
against the installed package and the generated reference HTML.

<a id="example"></a>
### Shared example — Bugs and coffee

The engineers count bug reports and cups of coffee consumed while fixing
them. The workbook `bugs.xlsx` has one Worksheet named Bugs, with a plain
matrix in A1:C4.

| Bug | Reports | Coffees |
| --- | ---: | ---: |
| Off by one | 24 | 48 |
| CSS gremlin | 18 | 36 |
| Haunted CI | 32 | 96 |

- Home, Getting Started and Create use the same script. B2 and the number
  `24` in the code are selected on page load.
- Read opens the workbook as a ReadWorkbook and prints 24.0 from B2 and
  CSS gremlin from A3.
- Edit fixes the error in the Off by one row. The reports are numbered
  from 0 to 24, so there are 25. Only B2 changes in `revised.xlsx`. The
  original stays intact. The guide explains the warnings and limits of
  Best-effort edit.
- Templates compiles a small template and inserts Off by one and 24 into
  the Bug and Reports columns. It saves the result in `report.xlsx`.
- Keep the jokes in the sample data. Method names, error conditions,
  installation instructions, API values and measurements match verified
  sources.

<a id="linked-preview"></a>
#### Moving between the sheet and the code

On Home, in Getting Started and in Guides with a preview, selecting a cell
moves focus to its source in Python. Highlight the line and the specific
value. Selecting an underlined code fragment returns focus to the corresponding
cell. Below the sheet, show the address, type, value and a button to jump
to the line. Scroll the target into view if it is off screen. Keep the page
URL, sheet data and copied text unchanged.

In Read and Edit, cells referenced directly link to the read or write
operation. Other cells link to the code that opens the original `bugs.xlsx`.
In Templates, readers can follow links from both the substitution and the
dictionary value. In table exports, the empty C3 links to `None`. The NumPy
and memoryview examples expose all six values in B2:C4.

<a id="recipes"></a>
### Ruxcel examples

Guides covers ten XLSX workflows. The main guides cover creating a report
with a matrix, reading and editing. Seven short scripts appear in
[More examples](../../../../docs/guides/examples.md). Each has an expected
result and an API link. Templates and integrations are available separately.

| Workflow | What to check in the example |
| --- | --- |
| Creating a workbook and sheet | The saved workbook has one empty Worksheet named Bugs |
| Writing individual cells | The text CSS gremlin in A3 and the number 24 in B2 have the expected types |
| Bulk writing a matrix | All 12 values, types and coordinates in A1:C4 |
| Formulas | B5 contains a formula that sums B2:B4. Treat the cache separately from the expression |
| Styles and formatting | Bold header and number format with the original values preserved |
| Reading an existing XLSX file | The number 24 in B2 and the text CSS gremlin in A3 are read from bugs.xlsx |
| Editing an existing XLSX file | B2 changes from 24 to 25 in the copy. All other values and the original file stay intact |
| Excel Tables | One native Excel Table named BugStats in A1:C4 with the expected headers, AutoFilter range and data rows |
| Layout | Title merged across A1:C1, report shifted to A2:C5, column A width set and top two rows frozen |
| In-memory I/O | Complete XLSX bytes. Reopening from memory yields the Bugs sheet with matching values and types in A1:C4 |

<a id="benchmarks"></a>
### Benchmarks

Both the navigation and the home page link directly to Benchmarks. This
section compares Ruxcel, openpyxl and XlsxWriter only on measurements of
the same export. Remove paired scripts, migration walkthroughs and
Compatibility notes from guides, search and navigation.

[One page](../../../../docs/benchmarks.md) contains two sections.

1. **Overview** shows export time, peak memory and XLSX size for the selected
   data type and row count. Each card shows horizontal bars and exact values
   for comparable libraries.
2. **Scaling**, below the overview, shows how one metric varies with row
   count. The selected profile, row count and values for that size appear
   beside the chart. Changing the metric preserves the selected point.

Both sections share a data profile and row count. Selecting a chart point
updates the Rows control and all three cards. The Measurements and sources
table lists time ranges and write modes. Changing Rows at the top moves
the chart marker.

Show only sizes from verified W1 measurements. Exclude demo data.

The first series, [W1](../../../../benchmarks/README.md#w1-bulk-writing),
measures the export of a prepared Python matrix to XLSX bytes. Use a
Worksheet named Data without an extra header. The Bugs sample workbook
is outside W1. Time Workbook creation, writing and retrieval of the final
bytes, including any required temporary I/O. Prepare the input and validate
the result outside the timer. Readers can choose numbers, repeated text,
unique text or mixed data and a size of 10,000 × 20 or 100,000 × 20.
Publish only comparable, verified series.

| Metric | Definition |
| --- | --- |
| Export time | Median export time and range from minimum to maximum in seconds |
| Peak memory | Peak resident memory of the process (peak RSS) in MiB |
| XLSX size | Size of the finished XLSX file in MiB |

Each chart shows one metric on a single linear scale starting at zero,
with common units. Keep the libraries in the same order throughout. Use
labels and marker shapes to distinguish series. Make numbers and units
available without hovering, even on narrow screens. Select a point by
clicking, dragging, tapping or using arrow keys. Home and End go to the
first and last available points. With reduced motion enabled, display
new values without animation.

An expandable section below the charts shows the methodology, versions,
modes, environment, verification status and a link to the source data.
Until [W1 meets the publication criteria](publishing.md#w1-publication-criteria),
show the status and methodology. For an incomplete or rejected series,
explain the omission without showing zero bars or a ranking. Exclude
internal measurements, the time to save the example to disk and demo
data from the results.

Publishing figures requires an accepted summary and permission to publish
the data. Check each point against the source by pair, profile, size,
version, mode, input and run conditions. Derive time ranges from actual
repeated runs. Never combine or average results from different Ruxcel
runs in paired experiments. A single Ruxcel series requires a confirmed
shared measurement. Otherwise, show each pair separately in the same
sections. Limit published pairs to comparisons with openpyxl and XlsxWriter
even if the source report covers more libraries. Show a series with one
point without a line. Leave gaps in lines where measurements are missing
and omit any overall ranking.

<a id="tabular-inputs"></a>
### Exporting tabular data

Readers choose a data source in Guides. Each guide shows how to install
dependencies, prepare the input and call Ruxcel, along with the result on
the sheet. These examples require no third-party XLSX libraries.

| Input | What to install | Ruxcel method | What to show |
| --- | --- | --- | --- |
| pandas DataFrame | `ruxcel[pandas]` | `Worksheet.write_dataframe` | Headers, index exclusion, a missing value in a nullable column and the MultiIndex limitation |
| Apache Arrow via PyArrow | `ruxcel[arrow]` | `Worksheet.write_dataframe` | The same columns as a Table and a RecordBatch, field order, null and the restriction on nested types |
| Polars DataFrame | `ruxcel[polars]` | `Worksheet.write_dataframe` | Column order, types and null when passed through Arrow |
| NumPy ndarray and memoryview | Ruxcel, plus NumPy for ndarray | `Worksheet.write_matrix` | A two-dimensional numeric buffer without an automatic header row. Show requirements for type, byte order and contiguity |

For DataFrame and Arrow inputs, the Coffees value for CSS gremlin (C3)
is missing. Check the first-row headers, absence of an extra index column,
coordinates, types and empty C3. For buffers, take only the numbers from
B2:C4 in the original report and compare the results in that range.
Distinguish a PyArrow Table from an Excel Table explicitly. Show dependency
installation next to each example. Follow the [adapter contract](../../excel-engine/spec.md#dataframe-adapters)
and public Python signatures.

### Visual design and implementation

- Use a graphite background `#0E100F`, lime accent `#C0FA75` and primary text
  `#F4F6F2`. Use Inter for text and JetBrains Mono for code. Illustrations
  are isometric diagrams with fine lines. The Ruxcel stack of sheets replaces
  the default Material icon. Serve fonts and the logo locally and retain
  their licenses.
- In the first version, use a single dark theme across all sections, including
  API Reference. Keep the palette, fonts, navigation and animation style
  consistent across pages. Adjust content density by section. Present methods
  and parameters compactly in API Reference. Defer the light theme.
- Selecting a cell changes highlighting and focus while preserving the
  source code.
- Shift visual focus only in response to a reader action. Confirm a copy
  only after it succeeds. On failure, select the code and show the keyboard
  shortcut for manual copying. Avoid autoplay, scroll hijacking, blurred
  code and external animation dependencies.
- Keep the static MkDocs build with Material, search and API Reference
  generation via mkdocstrings from public Python signatures and docstrings.
  Custom styles, templates and JavaScript are allowed. Reference generation
  stays independent of importing the Rust extension.
- Add interactivity to examples that are already readable. During the build,
  use the runnable source from the guide and verify preview states against
  its output.

<a id="publishing"></a>
### GitHub Pages and documentation versions

GitHub Actions builds MkDocs and publishes a single static site to GitHub
Pages. The first public build requires [site acceptance](#testing-decisions)
and [confirmed installation from PyPI](../../excel-engine/issues/42-publish-first-release-to-pypi.md).
Until then, run checks and trial builds without public deployment. The owner
retains control of package publication.

#### URLs and version selection

The following URLs are relative to the [project site root](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages).
For the Ruxcel repository on the default domain, this is `/ruxcel/`.
The [MkDocs base URL](https://www.mkdocs.org/user-guide/configuration/#site_url)
includes both the project prefix and the selected version.

| URL | Destination |
| --- | --- |
| Site root | Redirect to `latest/` |
| `latest/` | Latest verified stable release from PyPI with its actual version number |
| `0.1.0/` and subsequent numbered versions | Permanent documentation URL for a specific release, including its signatures and examples |
| `dev/` | Verified revision of `develop` with a development label and commit ID |

Show the current version and a list of available versions in the header.
Keep the same four main sections. Make the switcher accessible by keyboard
and on phones. Preserve the page and method anchor when available in the
selected version. Otherwise, open the available page without the anchor or
the selected version's home page. Search, menus, API links, fonts and
scripts work within their own version. Installation commands in the archive
specify the corresponding release. Clearly mark unreleased changes in `dev/`.

#### When the site updates

| Event | GitHub Actions behavior |
| --- | --- |
| Pull request | Check the merge candidate and build documentation without publishing |
| Update to `develop` | Repeat checks and, once Pages is enabled, update only `dev/` |
| Update to `main` | Check the final commit and verify available releases. A merge alone never advances `latest/` |
| New stable release confirmed on PyPI | Build documentation for that exact release, add its numbered URL and update `latest/` if the release is newer |
| New W1 summary approved for publication and merged into `main` | Update Benchmarks for the corresponding version and its copy in `latest/` if this is the current stable release |
| Failed check | Stop publication, show the reason in Actions and retain the previous working build |

Identify a release by matching the trusted release revision to the metadata
for the [specific version on PyPI](https://docs.pypi.org/api/json/#get-a-release).
After changes to `main` and [on a schedule](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule),
check for versions whose documentation is still unpublished. This covers
both package publication after a merge and delays in wheel availability.
If the package is unavailable, retry later. When automation is enabled,
check for a first release that has already shipped.

For stable builds, record the link between the version, release commit
and wheel checksum. Verify installation of that exact wheel from public
PyPI in a clean environment. Check example code, stubs and API against it
under the [common rules](#checks). For PR, `develop` and `main` checks, use
the wheel from the revision under test. Publish documentation only once
the wheel's link to the release revision is confirmed. A tag alone, TestPyPI,
a pre-release or a yanked release cannot advance `latest/`. Compare versions
using Python version ordering. Processing an older release late must leave
a newer `latest/` in place.

#### Version retention and recovery

- Retain verified release builds and their provenance independently of
  temporary Actions artifact lifetimes. Include all available versions in
  each deployment. Archived versions retain the API and examples for their
  own release. Changes in `dev/` leave them intact.
- Check the W1 summary against the [Benchmarks rules](#benchmarks) and the
  measured package version. An explicit `measurements_from` reference allows
  display of an accepted series from an earlier release with its version
  shown above the charts. Without its own approval or such a reference, a
  version keeps the methodology and status. W1 data neither triggers a new
  package release nor blocks publication of the main documentation.
- Send a verified static artifact to [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages).
  Exclude the internal tracker, gallery, prototypes, test figures and raw
  data lacking permission for publication. Only a separate publishing job
  in the `github-pages` environment receives deployment permissions. It never
  executes PR code.
- Publish sequentially. Before replacing the site, check that newer changes
  will survive. Rerunning with the same data must produce no duplicates.
  Check the public URLs after deployment. If deployment fails, the previous
  verified build can be redeployed.

[Build and recovery instructions](publishing.md) ·
[Pages workflow](../../../../.github/workflows/pages.yml) ·
[Publication acceptance checks](issues/46-enable-pages.md)

## Testing Decisions

Check the observable behavior of the installed package, the saved XLSX file
and interactions on the built site. The DOM structure and Workbook IR
internals may change as long as that behavior is preserved.

Acceptance requires three levels of checks. During development, run the
[docstring, example, strict build and browser checks](../../../../Makefile).

<a id="checks"></a>
### 1. API and Python example execution

- Use existing checks for docstrings, typing and the installed distribution.
  Compare public objects, properties, constructors and overloads in the
  generated HTML with the shipped declarations. Compare call semantics
  independently of signature formatting.
- Check both valid and rejected calls. Include Worksheet.write with a single
  value type and with conflicting arguments, Worksheet.write_matrix with
  and without TableSpec, Worksheet.write_dataframe, the scan_batches function
  and LoadLimits parameters. A missing overload, incorrect parameter or
  link to a missing object must fail the check.
- Run the extension when checking the installed package. Static reference
  generation must continue to work without importing it.
- During the documentation build, execute the same source used to display
  the example. Follow the existing installed wheel end-to-end tests by
  running each scenario in a separate directory with the package installed.
  For both Read and Edit, run Create first in each directory. Templates
  creates its own source workbook. An error in a script intended for
  publication stops the build. Verify that the original stays intact and
  check the template output. Compare the values of B2 and A3 with the sheet
  preview.
- Check all 17 distinct scripts across the four main guides, seven
  [additional examples](#recipes) and six integration variants. Embed
  scripts from their executable sources. Compare the code on the page
  with the executed text, check stdout and reopen the result. For properties
  that the API cannot read, use independent ZIP/XML checks following the
  installed package tests. Check styling, layout and Excel Table metadata
  in separate scenarios. For [tabular inputs](#tabular-inputs), run the
  example with the stated dependencies and compare the saved values.
  Byte-for-byte ZIP equality is unnecessary.

### 2. Site behavior in the browser

- Check navigation, search, API links and copying the complete script.
  Open Create from Home and Getting Started, compare the code with the
  sheet preview and follow Read the workbook to read the finished file.
  Base checks on visible results and the actions available to readers.
- In every [example with a sheet](#linked-preview), move from a cell to
  the code and back using a mouse, touch and keyboard. Check different
  values on the same line, the source file, substitutions, a missing value,
  the B2 offset and manual text selection.
- Test keyboard navigation, reduced motion and clipboard access denial
  at widths from 320 to 1440 px. Check that the page needs no horizontal
  scrolling. Basic examples and links on the live site must work without
  JavaScript.
- Confirm that API comparisons and migration links are absent. In Benchmarks,
  check controls, labels and chart proportions. Select a point by mouse,
  touch or keyboard and compare the values in Overview and Scaling. Before
  a summary is available in production, check the status and methodology.
  After acceptance, compare the figures with the summary. Test a missing
  series, a rejected series and differing run conditions separately. Keep
  unverified results and demo data out of HTML, the search index and site
  assets.

<a id="visual-acceptance"></a>
### 3. Visual acceptance checks for the first version

Compare Home, Getting Started, Guides, Benchmarks and API Reference on
wide and narrow screens, including the [version switcher](#publishing).
Record the viewport width and data state. Before W1, check the public
pending state and separately review the chart layout with local test
data. Keep visual test data unpublished. Wait for fonts to load and
transitions to finish. Review discrepancies, fix unintended changes and
repeat the comparison. After acceptance of the first version, regular
screenshot comparisons and baseline updates are unnecessary.

### Checking automated publishing

- Check the finished build under the project prefix. In two numbered
  versions and `dev/`, test links, search, assets, fallback from an unavailable
  section and switching versions while staying on the same method.
- Simulate a PR, both branches, a missing wheel, a repeated event, a
  pre-release, two stable releases arriving in reverse order and a W1
  update. Check which versions changed and which stayed intact. Block
  broken examples, signature discrepancies and invalid summaries from
  reaching the site.
- Use a trial build before activation. On the first run, verify the GitHub
  Pages URLs, release number, archive availability and recovery. These
  checks supplement ongoing build and site behavior checks. Screenshot
  comparison remains a one-time step for acceptance of the first version.

## Out of Scope

- Separate Concepts, Compare and Walkthrough sections and migration pages.
- Engine changes, fixes for reading bugs found during testing and new Python methods.
- Arbitrary Python execution in the browser, user workbook uploads and a server-side runtime.
- Running benchmarks, claiming library superiority and publishing unverified results.
- A light theme, editable inputs and dynamic script rewriting in the first version.
- Registering a custom domain, configuring DNS and publishing the package to PyPI from the documentation build.

## Further Notes

The W1 summary is required only to enable measurements in [Benchmarks](#benchmarks).
The [release issue](../../excel-engine/issues/42-publish-first-release-to-pypi.md)
confirms installation from public PyPI. W1 follows the [code acceptance criteria](../../benchmarks/spec.md#p5)
and [measurement publication rules](publishing.md#w1-publication-criteria).
The [issue map](map.md) lists dependencies.

See the [glossary](../../../CONTEXT.md),
[ADR 0002](../../../adr/0002-patch-opened-xlsx-packages.md),
[ADR 0005](../../../adr/0005-in-package-python-type-stubs.md),
[ADR 0006](../../../adr/0006-independent-workbook-ir-before-first-release.md)
and [ADR 0007](../../../adr/0007-writeblock-materialization.md) for terms and limitations.
