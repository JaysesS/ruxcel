"""I2. Prepare one immutable XLSX per profile and measure a fresh scanner."""

import hashlib
import shutil
from collections.abc import Iterable, Iterator
from datetime import date
from pathlib import Path
from time import perf_counter_ns
from typing import cast

from common.data import VERSION, WIDTH, matrix, matrix_hash, row_values
from common.fixtures import normalize
from common.measure import peak_kib, rss_kib

import ruxcel

_ROWS = 10_000
_GAPS = (2, 1_000, 1_001, 9_999)
_URL = "https://example.com"
_LABEL = "Details"
_CACHE_VERSION = 1

type _Row = tuple[ruxcel.BatchCell, ...]


def _filename(profile: str) -> str:
    if profile not in ("numbers", "mixed"):
        raise ValueError(f"Unknown I2 profile {profile}")
    version = f"v{_CACHE_VERSION}-p{VERSION}-rx{ruxcel.__version__}"
    layout = hashlib.sha256(repr((_GAPS, _URL, _LABEL)).encode()).hexdigest()[:16]
    return f"i2-{version}-{profile}-{_ROWS}x{WIDTH}-{layout}.xlsx"


def _fixture(profile: str) -> bytes:
    values = matrix(profile, _ROWS)
    for number in _GAPS:
        values[number - 1] = [None] * WIDTH
    values[0][-1] = ruxcel.Link(_URL, _LABEL)
    book = ruxcel.Workbook.new()
    sheet = book.add_worksheet("Data")
    sheet.write_matrix(
        "A1", cast(list[list[int | str | date | ruxcel.Link | None]], values)
    )

    return normalize(book.to_bytes())


def _verified(path: Path, payload: bytes | None = None) -> bool:
    manifest = path.with_suffix(".sha256")
    if not path.is_file() or not manifest.is_file():
        return False
    if payload is None:
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
    else:
        digest = hashlib.sha256(payload).hexdigest()
    return manifest.read_bytes() == f"{digest}  {path.name}\n".encode()


def prepare(profile: str, cache: Path) -> Path:
    """Create or repair a versioned fixture before starting any I2 workers."""
    path = cache / _filename(profile)
    cache.mkdir(parents=True, exist_ok=True)
    if not _verified(path):
        payload = _fixture(profile)
        digest = hashlib.sha256(payload).hexdigest()
        manifest = f"{digest}  {path.name}\n".encode()
        if shutil.disk_usage(cache).free < len(payload) + len(manifest):
            raise OSError("Insufficient free space for I2 input")
        path.write_bytes(payload)
        path.with_suffix(".sha256").write_bytes(manifest)
        if not _verified(path):
            raise OSError(f"Cannot verify generated I2 input {path}")
    return path


def _value(
    cell: ruxcel.BatchCell,
) -> int | str | date | None | tuple[str, str, str | None]:
    kind = cell.type
    if kind == ruxcel.CellType.NUMBER and cell.number.is_integer():
        return int(cell.number)
    if kind == ruxcel.CellType.BOOLEAN:
        return cell.boolean
    if kind == ruxcel.CellType.DATE:
        return cell.date
    if kind == ruxcel.CellType.DATETIME:
        return cell.datetime
    if kind == ruxcel.CellType.EMPTY and cell.value == "":
        return None
    if kind == ruxcel.CellType.TEXT:
        return cell.value
    if kind == ruxcel.CellType.LINK:
        link = cell.link
        return cell.value, link.url, link.display_text
    raise ValueError(f"Unexpected I2 cell {kind} {cell.value!r}")


def _checked_rows(
    rows: Iterable[_Row], profile: str, metadata: bool, count: int
) -> Iterator[list[object]]:
    number = 0
    for number, row in enumerate(rows, start=1):
        expected: list[object] = (
            [None] * WIDTH if number in _GAPS else row_values(profile, number - 1)
        )
        if number == 1:
            expected[-1] = (_URL, _URL, _LABEL) if metadata else _LABEL
        actual: list[object] = [_value(cell) for cell in row]
        if len(actual) != WIDTH or any(
            type(a) is not type(b) or a != b
            for a, b in zip(actual, expected, strict=True)
        ):
            raise ValueError(f"I2 row {number} differs: {actual!r} != {expected!r}")
        yield actual
    if number != count:
        raise ValueError(f"I2 validation read {number} rows, expected {count}")


def run(
    profile: str, path: Path, source: str, metadata: bool, batch_size: int, early: bool
) -> dict[str, object]:
    """Time scan_batches through first rows[0] or exhaustion with batch bounds.

    File verification warms the OS cache. Only path mode includes opening the
    file. Bytes, config and RSS are ready before the timer. Peak includes close.
    After the peak sample, validate and hash the returned early batch or a fresh
    full scan, so typed getters do not affect the timed .rows materialization.
    """
    if source not in ("path", "bytes") or batch_size not in (1, 1_000):
        raise ValueError("Invalid I2 source or batch size")
    payload = path.read_bytes() if source == "bytes" else None
    if path.name != _filename(profile) or not _verified(path, payload):
        raise ValueError(f"Invalid I2 input {path}")
    data = path if payload is None else payload
    config = ruxcel.BatchConfig(
        end_column="T", batch_size=batch_size, metadata=metadata
    )
    before = rss_kib()
    start = perf_counter_ns()
    with ruxcel.scan_batches(data, sheet="Data", config=config) as batches:
        batch = next(batches)
        rows = batch.rows
        first = rows[0]
        first_ns = perf_counter_ns() - start
        count = len(rows)
        if batch.start_row != 1 or count != batch_size or len(first) != WIDTH:
            raise ValueError("Unexpected first I2 batch")
        if early:
            elapsed_ns = first_ns
        else:
            rows = ()
            for batch in batches:
                size = len(batch.rows)
                if batch.start_row != count + 1 or size != batch_size:
                    raise ValueError(f"Unexpected I2 batch after row {count}")
                count += size
            elapsed_ns = perf_counter_ns() - start
    peak = peak_kib()

    if count != (batch_size if early else _ROWS) or next(batches, None) is not None:
        raise ValueError(f"Unexpected I2 end of stream after {count} rows")
    if early:
        checksum = matrix_hash(_checked_rows(rows, profile, metadata, count))
    else:
        with ruxcel.scan_batches(data, sheet="Data", config=config) as control:
            stream = (row for batch in control for row in batch.rows)
            checksum = matrix_hash(_checked_rows(stream, profile, metadata, count))
    return {
        "elapsed_ns": elapsed_ns,
        "first_ns": first_ns,
        "rss_kib": before,
        "peak_kib": peak,
        "rows_read": count,
        "checksum": checksum,
    }
