# Desktop Excel release checklist

[Prepare the package](#prepare-the-package) · [Results form](desktop-excel-results.txt) · [Tests and generators](../../../tests/e2e/installed/workbook.py)

After [automated acceptance](spec.md#testing-decisions), check the workbooks
on Windows 11 with the current version of desktop Excel. The tables list
the expected values.

## Getting started on Windows 11

Extract the archive and open `results.txt`. See `BUILD.txt` for the build.
The package contains 23 workbooks. Use copies. For each case, record any
failures, warnings or repairs, the values and any visible changes. Press
Ctrl+Alt+F9 for a full recalculation. Use Data → Refresh All to refresh
the PivotTable. Save the form, Excel output files and repair logs.

The final check requires a [source workbook with a PivotTable created in Excel](#control-workbook-with-a-pivottable-created-in-excel).
Send `excel-source.xlsx` with the first-pass results. The agent will prepare
three `native-*.xlsx` variants. The Bash commands below prepare the package
in the repository. You can skip them on Windows.

Before opening the workbooks and again after the checks, verify the original
file hashes in PowerShell from the directory containing `SHA256SUMS`. Request
a new package if any hashes differ.

```powershell
$rows = @(Get-Content -LiteralPath .\SHA256SUMS)
$names = foreach ($line in $rows) {
    if ($line -notmatch '^([a-fA-F0-9]{64})  ([a-z0-9-]+\.xlsx)$') {
        throw "Invalid manifest entry $line"
    }
    $expected, $file = $Matches[1], $Matches[2]
    $hash = Get-FileHash -LiteralPath $file -Algorithm SHA256 -ErrorAction Stop
    if ($hash.Hash -ne $expected) { throw "SHA-256 mismatch $file" }
    $file
}
if ($names.Count -ne 23 -or @($names | Sort-Object -Unique).Count -ne 23) {
    throw "Expected 23 distinct workbooks"
}
```

Keep Excel warnings and protections enabled. Do not run macros or follow
links. Compare the results before and after recalculation and after reopening.
Record skipped checks and why you skipped them. Any repair counts as a
discrepancy even if the totals match.

For the first pass, create `E46-Windows-pass1.zip` with BUILD.txt, results,
row insertion reference files, `excel-source.xlsx` and copies showing
discrepancies. After receiving the three `native-*.xlsx` workbooks, save
the updated report and evidence in `E46-Windows-pass2.zip`.

## Prepare the package

Run Bash on Linux from the root of a clean Git checkout of the revision under
test, with the wheel, NumPy and pytest installed. Set WHEEL to the absolute path
of the wheel archive and PY to the absolute path of the Python interpreter in
the installed environment. Use fresh directories for each build. Record the
base commit and the hash of the exact sources used to build the package under test.

```bash
set -eu
mkdir -p target
tests="$(mktemp -d target/e46-tests-XXXXXXXX)"
pack="$(mktemp -d target/desktop-excel-XXXXXXXX)"
"$PY" -I -m pytest -q tests/e2e/installed/*.py \
  -k 'test_desktop_ or test_excel_acceptance_' --basetemp="$tests"
find "$tests" -type f -name '*.xlsx' -exec cp -t "$pack" -- {} +
"$PY" -I scripts/prepare_zip64_samples.py "$pack"
"$PY" -I scripts/check_excel_samples.py "$pack" > "$pack/validation.txt"
cp agent_docs/tasks/excel-engine/desktop-excel-checklist.md "$pack/"
cp agent_docs/tasks/excel-engine/desktop-excel-results.txt "$pack/results.txt"
git ls-files -- Cargo.toml Cargo.lock pyproject.toml ruxcel.pyi py.typed src \
  | LC_ALL=C sort | xargs sha256sum > "$pack/sources.sha256"
{
  git rev-parse HEAD
  (cd "$pack" && sha256sum sources.sha256)
  "$PY" -I scripts/verify_installation.py "$WHEEL"
} > "$pack/BUILD.txt"
(cd "$pack" && sha256sum *.xlsx > SHA256SUMS && sha256sum -c SHA256SUMS)
(cd "$pack" && "$PY" -m zipfile -c ../"$(basename "$pack")".zip *.xlsx *.md *.txt SHA256SUMS sources.sha256)
sha256sum "$pack.zip"
printf 'Package %s\n' "$pack"
```

Expect 12 tests and 17 XLSX files. The [ZIP64 sample generator](../../../scripts/prepare_zip64_samples.py)
adds six files. Checks cover the public API, saving, reopening, formula and
layout XML, MIME types and package relationships. The input PivotTables use
synthetic OOXML. Opening without repair, recalculation and refresh require
separate verification in Excel.

## Manual test report

| Ruxcel / wheel revision | Windows 11 / build | Desktop Excel / build | Date / tester | Link to package and SHA256SUMS |
|---|---|---|---|---|
| — | — | — | — | — |

In the tables below, `—` means unchecked. Record the actual result and a link
to the file in the package for each item. Record the repair dialog text
separately and attach any repair log. File discrepancies under
[bug-fixes](../bug-fixes/map.md) before completing acceptance. After a fix,
repeat the affected checks on the new revision and keep the previous
observations. Link to the completed report from the release notes.

## Reports and PivotTables

Open each workbook separately. First record any repair dialog or refresh
notification and the actual values immediately after opening. Then run a full
formula recalculation and manually refresh the PivotTable. In a copy, change
`Report!A3` from 10 to 11, then recalculate and refresh again. Number pairs
in the table show values before and after this change.

| File | Report!A2 | Expected Report!C2 | Expected Summary!A2 | Opening | Recalculation | Refresh and source | Formatting and sorting |
|---|---:|---|---|---|---|---|---|
| `created.xlsx` | 20 | 30 → 31 | 30 → 30, plain number | — | — | N/A | — |
| `noop.xlsx` | 20 | 30 → 31 | 30 → 31 | — | — | — | — |
| `edited.xlsx` | 40 | 50 → 51 | 50 → 51 | — | — | — | — |
| `rendered.xlsx` | 50 | 60 → 61 | 60 → 61 | — | — | — | — |

- Before opening, all four workbooks contain `=SUM(A2:A3)` with a cached
  value of 30 in `Report!C2` and 30 in `Summary!A2`. In `rendered.xlsx`,
  Report!A2 comes from `{{ root.amount }}` and must be a number.
- On `Report`, check the `Sales` table in A1:A3, the Amount header, descending
  order, `TableStyleMedium2`, two decimal places in A2:A3, bold Total in
  merged cells C1:D1, a row 1 height of 24 pt, column A width of about 18
  and a frozen first row.
- In the three workbooks with PivotTables, check the descending sort indicator
  for Amount (`sortState` for A2:A3) and the A2:A3 color scale from red at 10
  to green at 40. In `created.xlsx`, the rows are physically sorted, with
  no PivotTable, `sortState` or color scale.
- On `Summary`, check that `SalesPivot` occupies A1:A2, uses the `Sales` table
  as its source and sums Amount in Total. The input cache has two records,
  20 and 10. Ruxcel output requests `refreshOnLoad=1`. Record automatic
  refresh, any Excel prompt and the manual refresh result separately.
  Verify that the source survives saving a copy.

### Control workbook with a PivotTable created in Excel

In Excel, open a separate copy of `created.xlsx`, sort Sales in descending
order again and create the color scale described above. Clear Summary!A1:A2.
Use the Sales table name as the source for a PivotTable on the existing
Summary sheet starting at A1. Add Amount only to Values, select Sum, name
the field Total and name the PivotTable SalesPivot. Save the source data
with the workbook. Verify a total of 30 after reopening. Save the source
as `excel-source.xlsx` separately from the results.

Copy the source to `$pack/excel-source.xlsx`. Run the same installed build
from the repository root. This produces three variants in a separate empty
directory for comparison with the source. For each result, the command
independently checks the ZIP, MIME types and package relationships from
the root to Sales, SalesPivot and the cache records shared by the workbook
and PivotTable, without relying on the reader. This check assumes the
standard XLSX workbook described above with one PivotTable.

```bash
native="$(mktemp -d target/e46-native-XXXXXXXX)" &&
"$PY" -I - "$pack/excel-source.xlsx" "$native" <<'PY'
import sys
from pathlib import Path
from posixpath import join, normpath, split
from xml.etree import ElementTree as XML
from zipfile import ZipFile

import ruxcel
sys.path.insert(0, str(Path("tests/e2e/installed").resolve()))
from workbook import assert_package_relationships

def check_package(path: Path) -> None:
    assert_package_relationships(path.read_bytes())
    ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    key = f"{{{ns}}}id"
    with ZipFile(path) as archive:
        types = XML.fromstring(archive.read("[Content_Types].xml"))

        def linked(owner: str, kind: str, rid: str | None = None) -> tuple[str, XML.Element]:
            folder, name = split(owner)
            rels = XML.fromstring(archive.read(join(folder, "_rels", name + ".rels")))
            matches = rels.findall(f"{{*}}Relationship[@Type='{ns}/{kind}']")
            (link,) = [item for item in matches if rid is None or item.get("Id") == rid]
            assert link.get("TargetMode", "Internal") == "Internal"
            part = normpath(join(folder, link.attrib["Target"])).lstrip("/")
            (entry,) = types.findall(f"{{*}}Override[@PartName='/{part}']")
            subtype = "sheet.main" if kind == "officeDocument" else kind
            mime = f"application/vnd.openxmlformats-officedocument.spreadsheetml.{subtype}+xml"
            assert entry.attrib["ContentType"].lower() == mime.lower(), part
            return part, XML.fromstring(archive.read(part))

        book, root = linked("", "officeDocument")
        linked(book, "styles")
        linked(book, "sharedStrings")
        sheets = {s.attrib["name"]: s.attrib[key] for s in root.findall("{*}sheets/{*}sheet")}
        report, sheet = linked(book, "worksheet", sheets["Report"])
        (table,) = sheet.findall("{*}tableParts/{*}tablePart")
        _, sales = linked(report, "table", table.attrib[key])
        assert sales.get("displayName") == "Sales" and sales.get("ref") == "A1:A3"
        summary, _ = linked(book, "worksheet", sheets["Summary"])
        output, pivot = linked(summary, "pivotTable")
        assert pivot.get("name") == "SalesPivot"
        (entry,) = root.findall("{*}pivotCaches/{*}pivotCache")
        assert entry.attrib["cacheId"] == pivot.attrib["cacheId"]
        cache, definition = linked(book, "pivotCacheDefinition", entry.attrib[key])
        assert linked(output, "pivotCacheDefinition")[0] == cache
        assert definition.get("refreshOnLoad") in ("1", "true")
        assert definition.find("{*}cacheSource/{*}worksheetSource[@name='Sales']") is not None
        _, records = linked(cache, "pivotCacheRecords", definition.attrib[key])
        assert len(records.findall("{*}r")) == 2

source, output = map(Path, sys.argv[1:])
for mode, amount in (("noop", 20), ("edited", 40), ("rendered", 50)):
    workbook = ruxcel.Workbook.open_edit(source)
    if mode == "edited":
        workbook.worksheet("Report").write("A2", number=amount)
    elif mode == "rendered":
        workbook.worksheet("Report").write("A2", text="{{ root.amount }}")
        template = ruxcel.Workbook.open_template_bytes(workbook.to_bytes())
        workbook = template.render({"amount": amount})
    path = output / f"native-{mode}.xlsx"
    workbook.save(path)
    check_package(path)
    assert ruxcel.Workbook.open_read(path).worksheet("Report").cell("A2").number == amount
    print(path)
PY
```

Repeat the report checks. Compare the source range and name, sort order,
styles, formulas, automatic refresh and sum with the Excel source. If
reading fails, save the source and the exact error.

| Workbook | Opening and formatting | C2 and Summary!A2 after recalculation and refresh | Actual values, source and sort order |
|---|---|---|---|
| `excel-source.xlsx` | — | 30 and 30 | — |
| `native-noop.xlsx` | — | 30 and 30 | — |
| `native-edited.xlsx` | — | 50 and 50 | — |
| `native-rendered.xlsx` | — | 60 and 60 | — |

## Table totals

Open each workbook without resizing the tables. Before the first save, check
that the last row is visible and the Total Row option is enabled. Verify all
numbers after recalculation. Then save a copy and reopen it.

| File | Initial dimension on Report / Fields | Opening | Visibility of A3 and A4:I4 | Totals and filter | Reopening |
|---|---|---|---|---|---|
| `totals-created.xlsx` | A1:A3 / A1:I4 | — | — | — | — |
| `totals-edited.xlsx` | A1:A3 / A1:I4 | — | — | — | — |
| `totals-rendered.xlsx` | A1:A3 / A1:I4 | — | — | — | — |

1. On `Report`, Sales has `table.ref=A1:A3`. The single row under the Amount
   header contains 5. Expect `=SUBTOTAL(109,[Amount])` to return 5 in A3.
   Change A2 to 9 and verify a total of 9. In all three workbooks, `dimension`
   includes the totals of both tables. Compare the visibility of A3 on Report
   and the entire row A4:I4 on Fields with `totals-created.xlsx`.
2. On `Fields`, check Metrics in A1:I4. H1 contains a carriage return (CR)
   between A and B, and I1 contains the literal string `A_x000D_B`. Verify that
   their totals differ. G and H refer to G2:G3 and H2:H3, respectively.
   The `@` in B is escaped. Check for formula errors and extra rows.
3. Filter Amount to show only 20. The totals row must remain visible. Clear
   the filter and check that the original totals return. Check tables without
   data rows [separately](#source-tables-without-data-rows).

| Fields | A Amount | B @Amount | C Average | D Count | E Min | F Max | G FILTER(X) | H A␍B | I A_x000D_B |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Row 2 | 10 | 100 | 2 | 4 | 9 | 5 | 6 | 8 | 10 |
| Row 3 | 20 | 300 | 8 | 3 | 3 | 12 | 7 | 9 | 9 |
| SUBTOTAL | 109 | 109 | 101 | 103 | 105 | 104 | 109 | 109 | 109 |
| Row 4 total | 30 | 400 | 5 | 2 | 3 | 12 | 13 | 17 | 19 |
| Only 20 | 20 | 300 | 8 | 1 | 3 | 12 | 7 | 9 | 9 |

## Source tables without data rows

Open both workbooks. Immediately record whether Excel resized the tables,
added rows or repaired package parts. Compare with copies after recalculating,
saving and reopening.

| File | Report A1:A1 | Report C1 | Fields A1:B2 | Style of both tables | SalesPivot source |
|---|---|---|---|---|---|
| `empty-source.xlsx` | Sales | before | Metrics | TableStyleMedium2 | Sales |
| `empty-edited.xlsx` | Orders | after | Results | TableStyleDark2 | Orders |

On Report, A1 contains Amount. On Fields, the headers are Amount and Blank,
and row 2 is the totals row. A2 contains `=6*7` and returns 42, B2 is blank
and A4 contains `keep`. Summary contains SalesPivot in A1:A2 with the field
Total, an initial value of 0 and an empty cache. Record refresh results on
opening and after a manual refresh. In a copy, expand the table on Report
to A1:A2, enter 7 in A2, refresh the PivotTable and verify a sum of 7.
Record any differences between the two workbooks.

## Text and Boolean values

On Report in `source-values.xlsx` and `edited-values.xlsx`, check A2 for
`0012` with leading zeros and A3 for the text `=A1+B1`. Both cells contain
text. B2 and B3 contain FALSE and TRUE. C2 and C3 contain `=NOT(B2)` and
`=NOT(B3)`. Expect TRUE and FALSE after recalculation. D2 is 1 in the source
workbook and 2 after editing. In a copy, set B2 to TRUE and verify that
C2 = FALSE. Check the text, values and formulas after reopening.

## Small ZIP64 samples

Open all three files in each row. Check that Excel opens them without repair,
Data!A1 is bold with two decimal places, B1 contains `=A1*2`, C1 shows the
`#N/A` error and D1 contains the expected text. Change A1 in a copy,
recalculate and check B1. Record each file's result separately in `results.txt`.

| Control | ZIP64 part | ZIP64 part and central directory | D1 | A1 | B1 |
|---|---|---|---|---|---|
| `zip32-new.xlsx` | `zip64-part-new.xlsx` | `zip64-directory-new.xlsx` | new | 10 → 11 | 20 → 22 |
| `zip32-edited.xlsx` | `zip64-part-edited.xlsx` | `zip64-directory-edited.xlsx` | edited | 21 → 22 | 42 → 44 |

The ZIP64 variants were created by forcing ZIP64 when repacking the final
parts. These samples test archive structure on Windows 11. They cannot
establish support for large files or compatibility with Excel for Mac.

## Inserting a whole row

In `before-insert-N.xlsx`, the `Sales Data` sheet contains 10, 20 and 30 in
B3:B5, Group in C3, one `https://example.com` hyperlink displaying Details
in D3:D5 and End in B7. The first five rows and column A are frozen.
`Summary!A1` contains `=SUM('Sales Data'!$B$3:$B$5)` and A2 contains
`='Sales Data'!B3+'Sales Data'!$B4+'Sales Data'!B$5`.

**Excel reference files.** For each row in the table, open a fresh copy
of the input without repair, select the entire row N and insert one row
before it. Save as `excel-insert-N.xlsx`, or `excel-insert-4-merge.xlsx`
for insertion inside a merge. Record how you handled any Excel warnings.
Record the actual coordinates and both formulas before comparing with Ruxcel.
If necessary, compare `mergeCell@ref`, `hyperlink@ref` and its target in
`.rels`, `pane` and the `f` elements on Summary in the saved copies.
You need not open the link in a browser.

| Input / action in Excel | Opening, insertion and End | Merge | Hyperlink, target and D4 text | Freeze panes | Both formulas and values | Reference / discrepancy |
|---|---|---|---|---|---|---|
| `before-insert-1.xlsx` before row 1 | — | — | — | — | — | — |
| `before-insert-4.xlsx` before row 4 without a merge | — | no merge | — | — | — | — |
| `before-insert-1.xlsx` before row 4 inside C3:C5 | — | — | — | — | — | — |
| `before-insert-7.xlsx` before row 7 | — | — | — | — | — | — |

**Ruxcel results for comparison.** Open each `after-*.xlsx` workbook and
compare it with its reference file. Verify that End is visible in B8 after
insertion and after reopening both copies. The sheet `dimension` is `B1:D7`
before insertion, `B2:D8` after insertion before row 1 and `B1:D8` after
insertion before row 4 or 7. The table shows the `Sales Data` references
in the `Summary` formulas. The inserted cell in column B is blank and the
original numbers remain intact. Both results should be 60 after recalculation.
Also check that both change to 61 when you replace 10 with 11.

In `after-insert-4.xlsx`, compare how D4 looks with the Excel reference
before saving and after reopening. In the XML, D4 has a style but no value,
and the hyperlink spans D3:D6. Record whether the cell appears blank or shows
a URL or other text. Check that the link range and target remain intact.
In openpyxl 3.1.5, normal reads substitute the URL and streaming reads
return `None`. Excel behavior has yet to be verified.

| Ruxcel result | Merge | Link | Frozen rows / first visible cell | A1, SUM range | A2, three references | Comparison with Excel |
|---|---|---|---|---|---|---|
| `after-insert-1.xlsx` | C4:C6 | D4:D6 | 6 / B7 | `$B$4:$B$6` | `B4, $B5, B$6` | — |
| `after-insert-4.xlsx` | none | D3:D6 | 6 / B7 | `$B$3:$B$6` | `B3, $B5, B$6` | — |
| `after-insert-7.xlsx` | C3:C5 | D3:D5 | 5 / B6 | `$B$3:$B$5` | `B3, $B4, B$5` | — |
| Before row 4 inside C3:C5 | `insert_rows(4)` raises `ValueError` and produces no output workbook | — | — | — | — | — |

For insertion inside C3:C5, compare the rejection with how Excel handles
the operation. If they differ, keep the input and links to the reference
files and report the discrepancy. Check the result against the
[insertion contract](spec.md) and record discrepancies.
