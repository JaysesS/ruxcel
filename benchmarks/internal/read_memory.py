"""O13. Separate ZIP input copies from the cell model and shared strings."""

import hashlib
import re
import shutil
from collections.abc import Iterator
from io import BytesIO
from itertools import chain, product
from pathlib import Path
from time import perf_counter_ns
from typing import cast
from xml.etree import ElementTree
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from common.data import VERSION, WIDTH, matrix, matrix_hash, row_values
from common.measure import peak_kib, rss_kib
from common.series import Record, sha256

import ruxcel

_ROWS = 2_000
_PAD_MIB = 12
_PAD = "xl/worksheets/sheet2.xml"
_SPLIT = ["Pad", *(f"Pad{i}" for i in range(2, 13))]
_LIMITS = {
    "max_compressed_bytes": 100 * 1024**2,
    "max_uncompressed_bytes": 1024**3,
    "max_compression_ratio": 100,
    "max_xml_depth": 128,
}


def _create(
    path: Path,
    profile: str,
    rows: int,
    padding_mib: int,
    deflate: bool,
    pads: list[str],
) -> None:
    book = ruxcel.Workbook.new()
    values = cast(list[list[int | str]], matrix(profile, rows))
    book.add_worksheet("Data").write_matrix("A1", values)
    for index, name in enumerate(pads, 1):
        book.add_worksheet(name).write("A1", number=index)
    sheet_parts = {f"xl/worksheets/sheet{i + 2}.xml" for i in range(len(pads))}
    original = book.to_bytes()
    padding = padding_mib * 1024**2 // len(pads)
    if shutil.disk_usage(path.parent).free < len(original) + padding * len(pads) + 4096:
        raise OSError(f"Insufficient disk space for {path.name}")
    with (
        ZipFile(BytesIO(original)) as source,
        ZipFile(path, "w", allowZip64=False) as out,
    ):
        for name in sorted(source.namelist()):
            part = source.read(name)
            method = ZIP_DEFLATED
            if name == "docProps/core.xml":
                part, count = re.subn(
                    rb"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", b"2000-01-01T00:00:00Z", part
                )
                if count != 2:
                    raise ValueError("Missing O13 creation or modification timestamp")
            elif name in sheet_parts:
                # Grow only the XML between elements, never the number or size of cells.
                if part.count(b"<sheetData>") != 1:
                    raise ValueError("Missing Pad sheetData")
                part = part.replace(b"<sheetData>", b" " * padding + b"<sheetData>")
                if not deflate:
                    method = ZIP_STORED
            out.writestr(ZipInfo(name), part, compress_type=method)
    path.with_suffix(".sha256").write_text(f"{sha256(path)}  {path.name}\n")


def prepare(
    cache: Path,
    profile: str,
    rows: int,
    padding_mib: int = _PAD_MIB,
    *,
    deflate: bool = False,
    split: bool = False,
) -> Record:
    """Return one immutable, verified original shared by O13 and O14."""
    if profile not in ("numbers", "repeated", "unique") or not 1 <= rows <= _ROWS:
        raise ValueError(f"Invalid O13 data {profile}, {rows}")
    if not 0 <= padding_mib <= _PAD_MIB:
        raise ValueError(f"Invalid O13 padding {padding_mib}")
    if split and (padding_mib != _PAD_MIB or deflate):
        raise ValueError("Split input uses 12 stored parts of one MiB each")
    pads = _SPLIT if split else ["Pad"]
    method = "deflate" if deflate else "stored"
    label = f"{rows}-{method}-{padding_mib}" + ("-split" if split else "")
    cache.mkdir(parents=True, exist_ok=True)
    version = f"v1-p{VERSION}-rx{ruxcel.__version__}"
    path = cache / f"o13-{version}-{profile}-{WIDTH}cols-{label}.xlsx"
    manifest = path.with_suffix(".sha256")
    digest = sha256(path) if path.is_file() else ""
    if (
        not digest
        or not manifest.is_file()
        or manifest.read_bytes() != f"{digest}  {path.name}\n".encode()
    ):
        _create(path, profile, rows, padding_mib, deflate, pads)
        digest = sha256(path)
        if manifest.read_bytes() != f"{digest}  {path.name}\n".encode():
            raise ValueError(f"Invalid O13 cache {path.name}")
    with ZipFile(path) as archive:
        parts = archive.infolist()
        pad = archive.getinfo(_PAD)
        if split:
            for index in range(len(pads)):
                part = archive.getinfo(f"xl/worksheets/sheet{index + 2}.xml")
                if (
                    part.compress_type != ZIP_STORED
                    or not 2**20 < part.file_size < 2**20 + 4096
                ):
                    raise ValueError(f"Incorrect split part {part.filename}")
        ratio = max(part.file_size / part.compress_size for part in parts)
        strings = unique = 0
        if "xl/sharedStrings.xml" in archive.namelist():
            table = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
            strings, unique = int(table.attrib["count"]), len(table)
    expected = rows * WIDTH if profile != "numbers" else 0
    vocabulary = min(256, expected) if profile == "repeated" else expected
    if strings != expected or unique != vocabulary:
        raise ValueError(f"Unexpected shared strings in {path.name}")
    if pad.compress_type != (ZIP_DEFLATED if deflate else ZIP_STORED):
        raise ValueError("Unexpected Pad compression")
    limits = _LIMITS.copy()
    if ratio > limits["max_compression_ratio"]:
        if not deflate or ratio > 2048:
            raise ValueError(f"Unexpected compression ratio {ratio}")
        limits["max_compression_ratio"] = 2048
    return {
        "label": label,
        "profile": profile,
        "rows": rows,
        "columns": WIDTH,
        "cells": rows * WIDTH + len(pads),
        "sheets": ["Data", *pads],
        "padding_mib": padding_mib,
        "pad_method": method,
        "pad_bytes": pad.file_size,
        "pad_compressed_bytes": pad.compress_size,
        "shared_strings": strings,
        "unique_strings": unique,
        "fixture": path.name,
        "input_sha256": digest,
        "input_bytes": path.stat().st_size,
        "zip_format": "classic",
        "uncompressed_bytes": sum(part.file_size for part in parts),
        "max_part_bytes": max(part.file_size for part in parts),
        "max_ratio": ratio,
        "load_limits": limits,
    }


