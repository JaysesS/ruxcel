"""One fresh Data!A1:T1000 workbook per I1 or I3 worker.

I1 times commit or the first Cell.value read on a pending WriteBlock. A1 is
inside, U1 is the empty control just outside. I3 times Workbook creation
through final XLSX bytes. Peak RSS includes setup and excludes verification.
"""

from datetime import date, datetime
from time import perf_counter_ns
from typing import cast

from common.data import matrix, matrix_hash
from common.measure import peak_kib, rss_kib

import ruxcel

_ROWS = 1_000
type _Scalar = int | str | bool | date | datetime | None


def _change_input(rows: list[list[object]]) -> None:
    # Change both a nested value and a row in the caller's outer list.
    rows[0][0] = 0
    rows[-1] = [*rows[-1][:-1], None]


def run(profile: str, mode: str) -> dict[str, object]:
    """Measure one operation and check the original typed snapshot off the clock."""
    if profile not in ("numbers", "mixed"):
        raise ValueError(f"Unknown I1/I3 profile {profile}")
    if mode not in ("commit", "inside", "outside", "write"):
        raise ValueError(f"Unknown I1/I3 mode {mode}")

    rows = matrix(profile, _ROWS)
    digest = matrix_hash(rows)
    values = cast(list[list[_Scalar]], rows)
    data = None
    first = None
    address = ""
    observed: str | None = None
    if mode == "write":
        rss = rss_kib()
        start = perf_counter_ns()
        workbook = ruxcel.Workbook.new()
        sheet = workbook.add_worksheet("Data")
        sheet.write_matrix("A1", values)
        data = workbook.to_bytes()
        elapsed = perf_counter_ns() - start
    else:
        workbook = ruxcel.Workbook.new()
        sheet = workbook.add_worksheet("Data")
        sheet.write_matrix("A1", values)
        _change_input(rows)
        if mode == "commit":
            rss = rss_kib()
            start = perf_counter_ns()
            workbook.commit()
            elapsed = perf_counter_ns() - start
        else:
            address = "A1" if mode == "inside" else "U1"
            rss = rss_kib()
            start = perf_counter_ns()
            first = sheet.cell(address)
            observed = first.value
            elapsed = perf_counter_ns() - start
    peak = peak_kib()

    # Keep the XML validator and its imports out of the measured peak.
    from common.validate import validate_matrix, validate_sheet

    result: dict[str, object] = {
        "elapsed_ns": elapsed,
        "rss_kib": rss,
        "peak_kib": peak,
        "input_sha256": digest,
    }
    expected = matrix(profile, _ROWS)
    if matrix_hash(expected) != digest:
        raise ValueError("Reference matrix differs from the original input")
    if data is not None:
        _change_input(rows)
        validate_matrix(data, expected)
        result["size_bytes"] = len(data)
    if first is not None:
        kind = ruxcel.CellType.NUMBER if mode == "inside" else ruxcel.CellType.EMPTY
        value = str(expected[0][0]) if mode == "inside" else ""
        if first.type is not kind or observed != value:
            raise ValueError(
                f"Unexpected first read at Data!{address}: {first.type} {observed!r}"
            )
    validate_sheet(sheet, expected)
    if first is not None:
        workbook.commit()
        validate_sheet(sheet, expected)
    return result
