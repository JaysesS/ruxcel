from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest
from workbook import _replace_sheet_xml, assert_package_relationships

import ruxcel


def _report(rows: str) -> bytes:
    workbook = ruxcel.Workbook.new()
    style = ruxcel.Style(number_format="yyyy-mm-dd")
    workbook.add_worksheet("Report").write("A1", text="shared", style=style)
    sheet = (
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"<sheetData>{rows}</sheetData></worksheet>"
    )
    return _replace_sheet_xml(workbook.to_bytes(), lambda _: sheet)


def _open(source: bytes | Path) -> tuple[ruxcel.ReadWorkbook, ruxcel.Workbook, ruxcel.Workbook]:
    if isinstance(source, bytes):
        return (
            ruxcel.Workbook.open_read_bytes(source),
            ruxcel.Workbook.open_edit_bytes(source),
            ruxcel.Workbook.open_template_bytes(source).render({}),
        )
    return (
        ruxcel.Workbook.open_read(source),
        ruxcel.Workbook.open_edit(source),
        ruxcel.Workbook.open_template(source).render({}),
    )


def _scan(source: bytes | Path, config: ruxcel.BatchConfig) -> list[tuple[ruxcel.BatchCell, ...]]:
    with ruxcel.scan_batches(source, sheet="Report", config=config) as batches:
        return [row for batch in batches for row in batch.rows]


def _cells(data: bytes) -> dict[str, ElementTree.Element]:
    assert_package_relationships(data)
    with ZipFile(BytesIO(data)) as archive:
        assert archive.testzip() is None
        root = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    return {cell.attrib["r"]: cell for cell in root.findall("{*}sheetData/{*}row/{*}c")}


_TEXT = [
    ("<v>0012</v>", "0012"),
    ("<v>12.50</v>", "12.50"),
    ("<v>1E5</v>", "1E5"),
    ("<v>TRUE</v>", "TRUE"),
    ("<v>false</v>", "false"),
    ("<v>=A1+B1</v>", "=A1+B1"),
    ("<v> 0012 </v>", " 0012 "),
    ("<v>   </v>", "   "),
    ("<v> </v>", " "),
    ("<v>A&amp;<![CDATA[<Б> &amp; _x005F_]]>x0041_&#65;_x0042_</v>", "A&<Б> &amp; _x0041_AB"),
    ("<v/>", ""),
    ("<v></v>", ""),
    ("", None),
    (None, None),
]


def _cell(address: str, kind: str, value: str | None, style: str) -> str:
    end = "/>" if value is None else f">{value}</c>"
    return f'<c r="{address}" t="{kind}"{style}{end}'


def _assert_text(source: bytes | Path, styled: bool) -> None:
    sheets = [book.worksheet("Report") for book in _open(source)]
    scans = [_scan(source, ruxcel.BatchConfig(end_column="H", metadata=m)) for m in (False, True)]
    for row, (_, expected) in enumerate(_TEXT, 1):
        cells = [sheet.cell(f"E{row}") for sheet in sheets]
        for cell in cells:
            assert cell.style.number_format == ("yyyy-mm-dd" if styled else "General")
        streamed = [scan[row - 1][4] for scan in scans]
        views: tuple[ruxcel.Cell | ruxcel.BatchCell, ...] = (*cells, *streamed)
        for current in views:
            kind = ruxcel.CellType.EMPTY if expected is None else ruxcel.CellType.TEXT
            assert current.type is kind
            assert current.value == (expected or "")

    for sheet in sheets:
        assert sheet.cell("A1").type is ruxcel.CellType.NUMBER
        assert sheet.cell("A1").number == 0
        assert sheet.cell("B1").value == "shared"
        assert sheet.cell("C1").value == "inline"
        assert sheet.cell("D1").formula.cached_value == "0012"
    for scan in scans:
        number, shared, inline, formula = scan[0][:4]
        assert number.type is ruxcel.CellType.NUMBER
        assert number.number == 0
        assert shared.value == "shared"
        assert inline.value == "inline"
        assert formula.cached_value == "0012"


