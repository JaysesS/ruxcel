"""Run each published script in isolation and verify the resulting workbook."""

import contextlib
import io
import runpy
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import ruxcel

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
BASE: list[list[str | int]] = [
    ["Bug", "Reports", "Coffees"],
    ["Off by one", 24, 48],
    ["CSS gremlin", 18, 36],
    ["Haunted CI", 32, 96],
]
FRAMES = {"arrow", "batch", "pandas", "polars"}


def check_example(example: Path) -> None:
    name = example.stem
    original = Path("bugs.xlsx")
    saved = b""
    if name in {"read", "edit"}:
        runpy.run_path(str(EXAMPLES / "create.py"))
        saved = original.read_bytes()

    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        result = runpy.run_path(str(example))
    assert output.getvalue() == ("24.0\nCSS gremlin\n" if name == "read" else "")
    if saved:
        assert original.read_bytes() == saved

    if name == "memory":
        assert not list(Path.cwd().glob("*.xlsx"))
        payload = result["payload"]
        assert isinstance(payload, bytes)
    else:
        path = {"edit": "revised.xlsx", "templates": "report.xlsx"}.get(name, "bugs.xlsx")
        payload = Path(path).read_bytes()
    sheet = ruxcel.Workbook.open_read_bytes(payload).worksheet("Bugs")

    expected = {
        f"{col}{i}": value
        for i, row in enumerate(BASE, start=2 if name == "layout" else 1)
        for col, value in zip("ABC", row, strict=True)
    }
    if name == "workbook":
        expected = {}
    elif name == "cells":
        expected = {"B2": 24, "A3": "CSS gremlin"}
    elif name == "layout":
        expected["A1"] = "Bugs and coffee"
    elif name == "templates":
        expected = {"A1": "Bug", "B1": "Reports", "A2": "Off by one", "B2": 24}
        template = result["template"]
        assert isinstance(template, ruxcel.Template)
        second = template.render({"bug": "Another", "reports": 3})
        assert second.worksheet("Bugs").cell("B2").number == 3
        assert result["report"].worksheet("Bugs").cell("B2").number == 24
        assert result["book"].worksheet("Bugs").cell("B2").value == "{{ root.reports }}"
    elif name == "edit":
        expected["B2"] = 25
    elif name in FRAMES:
        del expected["C3"]
        assert sheet.cell("C3").type == ruxcel.CellType.EMPTY
    elif name in {"numpy", "buffer"}:
        expected = {key: value for key, value in expected.items() if isinstance(value, int)}
    elif name == "style":
        for col in "ABC":
            font = sheet.cell(f"{col}1").style.font
            assert font is not None
            assert font.bold
        for row in range(2, 5):
            assert sheet.cell(f"C{row}").style.number_format == "0.00"
    elif name == "formula":
        formula = sheet.cell("B5").formula
        assert formula.expression.removeprefix("=") == "SUM(B2:B4)"
        assert formula.cached_value is None

    for address, value in expected.items():
        cell = sheet.cell(address)
        if isinstance(value, int):
            assert cell.type == ruxcel.CellType.NUMBER, address
            assert cell.number == value, address
        else:
            assert cell.type == ruxcel.CellType.TEXT, address
            assert cell.value == value, address
    with ZipFile(io.BytesIO(payload)) as archive:
        assert archive.testzip() is None
        book = ET.fromstring(archive.read("xl/workbook.xml"))
        assert [node.get("name") for node in book.iterfind(".//{*}sheet")] == ["Bugs"]
        xml = ET.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        cells = {c.attrib["r"] for c in xml.iterfind(".//{*}c") if len(c)}
        assert cells == set(expected) | ({"B5"} if name == "formula" else set()), cells
        if name == "layout":
            assert xml.find(".//{*}mergeCell[@ref='A1:C1']") is not None
            assert xml.find(".//{*}pane[@topLeftCell='A3'][@state='frozen']") is not None
            assert xml.find(".//{*}col[@min='1'][@max='1'][@width='18.7109375']") is not None
        if name == "table":
            assert len(xml.findall(".//{*}tablePart")) == 1
            table = ET.fromstring(archive.read("xl/tables/table1.xml"))
            assert table.get("name") == "BugStats"
            assert table.get("ref") == "A1:C4"
            assert table.find("{*}autoFilter[@ref='A1:C4']") is not None
            assert [col.get("name") for col in table.iterfind(".//{*}tableColumn")] == BASE[0]


def main() -> None:
    if len(sys.argv) > 1:
        check_example(Path(sys.argv[1]))
        return
    print(ruxcel.__version__, ruxcel.__file__)
    for example in sorted(EXAMPLES.glob("*.py")):
        print(f"Running {example.name}", flush=True)
        with TemporaryDirectory() as directory:
            subprocess.run([sys.executable, "-I", __file__, example], cwd=directory, check=True)


if __name__ == "__main__":
    main()
