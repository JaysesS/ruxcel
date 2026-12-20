from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest
from workbook import (
    assert_desktop_bindings,
    assert_formula_xml,
    assert_no_header_or_filter,
    assert_package_relationships,
    desktop_pivot,
    open_table_without_header_row,
    replace_sheet_xml,
    replace_zip_part,
    separate_sales_pivot_caches,
    table_parts,
    table_workbook,
)

import ruxcel

TABLE = "xl/tables/table1.xml"
SHEET = "xl/worksheets/sheet1.xml"


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("operation", ["write_matrix", "write_dataframe", "add_table"])
@pytest.mark.parametrize("header", ["Value", "FILTER(X)", "a\rb"])
@pytest.mark.parametrize("totals", [False, True], ids=["header", "header-totals"])
def test_table_creation_requires_data_row(
    opened: bool, operation: str, header: str, totals: bool
) -> None:
    # Arrange
    workbook = table_workbook(opened)
    sheet = workbook.worksheet("Report")
    if operation != "write_dataframe":
        sheet.write("A1", text=header if operation == "add_table" else "keep")
    sheet.cell("A1").patch_style(ruxcel.Style(number_format="0.000"))
    sheet.write_matrix("A2", [[None if totals else "below", 42], ["keep", 7]])
    spec = ruxcel.TableSpec(header_first_row=True, totals={header: "sum"} if totals else None)
    address = "A1:A1" if operation == "add_table" else "A1"

    # Act / Assert
    if operation == "write_matrix":
        with pytest.raises(ValueError, match=rf"{operation}: Report!{address}: .*data row"):
            sheet.write_matrix(address, [[header]], table=spec)
    elif operation == "add_table":
        with pytest.raises(ValueError, match=rf"{operation}: Report!{address}: .*data row"):
            sheet.add_table(address, spec)
    else:
        arrow = pytest.importorskip("pyarrow")
        frame = arrow.table({header: arrow.array([], type=arrow.int64())})
        with pytest.raises(ValueError, match=rf"{operation}: Report!{address}: .*data row"):
            sheet.write_dataframe(address, frame, table=spec)
    with pytest.raises(ValueError, match="commit"):
        sheet.insert_rows(1)

    # Act
    workbook.commit()
    saved = workbook.to_bytes()

    # Assert
    parts = table_parts(saved)
    assert [name for name in parts if name.startswith("xl/tables/")] == [TABLE]
    assert ElementTree.fromstring(parts[TABLE]).get("ref") == "D1:D2"
    assert ElementTree.fromstring(parts[SHEET]).find(".//{*}f") is None
    for current in sheet, ruxcel.Workbook.open_read_bytes(saved).worksheet("Report"):
        assert [table.name for table in current.tables()] == ["Stock"]
        assert current.cell("D2").value == "Books"
        assert current.cell("A1").style.number_format == "0.000"
        if operation == "write_dataframe":
            assert current.cell("A1").type is ruxcel.CellType.EMPTY
        else:
            assert current.cell("A1").value == (header if operation == "add_table" else "keep")
        assert current.cell("A2").value == ("" if totals else "below")
        assert current.cell("A3").value == "keep"
        assert current.cell("B2").number == 42


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_empty_frame_needs_data_only_for_table(opened: bool) -> None:
    # Arrange
    arrow = pytest.importorskip("pyarrow")
    frame = arrow.table({"Value": arrow.array([], type=arrow.int64())})
    workbook = table_workbook(opened)
    sheet = workbook.worksheet("Report")

    # Act / Assert
    with pytest.raises(ValueError, match=r"write_dataframe: Report!A1: .*data row"):
        sheet.write_dataframe("A1", frame, table=ruxcel.TableSpec(headers=["Override"]))

    # Act
    sheet.write_dataframe("B1", frame)
    restored = ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report")

    # Assert
    for current in sheet, restored:
        assert current.cell("A1").type is ruxcel.CellType.EMPTY
        assert current.cell("B1").value == "Value"
        assert current.cell("B2").type is ruxcel.CellType.EMPTY


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("totals", [None, {"FILTER(X)": "sum"}], ids=["header", "header-totals"])
def test_table_cannot_shrink_to_zero_data_rows(opened: bool, totals: dict[str, str] | None) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    spec = ruxcel.TableSpec(name="Items", header_first_row=True, totals=totals)
    sheet.write_matrix("A1", [["FILTER(X)"], [None]], table=spec)
    sheet.cell("A2").patch_style(ruxcel.Style(number_format="0.000"))
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")
    table = sheet.table("Items")
    requested = table.spec
    requested.range = "A1:A2" if totals else "A1:A1"
    requested.name = "Changed"
    sheet.write_matrix("B2", [["pending"]])

    # Act / Assert
    with pytest.raises(ValueError, match=rf"apply_spec: Report!{requested.range}: .*data row"):
        table.apply_spec(requested)
    with pytest.raises(ValueError, match="commit"):
        sheet.insert_rows(1)

    # Act
    saved = workbook.to_bytes()

    # Assert
    expected_range = "A1:A3" if totals else "A1:A2"
    parts = table_parts(saved)
    assert ElementTree.fromstring(parts[TABLE]).get("ref") == expected_range
    xml = ElementTree.fromstring(parts[SHEET])
    assert [f.text for f in xml.findall(".//{*}f")] == (["SUBTOTAL(109,A2:A2)"] if totals else [])
    for current in sheet, ruxcel.Workbook.open_read_bytes(saved).worksheet("Report"):
        assert current.table("Items").spec.range == expected_range
        assert current.table("Items").spec.totals == totals
        assert current.cell("A2").type is ruxcel.CellType.EMPTY
        assert current.cell("A2").style.number_format == "0.000"
        assert current.cell("B2").value == "pending"


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_table_accepts_a_blank_body_and_a_single_row_with_explicit_headers(opened: bool) -> None:
    # Arrange
    workbook = table_workbook(opened)
    sheet = workbook.worksheet("Report")
    sheet.write("A1", number=7)
    workbook.commit()

    # Act
    sheet.add_table("A1:A1", ruxcel.TableSpec(name="Items", headers=["Value"]))
    codes = ruxcel.TableSpec(name="Codes", header_first_row=True)
    sheet.write_matrix("B1", [["Code"], [None]], table=codes)
    restored = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes()).worksheet("Report")

    # Assert
    for current in sheet, restored:
        assert current.table("Items").spec.range == "A1:A2"
        assert current.cell("A1").value == "Value"
        assert current.cell("A2").number == 7
        assert current.table("Codes").spec.range == "B1:B2"
        assert current.cell("B2").type is ruxcel.CellType.EMPTY