@pytest.mark.parametrize("styled", [False, True])
@pytest.mark.parametrize("edit", [False, True])
def test_source_text_round_trip(tmp_path: Path, styled: bool, edit: bool) -> None:
    # Arrange
    controls = (
        '<c r="A1"><v>0</v></c>'
        '<c r="B1" t="s"><v>0</v></c>'
        '<c r="C1" t="inlineStr"><is><t>inline</t></is></c>'
        '<c r="D1" t="str"><f>"0012"</f><v>0012</v></c>'
    )
    style = ' s="1"' if styled else ""
    rows = []
    for row, (value, _) in enumerate(_TEXT, 1):
        text = _cell(f"E{row}", "str", value, style)
        end = f'<c r="H{row}"><v>1</v></c>'
        rows.append(f'<row r="{row}">{controls if row == 1 else ""}{text}{end}</row>')
    data = _report("".join(rows))
    path = tmp_path / "report.xlsx"
    path.write_bytes(data)
    output = tmp_path / "saved.xlsx"

    # Act
    book = ruxcel.Workbook.open_edit(path)
    if edit:
        book.worksheet("Report").write("F1", number=23)
    saved = book.to_bytes()
    book.save(output)
    rendered = ruxcel.Workbook.open_template_bytes(data).render({}).to_bytes()

    # Assert
    for source in (path, data, saved, output, rendered):
        _assert_text(source, styled)
    assert path.read_bytes() == data
    original = _cells(data)
    for result in (saved, output.read_bytes(), rendered):
        cells = _cells(result)
        for row, (_, expected) in enumerate(_TEXT, 1):
            address = f"E{row}"
            cell = cells[address]
            assert cell.find("{*}f") is None
            assert cell.get("t") == "str"
            assert cell.get("s") == original[address].get("s")
            assert (cell.find("{*}v") is None) is (expected is None)
            assert cell.findtext("{*}v") == original[address].findtext("{*}v")


def test_source_text_supplies_link_label() -> None:
    # Arrange
    data = _report('<row r="1"><c r="A1" t="str"><v>0012</v></c></row>')
    links = '<hyperlinks><hyperlink ref="A1" location="Report!B1"/></hyperlinks>'
    data = _replace_sheet_xml(
        data, lambda xml: xml.replace("</worksheet>", links + "</worksheet>")
    )

    # Act
    cells = [book.worksheet("Report").cell("A1") for book in _open(data)]
    linked = _scan(data, ruxcel.BatchConfig(end_column="A", metadata=True))[0][0]
    plain = _scan(data, ruxcel.BatchConfig(end_column="A"))[0][0]

    # Assert
    views: tuple[ruxcel.Cell | ruxcel.BatchCell, ...] = (*cells, linked)
    for cell in views:
        assert cell.type is ruxcel.CellType.LINK
        assert cell.link.url == "Report!B1"
        assert cell.link.display_text == "0012"
    assert plain.type is ruxcel.CellType.TEXT
    assert plain.value == "0012"


_FLAGS = [
    ("<v>false</v>", False),
    ("<v>true</v>", True),
    ("<v>0</v>", False),
    ("<v>1</v>", True),
    ("<v> FALSE </v>", False),
    ("<v>TrUe</v>", True),
    ("<v> 0 </v>", False),
    ("<v>\t<![CDATA[TrUe]]>\n</v>", True),
    ("<v>&#13;f<![CDATA[al]]>s&#101;&#10;</v>", False),
    ("<v/>", ""),
    ("<v></v>", ""),
    ("<v> \t\r\n</v>", ""),
    ("", None),
    (None, None),
]


def _assert_flags(source: bytes | Path) -> None:
    sheets = [book.worksheet("Report") for book in _open(source)]
    scans = [_scan(source, ruxcel.BatchConfig(end_column="G", metadata=m)) for m in (False, True)]
    for row, (_, expected) in enumerate(_FLAGS, 1):
        cells = [sheet.cell(f"F{row}") for sheet in sheets]
        for cell in cells:
            assert cell.style.number_format == "yyyy-mm-dd"
        streamed = [scan[row - 1][5] for scan in scans]
        views: tuple[ruxcel.Cell | ruxcel.BatchCell, ...] = (*cells, *streamed)
        for current in views:
            if isinstance(expected, bool):
                assert current.type is ruxcel.CellType.BOOLEAN
                assert current.boolean is expected
                assert current.value == ("TRUE" if expected else "FALSE")
            else:
                assert current.type is ruxcel.CellType.EMPTY
                assert current.value == ""
        for sheet in sheets:
            original = sheet.cell(f"G{row}")
            assert original.type is ruxcel.CellType.FORMULA
            assert original.formula.expression == "=A1>0"
            assert original.formula.has_cached_value is (expected is not None)
            assert type(original.formula.cached_value) is type(expected)
            assert original.formula.cached_value == expected
        for scan in scans:
            formula = scan[row - 1][6]
            assert formula.type is ruxcel.CellType.FORMULA
            assert formula.formula == "=A1>0"
            assert formula.has_cached_value is (expected is not None)
            if expected is None:
                with pytest.raises(TypeError):
                    _ = formula.cached_value
            else:
                text = ("1" if expected else "0") if isinstance(expected, bool) else ""
                assert formula.cached_value == text