def jobs(cache: Path, *, split: bool = False) -> list[Record]:
    """Cross the I2 grid once, keeping the other diagnostic comparisons paired."""
    if split:
        return [
            {
                **info,
                "case": "O13",
                "participant": "ruxcel",
                "pair": None,
                "mode": "open",
                "source": kind,
                "label": f"{info['label']}-{kind}",
            }
            for rows in (100, _ROWS)
            for info in (prepare(cache, "numbers", rows, split=True),)
            for kind in ("path", "bytes")
        ]
    reference = prepare(cache, "numbers", _ROWS)
    inputs = [
        prepare(cache, "numbers", _ROWS, 0),
        reference,
        prepare(cache, "numbers", _ROWS, deflate=True),
        prepare(cache, "numbers", 100),
        prepare(cache, "repeated", _ROWS),
        prepare(cache, "unique", _ROWS),
    ]
    result: list[Record] = []
    for info, source in product(inputs, ("path", "bytes")):
        common = {
            **info,
            "case": "O13",
            "participant": "ruxcel",
            "pair": None,
            "source": source,
            "label": f"{info['label']}-{source}",
        }
        result.append({**common, "mode": "open"})
        grid = (
            product((False, True), (1, 1000), ("first", "full"))
            if info is reference
            else [(False, 1000, "full")]
        )
        for metadata, size, mode in grid:
            result.append(
                {**common, "mode": mode, "batch_size": size, "metadata": metadata}
            )
        if info["pad_method"] == "deflate":
            if info["load_limits"] == _LIMITS:
                raise ValueError("Expected Pad to exceed the default compression ratio")
            default = {**common, "load_limits": _LIMITS.copy()}
            result.append({**default, "mode": "reject-open"})
            result.append(
                {
                    **default,
                    "mode": "reject-scan",
                    "batch_size": 1000,
                    "metadata": False,
                }
            )
    return result


def _value(cell: ruxcel.Cell | ruxcel.BatchCell) -> int | str:
    kind = cell.type
    if kind == ruxcel.CellType.NUMBER:
        number = cell.number
        if number.is_integer():
            return int(number)
    if kind == ruxcel.CellType.TEXT:
        return cell.value
    raise ValueError(f"Unexpected O13 cell {kind} {cell.value!r}")


def _sheet_rows(book: ruxcel.ReadWorkbook, count: int) -> Iterator[list[object]]:
    sheet = book.worksheet("Data")
    for index in range(1, count + 1):
        yield [
            _value(sheet.cell(f"{column}{index}")) for column in "ABCDEFGHIJKLMNOPQRST"
        ]


