from collections.abc import Callable
from datetime import date, datetime
from typing import cast

type Writer = Callable[[list[list[object]]], bytes]
type _Scalar = int | str | bool | date | datetime | None
_CHUNK_ROWS = 1_000


def prepare_ruxcel(mode: str) -> Writer:
    """Load Ruxcel before timing the same W1 writer in each pair."""
    if mode not in ("matrix", "chunks"):
        raise ValueError(f"Unknown Ruxcel mode {mode}")

    import ruxcel

    def write(rows: list[list[object]]) -> bytes:
        workbook = ruxcel.Workbook.new()
        sheet = workbook.add_worksheet("Data")
        values = cast(list[list[_Scalar]], rows)
        if mode == "matrix":
            # One pending block, materialized by to_bytes().
            sheet.write_matrix("A1", values)
        else:
            # Commit each slice to bound the number of pending blocks.
            for start in range(0, len(values), _CHUNK_ROWS):
                sheet.write_matrix(f"A{start + 1}", values[start : start + _CHUNK_ROWS])
                workbook.commit()
        return workbook.to_bytes()

    return write