@pytest.mark.parametrize("rewrite", [False, True])
def test_source_boolean_round_trip(tmp_path: Path, rewrite: bool) -> None:
    # Arrange
    rows = []
    for row, (value, _) in enumerate(_FLAGS, 1):
        flag_xml = _cell(f"F{row}", "b", value, ' s="1"')
        formula_xml = _cell(f"G{row}", "b", f"<f>A1&gt;0</f>{value or ''}", "")
        rows.append(f'<row r="{row}">{flag_xml}{formula_xml}</row>')
    data = _report("".join(rows))
    path = tmp_path / "report.xlsx"
    path.write_bytes(data)
    output = tmp_path / "saved.xlsx"

    # Act
    book = ruxcel.Workbook.open_edit_bytes(data)
    sheet = book.worksheet("Report")
    sheet.write("E1", number=23)
    if rewrite:
        for row, (_, expected) in enumerate(_FLAGS, 1):
            if isinstance(expected, bool):
                address = f"F{row}"
                sheet.write(address, boolean=sheet.cell(address).boolean)
    saved = book.to_bytes()
    book.save(output)
    rendered = ruxcel.Workbook.open_template(path).render({}).to_bytes()

    # Assert
    for source in (path, data, output, saved, rendered):
        _assert_flags(source)
    assert path.read_bytes() == data
    original = _cells(data)
    for result in (saved, output.read_bytes()):
        cells = _cells(result)
        for row, (_, expected) in enumerate(_FLAGS, 1):
            flag = cells[f"F{row}"]
            formula = cells[f"G{row}"]
            assert flag.get("t") == formula.get("t") == "b"
            assert formula.findtext("{*}f") == "A1>0"
            assert formula.findtext("{*}v") == original[f"G{row}"].findtext("{*}v")
            if rewrite and isinstance(expected, bool):
                assert flag.findtext("{*}v") == ("1" if expected else "0")
            else:
                assert flag.findtext("{*}v") == original[f"F{row}"].findtext("{*}v")


@pytest.mark.parametrize("batch_size", [1, 2, 5])
@pytest.mark.parametrize("kind", ["str", "b"])
@pytest.mark.parametrize("value", [None, "", "<v/>", "<v></v>", "<v> </v>"])
def test_source_last_row(batch_size: int, kind: str, value: str | None) -> None:
    # Arrange
    cell = _cell("A3", kind, value, ' s="1"')
    rows = f'<row r="1"><c r="A1"><v>1</v></c></row><row r="3">{cell}</row>'
    outside = '<row r="4"><c r="B4"><v>9</v></c></row>'
    inside = '<row r="4"><c r="A4"><v>2</v></c></row>'
    config = ruxcel.BatchConfig(end_column="A", batch_size=batch_size)
    text = kind == "str" and bool(value)

    # Act
    trailing = _scan(_report(rows + outside), config)
    middle = _scan(_report(rows + inside), config)

    # Assert
    assert len(trailing) == (3 if text else 1)
    assert len(middle) == 4
    assert middle[0][0].number == trailing[0][0].number == 1
    assert middle[1][0].type is ruxcel.CellType.EMPTY
    assert middle[2][0].type is (ruxcel.CellType.TEXT if text else ruxcel.CellType.EMPTY)
    assert middle[3][0].number == 2


