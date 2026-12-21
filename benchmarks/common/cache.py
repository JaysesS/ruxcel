"""Versioned W1 inputs. Each worker decodes one JSON row at a time."""

import hashlib
import json
from datetime import date, datetime
from pathlib import Path
from typing import TypeGuard

from common import data

CACHE_VERSION = 1


def generate(profile: str, rows: int, *, control: bool = False) -> list[list[object]]:
    """Build the P3 matrix, optionally adding the small control's edge cases."""
    if rows < 1:
        raise ValueError("W1 requires at least one row")
    values = data.matrix(profile, rows)
    if control and profile == "numbers":
        values[0][:3] = [0, 999_999_999_999_999, -999_999_999_999_999]
    if control and profile == "mixed":
        values[0][8:12] = ["Tea & <café>", "  text  ", "=1+1", "https://example.com"]
        values[0][14] = date(2020, 2, 29)
        values[0][16] = datetime.fromisoformat("2020-02-29T00:00:00")
    return values


def _filename(profile: str, rows: int, control: bool) -> str:
    if profile not in data.PROFILES or rows < 1:
        raise ValueError(f"Invalid W1 input {profile!r} with {rows} rows")
    suffix = "-control-v2" if control else ""
    version = f"w1-v{CACHE_VERSION}-p{data.VERSION}"
    return f"{version}-{profile}-{rows}x{data.WIDTH}{suffix}.jsonl"


def _checksums(path: Path, cache_hash: str, input_hash: str) -> bytes:
    return f"{cache_hash}  {path.name}\n{input_hash}  matrix_hash\n".encode()


def _store(path: Path, values: list[list[object]]) -> None:
    digest = hashlib.sha256()
    with path.open("wb") as stream:
        for row in values:
            line = json.dumps(row, ensure_ascii=False, separators=(",", ":"), default=str)
            raw = (line + "\n").encode()
            digest.update(raw)
            stream.write(raw)
    path.with_suffix(".sha256").write_bytes(
        _checksums(path, digest.hexdigest(), data.matrix_hash(values))
    )


def _is_row(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def read_verified(
    cache: Path, profile: str, rows: int, *, control: bool = False
) -> tuple[list[list[object]], dict[str, object]]:
    """Return one private matrix and both verified hashes for the runner."""
    path = cache / _filename(profile, rows, control)
    checksums = path.with_suffix(".sha256").read_bytes()
    digest = hashlib.sha256()
    values: list[list[object]] = []
    # Only the small repeated vocabulary and calendar use shared objects in P3.
    pool: dict[str, object] = {}
    repeated = range(data.WIDTH) if profile == "repeated" else range(4, 8)
    with path.open("rb") as stream:
        for raw in stream:
            digest.update(raw)
            row: object = json.loads(raw)
            if len(values) >= rows or not _is_row(row) or len(row) != data.WIDTH:
                raise ValueError(f"Invalid dimensions in {path.name}")
            if profile in ("repeated", "mixed"):
                for column in repeated:
                    text = row[column]
                    if not isinstance(text, str):
                        raise TypeError(f"Invalid text in {path.name}")
                    row[column] = pool.setdefault(text, text)
            if profile == "mixed":
                for column in range(14, 18):
                    iso = row[column]
                    if not isinstance(iso, str):
                        raise TypeError(f"Invalid date in {path.name}")
                    if iso not in pool:
                        kind = date if column < 16 else datetime
                        pool[iso] = kind.fromisoformat(iso)
                    row[column] = pool[iso]
            values.append(row)
    cache_hash = digest.hexdigest()
    input_hash = data.matrix_hash(values)
    if len(values) != rows or checksums != _checksums(path, cache_hash, input_hash):
        raise ValueError(f"Invalid W1 cache or matrix checksum for {path.name}")
    return values, {
        "fixture": path.name,
        "input_sha256": input_hash,
        "cache_sha256": cache_hash,
        "input_bytes": path.stat().st_size,
    }


def prepare(cache: Path, profile: str, rows: int, *, control: bool = False) -> dict[str, object]:
    """Verify a cache hit, or regenerate and verify the freshly written file."""
    try:
        _, info = read_verified(cache, profile, rows, control=control)
    except (FileNotFoundError, TypeError, ValueError, RecursionError):
        path = cache / _filename(profile, rows, control)
        cache.mkdir(parents=True, exist_ok=True)
    else:
        return {**info, "cache_hit": True}
    _store(path, generate(profile, rows, control=control))
    _, info = read_verified(cache, profile, rows, control=control)
    return {**info, "cache_hit": False}


def load_matrix(
    cache: Path, profile: str, rows: int, *, control: bool = False
) -> list[list[object]]:
    """Restore a private matrix and reject any mismatch with the prepared input."""
    values, _ = read_verified(cache, profile, rows, control=control)
    return values
