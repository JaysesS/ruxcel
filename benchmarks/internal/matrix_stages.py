"""Small W1 diagnostics. Separate API conversion, explicit commit and bytes output."""

from datetime import date, datetime
from time import perf_counter_ns
from typing import cast

from common.data import PROFILES, WIDTH, matrix, matrix_hash
from common.measure import peak_kib, rss_kib
from common.series import Record

import ruxcel

_ROWS = 2_000


def jobs() -> list[Record]:
    return [
        {
            "case": "O09",
            "pair": None,
            "participant": "ruxcel",
            "profile": profile,
            "mode": mode,
            "rows": _ROWS,
            "columns": WIDTH,
            "label": f"{_ROWS}×{WIDTH}",
            "input_sha256": matrix_hash(matrix(profile, _ROWS)),
        }
        for profile in PROFILES
        for mode in (("matrix", "chunks") if profile == "repeated" else ("matrix",))
    ]


def run(job: Record) -> Record:
    rows = matrix(job["profile"], _ROWS)
    if matrix_hash(rows) != job["input_sha256"]:
        raise ValueError("O09 matrix hash mismatch")
    values = cast(list[list[int | bool | str | date | datetime | None]], rows)
    step = 1000 if job["mode"] == "chunks" else _ROWS
    before = rss_kib()
    start = perf_counter_ns()
    book = ruxcel.Workbook.new()
    sheet = book.add_worksheet("Data")
    write = commit = 0
    for first in range(0, _ROWS, step):
        now = perf_counter_ns()
        sheet.write_matrix(
            f"A{first + 1}", values if step == _ROWS else values[first : first + step]
        )
        written = perf_counter_ns()
        book.commit()
        commit += perf_counter_ns() - written
        write += written - now
    ready = perf_counter_ns()
    data = book.to_bytes()
    end = perf_counter_ns()
    peak = peak_kib()

    from common.validate import validate_matrix

    if matrix_hash(rows) != job["input_sha256"]:
        raise ValueError("O09 mutated the matrix")
    validate_matrix(data, rows)
    return {
        "elapsed_ns": end - start,
        "rss_kib": before,
        "peak_kib": peak,
        "write_ns": write,
        "commit_ns": commit,
        "output_ns": end - ready,
        "size_bytes": len(data),
    }
