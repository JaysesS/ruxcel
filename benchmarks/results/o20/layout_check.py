"""Reproduce the F2 size counterexample and verify F3 independently of timestamps."""

import json
import sys
from datetime import date
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import Any
from xml.etree import ElementTree
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.data import PROFILES, matrix, matrix_hash
from common.series import sha256 as file_digest
from internal.insert_rows import cell_snapshot, make_workbook, result_digest

import ruxcel as rx


def record(label: str, raw: bytes, digest: str, logical: str) -> None:
    with ZipFile(BytesIO(raw)) as archive:
        assert archive.testzip() is None
        parts = sorted(archive.namelist())
        assert len(parts) == len(set(parts))
        xml = sha256()
        for name in parts:
            part = archive.read(name)
            ElementTree.fromstring(part)
            if name != "docProps/core.xml":
                xml.update(name.encode())
                xml.update(part)
        size = len(raw) - archive.getinfo("docProps/core.xml").compress_size
    module = sys.modules["ruxcel.ruxcel"].__file__
    assert module
    print(
        json.dumps(
            {
                "case": label,
                "input_sha256": digest,
                "logical": logical,
                "xml": xml.hexdigest(),
                "size_without_core": size,
                "extension_sha256": file_digest(Path(module)),
            },
            sort_keys=True,
        )
    )


def layout(profile: str, width: int) -> None:
    n = max(150, 2000 // width)
    data: list[list[Any]] = [row[:width] for row in matrix(profile, n)]
    if profile == "numbers":
        data = [list(range(i * width + 1, (i + 1) * width + 1)) for i in range(n)]
    book = rx.Workbook.new()
    sheet = book.add_worksheet("Data")
    sheet.write_matrix("A1", data)
    sheet.write("A1", formula=rx.Formula("=1+1", cached_value=2))
    raw = book.to_bytes()
    view = rx.Workbook.open_read_bytes(raw).worksheet("Data")
    logical = sha256()
    for i in range(n):
        for j in range(width):
            addr = f"{chr(65 + j)}{i + 1}"
            before = cell_snapshot(sheet.cell(addr))
            after = cell_snapshot(view.cell(addr))
            assert before == after, (addr, before, after)
            logical.update(repr((addr, after)).encode())
    record(f"{profile}-{width}", raw, matrix_hash(data), logical.hexdigest())


if __name__ == "__main__":
    for p in PROFILES:
        for w in (1, 2, 4, 8, 20):
            layout(p, w)
    for count in (2000, 8000):
        wb = make_workbook(count, False)
        start = result_digest(wb, count, 0, False)
        wb.worksheet("Target").insert_rows(2, count=24)
        wb.commit()
        output = wb.to_bytes()
        restored = result_digest(rx.Workbook.open_read_bytes(output), count, 24, False)
        assert restored == result_digest(wb, count, 24, False)
        record(f"I6-{count}", output, start, restored)
    rows: list[list[Any]] = [[date(2020, 1, 1)] * 20 for _ in range(1024)]
    wb = rx.Workbook.new()
    wb.add_worksheet("Data").write_matrix("A1", rows)
    output = wb.to_bytes()
    opened = rx.Workbook.open_read_bytes(output).worksheet("Data")
    restored_rows: list[list[object]] = [
        [opened.cell(f"{c}{i}").date for c in "ABCDEFGHIJKLMNOPQRST"] for i in range(1, 1025)
    ]
    assert restored_rows == rows
    record("date-8", output, matrix_hash(rows), matrix_hash(restored_rows))