def _batch_rows(batches: ruxcel.BatchScanner, job: Record) -> Iterator[list[object]]:
    count = 0
    early = job["mode"] == "first"
    for batch in batches:
        rows = batch.rows
        size = min(job["rows"] - count, job["batch_size"])
        if batch.start_row != count + 1 or len(rows) != size:
            raise ValueError(f"Unexpected O13 batch after {count} rows")
        for index, row in enumerate(rows):
            yield [_value(cell) for cell in row]
            if early and index == 0:
                # Check the retained RowBatch after early close, like I2.
                batches.close()
        count += len(rows)
        del rows
    expected = min(job["batch_size"], job["rows"]) if early else job["rows"]
    if count != expected:
        raise ValueError(f"Read {count} rows, expected {expected}")


def _consume(
    rows: Iterator[list[object]], job: Record, start: int, opened: int
) -> Record:
    # Exclude the two /proc reads from timings. Only retain the first typed row.
    rss_open = rss_kib()
    reading = perf_counter_ns()
    first = next(rows)
    first_ns = opened - start + (perf_counter_ns() - reading)
    rss_first = rss_kib()
    reading = perf_counter_ns()
    checksum = matrix_hash(chain((first,), rows))
    elapsed_ns = first_ns + (perf_counter_ns() - reading)
    early = job["mode"] == "first"
    return {
        "open_ns": opened - start,
        "first_ns": first_ns,
        "elapsed_ns": first_ns if early else elapsed_ns,
        "rss_open_kib": rss_open,
        "rss_first_kib": rss_first,
        "rows_read": min(job["rows"], job["batch_size"]) if early else job["rows"],
        "checksum": checksum,
    }


def _reject(error: OSError, operation: str, start: int) -> Record:
    elapsed = perf_counter_ns() - start
    if operation not in str(error) or "compression ratio" not in str(error):
        raise ValueError(f"Unexpected limit failure {error}") from error
    return {"elapsed_ns": elapsed, "rows_read": 0, "expected_error": str(error)}


def _read(job: Record, source: Path | bytes) -> Record:
    limits = None
    if job["load_limits"] != _LIMITS:
        limits = ruxcel.LoadLimits(**job["load_limits"])
    if job["mode"] in ("open", "reject-open"):
        options = ruxcel.OpenOptions(load_limits=limits)
        start = perf_counter_ns()
        try:
            book = (
                ruxcel.Workbook.open_read(source, options)
                if isinstance(source, Path)
                else ruxcel.Workbook.open_read_bytes(source, options)
            )
        except OSError as error:
            if job["mode"] != "reject-open":
                raise
            return _reject(error, "open_read", start)
        opened = perf_counter_ns()
        if job["mode"] == "reject-open":
            raise ValueError("open_read accepted the excessive compression ratio")
        rows = _sheet_rows(book, job["rows"])
        result = _consume(rows, job, start, opened)
        for index, name in enumerate(job["sheets"][1:], 1):
            if _value(book.worksheet(name).cell("A1")) != index:
                raise ValueError(f"Unexpected {name}!A1")
        return result

    config = ruxcel.BatchConfig(
        end_column="T", batch_size=job["batch_size"], metadata=job["metadata"]
    )
    start = perf_counter_ns()
    with ruxcel.scan_batches(
        source, sheet="Data", config=config, load_limits=limits
    ) as batches:
        opened = perf_counter_ns()
        if job["mode"] == "reject-scan":
            try:
                next(batches)
            except OSError as error:
                result = _reject(error, "scan_batches", start)
            else:
                raise ValueError("Expected limit failure on first next()")
            if next(batches, None) is not None:
                raise ValueError("Scanner was not exhausted after rejection")
        else:
            result = _consume(_batch_rows(batches, job), job, start, opened)
    if next(batches, None) is not None:
        raise ValueError("Scanner was not closed")
    return result


def run(job: Record, cache: Path) -> dict[str, object]:
    """Verify the original, record memory with and without bytes, then check P3."""
    path = cache / job["fixture"]
    source: Path | bytes = path if job["source"] == "path" else path.read_bytes()
    digest = (
        sha256(path) if isinstance(source, Path) else hashlib.sha256(source).hexdigest()
    )
    if digest != job["input_sha256"] or path.stat().st_size != job["input_bytes"]:
        raise ValueError(f"Invalid O13 input {path.name}")
    before = rss_kib()
    result = _read(job, source)
    released = rss_kib()
    peak = peak_kib()
    del source
    final = rss_kib()
    if "checksum" in result:
        expected = matrix_hash(
            row_values(job["profile"], i) for i in range(result["rows_read"])
        )
        if result["checksum"] != expected:
            raise ValueError("Typed Data checksum differs from P3")
    return {
        **result,
        "rss_kib": before,
        "peak_kib": peak,
        "rss_released_kib": released,
        "rss_final_kib": final,
        "python_bytes": job["input_bytes"] if job["source"] == "bytes" else 0,
    }