def test_source_style_patch_preserves_empty_text_blanks_and_caches() -> None:
    # Arrange
    data = _report(
        '<row r="1">'
        '<c r="A1" s="1" t="str"/>'
        '<c r="B1" s="1" t="str"><v/></c>'
        '<c r="C1" s="1" t="b"><v> </v></c>'
        '<c r="D1" s="1" t="b"><v>false</v></c>'
        '<c r="E1" s="1" t="b"><f>D1</f><v/></c>'
        '<c r="F1" s="1" t="b"><f>D1</f></c>'
        "</row>"
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Report")
    style = ruxcel.Style(font=ruxcel.Font(bold=True))

    # Act
    for column in "ABCDEF":
        sheet.cell(f"{column}1").patch_style(style)
    saved = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")

    # Assert
    for current in (sheet, restored):
        for column in "ABCDEF":
            applied = current.cell(f"{column}1").style
            assert applied.number_format == "yyyy-mm-dd"
            assert applied.font is not None and applied.font.bold
        assert current.cell("A1").type is current.cell("C1").type is ruxcel.CellType.EMPTY
        assert current.cell("B1").type is ruxcel.CellType.TEXT
        assert current.cell("B1").value == ""
        assert current.cell("D1").boolean is False
        assert current.cell("E1").formula.cached_value == ""
        assert not current.cell("F1").formula.has_cached_value
    cells = _cells(saved)
    assert cells["A1"].find("{*}v") is cells["F1"].find("{*}v") is None
    assert cells["B1"].findtext("{*}v") == cells["E1"].findtext("{*}v") == ""


@pytest.mark.parametrize("value", ["2", "yes", "00", "tr ue", "&#160;false"])
@pytest.mark.parametrize("formula", ["", "<f>A1&gt;0</f>"], ids=["flag", "cache"])
def test_invalid_boolean_rejects_open_and_selected_batch(
    tmp_path: Path, value: str, formula: str
) -> None:
    # Arrange
    data = _report(
        '<row r="1"><c r="A1"><v>1</v></c></row>'
        '<row r="2"><c r="A2"><v>2</v></c></row>'
        '<row r="3"><c r="A3"><v>3</v></c></row>'
        f'<row r="4"><c r="B4" t="b">{formula}<v>{value}</v></c></row>'
        '<row r="5"><c r="A5"><v>5</v></c></row>'
    )
    path = tmp_path / "report.xlsx"
    path.write_bytes(data)

    # Act / Assert
    for operation in ("open_read", "open_edit", "open_template"):
        error = rf"^{operation}: .*Report!B4.*boolean"
        with pytest.raises(OSError, match=error):
            getattr(ruxcel.Workbook, operation)(path)
        with pytest.raises(OSError, match=error):
            getattr(ruxcel.Workbook, operation + "_bytes")(data)
    for source in (path, data):
        for metadata in (False, True):
            for size in (2, 5):
                config = ruxcel.BatchConfig(end_column="B", batch_size=size, metadata=metadata)
                with ruxcel.scan_batches(source, sheet="Report", config=config) as batches:
                    first = next(batches) if size == 2 else None
                    with pytest.raises(ValueError, match=r"^scan_batches: .*Report!B4.*boolean"):
                        next(batches)
                    with pytest.raises(StopIteration):
                        next(batches)
                    if first is not None:
                        assert [row[0].number for row in first.rows] == [1, 2]
            after = ruxcel.BatchConfig(start_row=5, end_column="B", metadata=metadata)
            left = ruxcel.BatchConfig(end_column="A", metadata=metadata)
            assert _scan(source, after)[0][0].number == 5
            assert _scan(source, left)[-1][0].number == 5
    assert path.read_bytes() == data


@pytest.mark.parametrize("metadata", [False, True])
@pytest.mark.parametrize("start_row", [1, 2])
def test_skipped_boolean_still_checks_xml_depth(metadata: bool, start_row: int) -> None:
    # Arrange
    deep = "<ext>" * 12 + "<x/>" + "</ext>" * 12
    data = _report(
        f'<row r="1"><c r="B1" t="b"><v>yes</v>{deep}</c></row>'
        '<row r="2"><c r="A2"><v>2</v></c></row>'
    )
    config = ruxcel.BatchConfig(
        start_row=start_row, end_column="A" if start_row == 1 else "B", metadata=metadata
    )
    limits = ruxcel.LoadLimits(max_xml_depth=16)

    # Act
    selected = _scan(data, config)

    # Assert
    assert selected[-1][0].number == 2
    with ruxcel.scan_batches(data, sheet="Report", config=config, load_limits=limits) as batches:
        with pytest.raises(OSError, match=r"^scan_batches: .*nesting depth"):
            next(batches)
        assert next(batches, None) is None


@pytest.mark.parametrize("metadata", [False, True])
@pytest.mark.parametrize(
    "index",
    [None, "", "<v>2</v>", "<v>0</v><v>0</v>", "<v><x/></v>"],
    ids=["self-closing", "missing", "out-of-range", "duplicate", "nested"],
)
def test_scan_selects_shared_string_indices(metadata: bool, index: str | None) -> None:
    # Arrange
    invalid = _cell("B1", "s", index, "")
    data = _report(
        f'<row r="1">{invalid}</row>'
        '<row r="2"><c r="A2" t="s"><v>0</v></c></row>'
    )
    after = ruxcel.BatchConfig(start_row=2, end_column="B", metadata=metadata)
    left = ruxcel.BatchConfig(end_column="A", metadata=metadata)
    included = ruxcel.BatchConfig(end_column="B", metadata=metadata)

    # Act
    rows = _scan(data, after)
    columns = _scan(data, left)

    # Assert
    assert rows[0][0].value == columns[1][0].value == "shared"
    with pytest.raises(ValueError, match=r"^scan_batches: Report!B1: .*shared string index"):
        _scan(data, included)


@pytest.mark.parametrize("metadata", [False, True])
def test_scan_keeps_shared_anchor_before_start_row(metadata: bool) -> None:
    # Arrange
    data = _report(
        '<row r="1"><c r="A1" t="b"><f t="shared" ref="A1:B2" si="0">C1&gt;0</f>'
        '<v>yes</v></c></row>'
        '<row r="2"><c r="B2" t="b"><f t="shared" si="0"/><v>false</v></c></row>'
    )
    config = ruxcel.BatchConfig(start_row=2, start_column="B", end_column="B", metadata=metadata)

    # Act
    cell = _scan(data, config)[0][0]

    # Assert
    assert cell.formula == "=D2>0"
    assert cell.cached_value == "0"


def test_desktop_source_values(tmp_path: Path) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    report.write_matrix(
        "A1",
        [
            ["Code", "Enabled", "Inverse", "Revision"],
            [12, False, ruxcel.Formula("=NOT(B2)", True), 1],
            [34, True, ruxcel.Formula("=NOT(B3)", False), None],
        ],
    )
    for column in "ABCD":
        report.set_column_width(column, 16)
    data = _replace_sheet_xml(
        workbook.to_bytes(),
        lambda xml: xml.replace(
            '<c r="A2"><v>12</v></c>', '<c r="A2" t="str"><v>0012</v></c>'
        ).replace(
            '<c r="A3"><v>34</v></c>', '<c r="A3" t="str"><v>=A1+B1</v></c>'
        ),
    )
    source = tmp_path / "source-values.xlsx"
    source.write_bytes(data)
    output = tmp_path / "edited-values.xlsx"

    # Act
    edited = ruxcel.Workbook.open_edit(source)
    sheet = edited.worksheet("Report")
    sheet.write("D2", number=2)
    sheet.write("B2", boolean=sheet.cell("B2").boolean)
    edited.save(output)
    repeated = edited.to_bytes()

    # Assert
    for content, revision in ((source.read_bytes(), 1), (output.read_bytes(), 2), (repeated, 2)):
        cells = _cells(content)
        restored = ruxcel.Workbook.open_read_bytes(content).worksheet("Report")
        assert restored.cell("D2").number == revision
        for row, text, enabled in ((2, "0012", False), (3, "=A1+B1", True)):
            code = restored.cell(f"A{row}")
            assert code.type is ruxcel.CellType.TEXT
            assert code.value == text
            assert cells[f"A{row}"].find("{*}f") is None
            assert cells[f"A{row}"].findtext("{*}v") == text
            assert restored.cell(f"B{row}").boolean is enabled
            assert cells[f"B{row}"].get("t") == "b"
            assert cells[f"B{row}"].findtext("{*}v") == ("1" if enabled else "0")
            formula = restored.cell(f"C{row}").formula
            assert formula.expression == f"=NOT(B{row})"
            assert formula.cached_value is (not enabled)
            assert cells[f"C{row}"].get("t") == "b"
            assert cells[f"C{row}"].findtext("{*}f") == f"NOT(B{row})"
            assert cells[f"C{row}"].findtext("{*}v") == ("0" if enabled else "1")
