"""Deterministic 20-column inputs from P3. Rows and columns start at zero."""

import hashlib
from collections.abc import Iterable
from datetime import date, datetime, time, timedelta

VERSION = 1
WIDTH = 20
PROFILES = ("numbers", "repeated", "unique", "mixed")
_ITEMS = tuple(f"item-{i:010d}" for i in range(256))
_DATES = tuple(date(2020, 1, 1) + timedelta(days=i) for i in range(366))
_TIMES = tuple(datetime.combine(day, time(12, 34, 56)) for day in _DATES)


def row_values(profile: str, row: int) -> list[object]:
    start = row * WIDTH
    if profile == "numbers":
        return list(range(start - 100_000, start - 100_000 + WIDTH))
    if profile == "repeated":
        return [_ITEMS[i % 256] for i in range(start, start + WIDTH)]
    if profile == "unique":
        return [f"item-{i:010d}" for i in range(start, start + WIDTH)]
    if profile != "mixed":
        raise ValueError(f"Unknown matrix profile {profile}")
    return [
        *range(start - 100_000, start - 99_996),
        *(_ITEMS[i % 256] for i in range(start + 4, start + 8)),
        *(f"uniq-{i:010d}" for i in range(start + 8, start + 12)),
        row % 2 == 0,
        row % 2 == 1,
        _DATES[(row + 14) % 366],
        _DATES[(row + 15) % 366],
        _TIMES[(row + 16) % 366],
        _TIMES[(row + 17) % 366],
        None,
        "",
    ]


def matrix(profile: str, rows: int) -> list[list[object]]:
    return [row_values(profile, row) for row in range(rows)]


def matrix_hash(rows: Iterable[list[object]]) -> str:
    """Hash one typed Python row at a time, retaining Blank vs TEXT and bool vs int."""
    digest = hashlib.sha256()
    for row in rows:
        digest.update(repr(row).encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()