def test_headerless_table_counts_first_row_as_data() -> None:
    # Arrange
    workbook = open_table_without_header_row()
    table = workbook.worksheet("Report").table("Items")
    spec = table.spec
    spec.range = "A2:A2"

    # Act
    table.apply_spec(spec)
    saved = workbook.to_bytes()

    # Assert
    assert assert_no_header_or_filter(table_parts(saved)).get("ref") == "A2:A2"
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    assert restored.cell("A2").number == 5
    assert restored.cell("A3").number == 6


def _empty_source(total: str = "none") -> bytes:
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    totals: dict[str, ruxcel.Formula | str] = {
        "formula": ruxcel.Formula("=6*7", 42),
        "label": "Total",
    }
    spec = ruxcel.TableSpec(headers=["Value"], name="Items")
    sheet.write_matrix("A1", [[totals.get(total)]], table=spec)
    sheet.write("C1", formula="=COUNTA(Items[Value])")
    sheet.write("A3", text="below")

    def remove_body(xml: str) -> str:
        xml = xml.replace('<autoFilter ref="A1:A2"/>', "")
        if total == "none":
            return xml.replace('ref="A1:A2"', 'ref="A1:A1"')
        attribute = 'totalsRowLabel="Total"' if total == "label" else 'totalsRowFunction="sum"'
        return (
            xml.replace('totalsRowShown="0"', 'totalsRowShown="1"')
            .replace('totalsRowCount="0"', 'totalsRowCount="1"')
            .replace('name="Value"', f'name="Value" {attribute}')
        )

    return replace_zip_part(workbook.to_bytes(), TABLE, remove_body)


