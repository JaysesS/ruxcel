"""I4. Compare three ways to write the same column, including serialization."""

import hashlib
from io import BytesIO
from pathlib import Path
from time import perf_counter_ns
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from common.data import matrix_hash
from common.measure import peak_kib, rss_kib
from common.series import Record, sha256

import ruxcel

_ROWS = 1000


def _values() -> list[str]:
    return [f"item-{i:010d}" for i in range(_ROWS)]


def jobs(cache: Path, source: str) -> list[Record]:
    values = _values()
    digest = matrix_hash([value] for value in values)
    data: Record = {
        "case": "I4",
        "pair": None,
        "participant": "ruxcel",
        "profile": "unique",
        "rows": _ROWS,
        "columns": 1,
        "source": source,
        "values_sha256": digest,
        "input_sha256": digest,
    }
    if source == "edit":
        from common.fixtures import normalize

        book = ruxcel.Workbook.new()
        book.add_worksheet("Data")
        payload = normalize(book.to_bytes())
        path = cache / f"i4-v1-rx{ruxcel.__version__}-empty.xlsx"
        if not path.is_file() or path.read_bytes() != payload:
            path.write_bytes(payload)
        data.update(fixture=path.name, input_sha256=sha256(path), input_bytes=len(payload))
    return [{**data, "mode": mode} for mode in ("scalar", "column", "matrix")]


def _validate(payload: bytes, expected: list[str]) -> str:
    from common.validate import cell_text, read_relationships, read_strings

    digest = hashlib.sha256()
    with ZipFile(BytesIO(payload)) as archive:
        read_relationships(archive)
        name = "xl/sharedStrings.xml"
        strings = read_strings(archive, name) if name in archive.namelist() else []
        xml = None
        for part in archive.namelist():
            root = ET.fromstring(archive.read(part))
            if part == "xl/styles.xml":
                digest.update(ET.tostring(root))
            if part == "xl/worksheets/sheet1.xml":
                xml = root
        if xml is None:
            raise ValueError("Missing I4 worksheet")
        dimension = xml.find("{*}dimension")
        if dimension is None or dimension.get("ref") != f"A1:A{_ROWS}":
            raise ValueError("Unexpected Data dimension")
        cells = xml.findall(".//{*}c")
        for i, (cell, text) in enumerate(zip(cells, expected, strict=True), start=1):
            if cell.get("r") != f"A{i}" or cell.get("s", "0") != "0" or len(cell) != 1:
                raise ValueError(f"Unexpected position or style at A{i}")
            if cell.get("t") == "s":
                index = int(cell.findtext("{*}v", "-1"))
                actual = strings[index] if 0 <= index < len(strings) else None
            elif cell.get("t") == "inlineStr" and cell[0].tag.endswith("}is"):
                actual = cell_text(cell[0])
            else:
                actual = None
            if actual != text:
                raise ValueError(f"Unexpected XML text at A{i}")
    sheet = ruxcel.Workbook.open_read_bytes(payload).worksheet("Data")
    for i, text in enumerate(expected, 1):
        restored = sheet.cell(f"A{i}")
        if (
            restored.type != ruxcel.CellType.TEXT
            or restored.value != text
            or restored.style.number_format != "General"
        ):
            raise ValueError(f"Unexpected round trip at A{i}")
    return digest.hexdigest()


def run(job: Record, cache: Path) -> Record:
    values = _values()
    if matrix_hash([value] for value in values) != job["values_sha256"]:
        raise ValueError("I4 input differs")
    if job["source"] == "new":
        book = ruxcel.Workbook.new()
        sheet = book.add_worksheet("Data")
    else:
        book = ruxcel.Workbook.open_edit(cache / job["fixture"])
        sheet = book.worksheet("Data")
    column = [[value] for value in values] if job["mode"] == "matrix" else []
    before = rss_kib()
    started = perf_counter_ns()
    if job["mode"] == "scalar":
        for i, value in enumerate(values, 1):
            sheet.write(f"A{i}", text=value)
    elif job["mode"] == "column":
        sheet.write_column("A1", values)
    else:
        sheet.write_matrix("A1", column)
    written = perf_counter_ns()
    payload = book.to_bytes()
    elapsed = perf_counter_ns() - started
    peak = peak_kib()
    return {
        "elapsed_ns": elapsed,
        "write_ns": written - started,
        "rss_kib": before,
        "peak_kib": peak,
        "size_bytes": len(payload),
        "styles_sha256": _validate(payload, values),
    }
