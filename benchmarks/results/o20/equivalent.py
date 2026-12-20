"""Verify every public value and XML coordinate before comparing two encodings."""

import hashlib
import json
import sys
from io import BytesIO
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.data import matrix, matrix_hash
from common.recheck import xml_digest
from common.validate import validate_sheet

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def run(kind: str, k: int) -> dict[str, Any]:
    import ruxcel as rx

    rows = matrix("mixed", k * 128)
    digest = matrix_hash(rows)
    book = rx.Workbook.new()
    sheet = book.add_worksheet("Data")
    sheet.write_matrix("A1", rows)  # type: ignore[arg-type]
    book.commit()
    assert sheet.cell("A1").value == "-100000"
    position = len(rows) // 2
    if kind == "insert":
        sheet.insert_rows(position)
        book.commit()
        rows.insert(position - 1, [None] * 20)
    elif kind == "template":
        report = book.add_worksheet("Report")
        report.write_matrix("A1", [["{{#items}}"], ["{{ item.name }}"], ["{{/items}}"]])
        book = rx.Template.compile(book).render({"items": [{"name": "Ada"}, {"name": "Lin"}]})
    elif kind == "formula":
        sheet.write("V1", formula="=A1+1")
    else:
        raise ValueError(kind)
    book.commit()
    output = book.to_bytes()
    opened = rx.Workbook.open_read_bytes(output)
    view = opened.worksheet("Data")
    validate_sheet(view, rows)
    logical = hashlib.sha256()
    for i in range(1, len(rows) + 1):
        for col in "ABCDEFGHIJKLMNOPQRST":
            c = view.cell(f"{col}{i}")
            logical.update(repr((col, i, str(c.type), c.value, c.style.number_format)).encode())
    if kind == "template":
        assert [opened.worksheet("Report").cell(a).value for a in ("A1", "A2")] == ["Ada", "Lin"]
    if kind == "formula":
        assert view.cell("V1").type == rx.CellType.FORMULA
        assert view.cell("V1").value == "=A1+1"
    with ZipFile(BytesIO(output)) as z:
        assert z.testzip() is None
        members = {part.filename: part.compress_size for part in z.infolist()}
        strings = []
        if "xl/sharedStrings.xml" in members:
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            strings = ["".join(item.itertext()) for item in root]
            assert int(root.attrib["uniqueCount"]) == len(strings)
        xml = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
        cells = xml.findall(f".//{NS}c")
        coords = {c.attrib["r"] for c in cells}
        assert len(coords) == len(cells)
        expected = {
            f"{col}{i}"
            for i, row in enumerate(rows, 1)
            for col, v in zip("ABCDEFGHIJKLMNOPQRST", row, strict=True)
            if v is not None
        }
        if kind == "formula":
            expected.add("V1")
        assert expected <= coords
        for cell in cells:
            ref = cell.attrib["r"]
            if ref not in expected:
                assert len(cell) == 0
                assert kind == "insert"
                assert ref[0] in "OPQR"
                assert int(ref[1:]) == position
            if cell.get("t") == "s":
                assert strings[int(cell.findtext(NS + "v") or "-1")] == view.cell(ref).value
        if kind == "template":
            report_xml = ET.fromstring(z.read("xl/worksheets/sheet2.xml"))
            assert [c.attrib["r"] for c in report_xml.iter(NS + "c")] == ["A1", "A2"]
        return {
            "mode": kind,
            "k": k,
            "input_sha256": digest,
            "logical": logical.hexdigest(),
            "xml": xml_digest(output, digest),
            "positions": len(coords),
            "sst": len(strings),
            "size_without_core": len(output) - members["docProps/core.xml"],
        }


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1], int(sys.argv[2])), sort_keys=True))