@pytest.mark.parametrize("reference", ["A1:A1", "A1"])
def test_headerless_source_with_only_a_total_preserves_its_formula(reference: str) -> None:
    # Arrange
    data = replace_zip_part(
        _empty_source("missing"),
        TABLE,
        lambda xml: xml.replace('ref="A1:A2"', f'ref="{reference}" headerRowCount="0"'),
    )
    data = replace_sheet_xml(
        data,
        lambda xml: xml.replace(
            '<c r="A1" t="s"><v>0</v></c>', '<c r="A1"><f>6*7</f><v>42</v></c>'
        ),
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    table = workbook.worksheet("Report").table("Items")
    spec = table.spec
    spec.name = "Stock"

    # Act
    table.apply_spec(table.spec)
    table.apply_spec(spec)
    spec.sort_by = [ruxcel.SortKey("Value")]

    # Act / Assert
    with pytest.raises(ValueError, match="data row"):
        table.apply_spec(spec)

    # Assert
    saved = workbook.to_bytes()
    xml = assert_no_header_or_filter(table_parts(saved))
    assert xml.get("totalsRowCount") == "1"
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    assert restored.table("Stock").spec.range == "A1:A1"
    assert restored.cell("A1").formula.expression == "=6*7"
    assert restored.cell("A1").formula.cached_value == 42


@pytest.mark.parametrize("total", ["none", "missing", "formula", "label"])
@pytest.mark.parametrize("action", ["save", "edit", "reapply", "rename", "style"])
def test_empty_source_table_preserves_totals(total: str, action: str) -> None:
    # Arrange
    data = _empty_source(total)
    original = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Report")
    table = sheet.table("Items")
    spec = table.spec
    if action == "rename":
        spec.name = "Stock"
    if action == "style":
        spec.style = "TableStyleDark2"

    # Act
    if action == "edit":
        sheet.write("B2", number=10)
    if action in ("reapply", "rename", "style"):
        table.apply_spec(spec)
    saved = workbook.to_bytes()

    # Assert
    expected_range = "A1:A1" if total == "none" else "A1:A2"
    totals_by_mode: dict[str, dict[str, str] | None] = {"none": None, "label": {}}
    expected_totals = totals_by_mode.get(total, {"Value": "sum"})
    assert original.table("Items").spec.range == expected_range
    assert original.table("Items").spec.totals == expected_totals
    parts = table_parts(saved)
    xml = ElementTree.fromstring(parts[TABLE])
    expected_name = "Stock" if action == "rename" else "Items"
    assert xml.get("displayName") == xml.get("name") == expected_name
    assert xml.get("ref") == expected_range
    assert xml.find("{*}autoFilter") is None
    column = xml.find(".//{*}tableColumn")
    assert column is not None
    assert column.get("name") == "Value"
    assert column.get("totalsRowFunction") == ("sum" if total in ("formula", "missing") else None)
    assert column.get("totalsRowLabel") == ("Total" if total == "label" else None)
    root = ElementTree.fromstring(parts[SHEET])
    assert root.findtext(".//{*}c[@r='A2']/{*}f") == ("6*7" if total == "formula" else None)
    for current in sheet, ruxcel.Workbook.open_edit_bytes(saved).worksheet("Report"):
        restored = current.table(expected_name).spec
        assert restored.range == expected_range
        assert restored.headers == ["Value"]
        assert restored.style == spec.style
        assert restored.totals == expected_totals
        assert current.cell("A1").value == "Value"
        assert current.cell("A3").value == "below"
        if action == "edit":
            assert current.cell("B2").number == 10
        if total == "formula":
            assert current.cell("A2").formula.expression == "=6*7"
            assert current.cell("A2").formula.cached_value == 42
        elif total == "label":
            assert current.cell("A2").value == "Total"
        else:
            assert current.cell("A2").type is ruxcel.CellType.EMPTY


@pytest.mark.parametrize("change", ["range", "headers", "formats", "totals", "remove", "sort"])
def test_empty_source_table_rejects_structural_edits_atomically(change: str) -> None:
    # Arrange
    source = _empty_source("formula" if change == "remove" else "none")
    workbook = ruxcel.Workbook.open_edit_bytes(source)
    sheet = workbook.worksheet("Report")
    table = sheet.table("Items")
    before = table_parts(workbook.to_bytes())
    spec = table.spec
    spec.name = "Stock"
    if change == "range":
        spec.range = "B1:B1"
    elif change == "headers":
        spec.headers = ["Count"]
    elif change == "formats":
        spec.column_formats = {"Value": "0.00"}
    elif change == "sort":
        spec.sort_by = [ruxcel.SortKey("Value")]
    else:
        spec.totals = None if change == "remove" else {"Value": "sum"}

    # Act / Assert
    with pytest.raises(ValueError, match=rf"apply_spec: Report!{spec.range}: .*data row"):
        table.apply_spec(spec)

    # Assert
    assert table.name == "Items"
    assert table_parts(workbook.to_bytes()) == before
    assert sheet.cell("C1").formula.expression == "=COUNTA(Items[Value])"


@pytest.mark.parametrize("value", [None, 42], ids=["blank", "number"])
def test_empty_source_table_expands_to_one_data_row(value: int | None) -> None:
    # Arrange
    workbook = ruxcel.Workbook.open_edit_bytes(_empty_source())
    sheet = workbook.worksheet("Report")
    sheet.write_matrix("A2", [[value]])
    table = sheet.table("Items")
    spec = table.spec
    spec.range = "A1:A2"
    spec.column_formats = {"Value": "0.00"}

    # Act
    table.apply_spec(spec)
    restored = ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report")

    # Assert
    assert restored.table("Items").spec.range == "A1:A2"
    assert restored.cell("A2").value == ("" if value is None else "42")
    assert restored.cell("A2").style.number_format == "0.00"
    assert restored.cell("A3").value == "below"


def test_empty_source_table_can_be_deleted() -> None:
    # Arrange
    workbook = ruxcel.Workbook.open_edit_bytes(_empty_source("formula"))
    sheet = workbook.worksheet("Report")

    # Act
    sheet.table("Items").delete()
    saved = workbook.to_bytes()

    # Assert
    assert TABLE not in table_parts(saved)
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    assert restored.tables() == []
    assert restored.cell("A1").type is restored.cell("A2").type is ruxcel.CellType.EMPTY
    assert restored.cell("A3").value == "below"


def test_empty_pivot_source_rename_updates_both_caches() -> None:
    # Arrange
    data = replace_zip_part(
        separate_sales_pivot_caches(),
        TABLE,
        lambda xml: xml.replace('ref="A1:A2"', 'ref="A1:A1"'),
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    table = workbook.worksheet("Report").table("Sales")
    spec = table.spec
    spec.name = "Stock"
    spec.totals = {"Sales": "sum"}

    # Act / Assert
    with pytest.raises(ValueError, match="data row"):
        table.apply_spec(spec)
    assert table.name == "Sales"
    _assert_caches(workbook.to_bytes(), "sales")

    # Act
    spec.totals = None
    table.apply_spec(spec)
    spec.range = "A1:A2"

    # Act / Assert
    with pytest.raises(ValueError, match="Pivot source"):
        table.apply_spec(spec)
    with pytest.raises(ValueError, match="Pivot source"):
        table.delete()

    # Assert
    saved = workbook.to_bytes()
    _assert_caches(saved, "Stock")
    restored = ruxcel.Workbook.open_edit_bytes(saved).worksheet("Report")
    assert restored.table("Stock").spec.range == "A1:A1"
    assert restored.cell("A2").number == 1


def _assert_caches(data: bytes, name: str) -> None:
    assert_package_relationships(data)
    with ZipFile(BytesIO(data)) as archive:
        for index in (1, 2):
            part = f"xl/pivotCache/pivotCacheDefinition{index}.xml"
            source = ElementTree.fromstring(archive.read(part)).find(".//{*}worksheetSource")
            assert source is not None
            assert source.get("name") == name


def _desktop_empty_source() -> bytes:
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    style = "TableStyleMedium2"
    sales = ruxcel.TableSpec(name="Sales", headers=["Amount"], style=style)
    report.write_matrix("A1", [[None]], table=sales)
    report.set_column_width("A", 18)
    report.write("C1", text="before")
    workbook.add_worksheet("Summary").write_column("A1", ["Total", 0])
    fields = workbook.add_worksheet("Fields")
    metrics = ruxcel.TableSpec(name="Metrics", headers=["Amount", "Blank"], style=style)
    fields.write_matrix("A1", [[ruxcel.Formula("=6*7", 42), None]], table=metrics)
    fields.set_column_width("A", 18)
    fields.set_column_width("B", 18)
    fields.write("A4", text="keep")

    # Construct the source directly in OOXML. The public API forbids creating
    # empty tables and only preserves existing custom totals.
    data = replace_zip_part(
        workbook.to_bytes(), TABLE, lambda xml: xml.replace('ref="A1:A2"', 'ref="A1:A1"')
    )
    data = replace_zip_part(
        data,
        "xl/tables/table2.xml",
        lambda xml: (
            xml.replace('totalsRowShown="0"', 'totalsRowShown="1"')
            .replace('totalsRowCount="0"', 'totalsRowCount="1"')
            .replace('<autoFilter ref="A1:B2"/>', '<autoFilter ref="A1:B1"/>')
            .replace(
                'name="Amount"/>',
                'name="Amount" totalsRowFunction="custom">'
                "<totalsRowFormula>6*7</totalsRowFormula></tableColumn>",
            )
        ),
    )
    data = replace_zip_part(
        desktop_pivot(data),
        "xl/pivotCache/pivotCacheDefinition1.xml",
        lambda xml: xml.replace('recordCount="2"', 'recordCount="0"').replace(
            '<sharedItems containsSemiMixedTypes="0" containsString="0" containsNumber="1" '
            'containsInteger="1" minValue="10" maxValue="20"/>',
            '<sharedItems count="0" containsString="0" containsSemiMixedTypes="0"/>',
        ),
    )
    return replace_zip_part(
        data,
        "xl/pivotCache/pivotCacheRecords1.xml",
        lambda xml: xml.replace('count="2"><r><n v="20"/></r><r><n v="10"/></r>', 'count="0">'),
    )


def _assert_empty_desktop_file(data: bytes, *, edited: bool) -> None:
    name = "Orders" if edited else "Sales"
    totals = "Results" if edited else "Metrics"
    style = "TableStyleDark2" if edited else "TableStyleMedium2"
    book = ruxcel.Workbook.open_read_bytes(data)
    report = book.worksheet("Report")
    fields = book.worksheet("Fields")
    assert report.cell("A1").value == "Amount"
    assert report.cell("A2").type is ruxcel.CellType.EMPTY
    assert report.cell("C1").value == ("after" if edited else "before")
    assert report.table(name).spec.range == "A1:A1"
    assert report.table(name).spec.style == fields.table(totals).spec.style == style
    assert fields.table(totals).spec.range == "A1:B2"
    assert fields.table(totals).spec.headers == ["Amount", "Blank"]
    assert fields.table(totals).spec.totals == {"Amount": "custom"}
    assert fields.cell("A2").formula.expression == "=6*7"
    assert fields.cell("A2").formula.cached_value == 42
    assert fields.cell("B2").type is ruxcel.CellType.EMPTY
    assert fields.cell("A4").value == "keep"
    assert book.worksheet("Summary").cell("A2").number == 0
    assert_package_relationships(data)
    with ZipFile(BytesIO(data)) as archive:
        assert archive.testzip() is None
        assert len(archive.namelist()) == len(set(archive.namelist()))
        assert_desktop_bindings(
            archive, ("Report", "Summary", "Fields"), tables=2, pivot=True, table_sheets=(1, 3)
        )
        table = ElementTree.fromstring(archive.read(TABLE))
        assert table.get("displayName") == name
        assert table.get("ref") == "A1:A1"
        assert table.find("{*}autoFilter[@ref='A1:A1']") is not None
        assert table.find(".//{*}sortState") is None
        table = ElementTree.fromstring(archive.read("xl/tables/table2.xml"))
        assert table.get("displayName") == totals
        assert table.get("ref") == "A1:B2"
        assert table.get("totalsRowCount") == table.get("totalsRowShown") == "1"
        assert table.find("{*}autoFilter[@ref='A1:B1']") is not None
        assert table.findtext(".//{*}totalsRowFormula") == "6*7"
        sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet3.xml"))
        assert_formula_xml(sheet, "A2", "6*7", "n", "42")
        assert sheet.find(".//{*}c[@r='B2']/{*}f") is None
        cache = ElementTree.fromstring(archive.read("xl/pivotCache/pivotCacheDefinition1.xml"))
        records = ElementTree.fromstring(archive.read("xl/pivotCache/pivotCacheRecords1.xml"))
        assert cache.get("recordCount") == records.get("count") == "0"
        assert not records.findall("{*}r")
        assert cache.find(f".//{{*}}worksheetSource[@name='{name}']") is not None
        field = cache.find("{*}cacheFields/{*}cacheField[@name='Amount']/{*}sharedItems")
        assert field is not None
        assert field.get("count") == "0"
        if edited:
            assert cache.get("refreshOnLoad") == "1"
        pivot = ElementTree.fromstring(archive.read("xl/pivotTables/pivotTable1.xml"))
        assert pivot.get("cacheId") == "1"
        assert pivot.get("name") == "SalesPivot"
        assert pivot.find("{*}location[@ref='A1:A2']") is not None
        assert pivot.find(".//{*}dataField[@fld='0'][@subtotal='sum']") is not None


def test_desktop_empty_tables(tmp_path: Path) -> None:
    # Arrange
    source = tmp_path / "empty-source.xlsx"
    source.write_bytes(_desktop_empty_source())
    workbook = ruxcel.Workbook.open_edit(source)
    edited = tmp_path / "empty-edited.xlsx"

    # Act
    workbook.worksheet("Report").write("C1", text="after")
    for sheet, old, new in (("Report", "Sales", "Orders"), ("Fields", "Metrics", "Results")):
        table = workbook.worksheet(sheet).table(old)
        spec = table.spec
        spec.name = new
        spec.style = "TableStyleDark2"
        table.apply_spec(spec)
    workbook.save(edited)

    # Assert
    _assert_empty_desktop_file(source.read_bytes(), edited=False)
    _assert_empty_desktop_file(edited.read_bytes(), edited=True)
    _assert_empty_desktop_file(workbook.to_bytes(), edited=True)
