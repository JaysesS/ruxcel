"""O14. Build or edit a workbook, materialize it and write one independent copy."""

import hashlib
import shutil
import zlib
from io import BytesIO
from itertools import chain, product
from pathlib import Path
from time import perf_counter_ns
from typing import cast
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile

from common import validate
from common.data import WIDTH, matrix, matrix_hash
from common.measure import peak_kib, rss_kib
from common.series import Record, sha256

import ruxcel
from internal.read_memory import prepare

_ROWS = 2_000
_TEXTS = 256
_LENGTH = 16_384
_URL = "https://example.com/o14"
_LABEL = "O14"
_FORMULA = "=A1+1"
_FORMAT = "0.00"
_DATA = "xl/worksheets/sheet1.xml"
_PAD = "xl/worksheets/sheet2.xml"
_STYLES = "xl/styles.xml"
_SST = "xl/sharedStrings.xml"
_MAIN = validate._MAIN
_RID = f"{{{validate._OFFICE_NS}}}id"


def _input(profile: str, rows: int) -> tuple[list[list[object]], list[str], str]:
    values = matrix(profile, rows)
    texts = [
        hashlib.shake_128(f"O14/{i}".encode()).hexdigest(_LENGTH // 2)
        for i in range(_TEXTS if profile == "unique" else 0)
    ]
    samples: list[object] = [1, _FORMAT, True, _FORMULA, 2, _URL, _LABEL]
    digest = matrix_hash(chain(values, [samples], ([text] for text in texts)))
    return values, texts, digest


def jobs(cache: Path) -> list[Record]:
    """Pair save(path) and to_bytes on identical P3 inputs or cached O13 originals."""
    inputs: list[Record] = []
    for profile in ("numbers", "repeated", "unique"):
        _, texts, digest = _input(profile, _ROWS)
        inputs.append(
            {
                "mode": "new",
                "label": f"{_ROWS}-matrix",
                "profile": profile,
                "rows": _ROWS,
                "columns": WIDTH,
                "cells": _ROWS * WIDTH + 3 + len(texts),
                "sheets": ["Data", "Pad"],
                "pad_text_rows": len(texts),
                "pad_text_width": _LENGTH if texts else 0,
                "input_sha256": digest,
            }
        )
    for padding in (0, 12):
        info = prepare(cache, "numbers", _ROWS, padding)
        for mode in ("unchanged", "edit"):
            inputs.append({**info, "mode": mode})
    return [
        {
            **info,
            "case": "O14",
            "participant": "ruxcel",
            "pair": None,
            "source": output,
            "label": f"{info['label']}-{output}",
        }
        for info, output in product(inputs, ("path", "bytes"))
    ]


def _build(values: list[list[object]], texts: list[str]) -> ruxcel.Workbook:
    book = ruxcel.Workbook.new()
    data = book.add_worksheet("Data")
    data.write_matrix("A1", cast(list[list[int | str]], values))
    pad = book.add_worksheet("Pad")
    style = ruxcel.Style(number_format=_FORMAT, font=ruxcel.Font(bold=True))
    pad.write("A1", number=1, style=style)
    pad.write("B1", formula=ruxcel.Formula(_FORMULA, cached_value=2))
    pad.write("C1", link=ruxcel.Link(_URL, _LABEL))
    if texts:
        pad.write_column("A2", texts)
    return book


def _write(
    job: Record, original: Path | None, output: Path
) -> tuple[Record, bytes | None]:
    values: list[list[object]] = []
    texts: list[str] = []
    if original is None:
        values, texts, digest = _input(job["profile"], job["rows"])
    else:
        digest = sha256(original)
    if digest != job["input_sha256"]:
        raise ValueError("O14 input checksum mismatch")

    before = rss_kib()
    start = perf_counter_ns()
    if original is None:
        book = _build(values, texts)
    else:
        book = ruxcel.Workbook.open_edit(original)
    built = perf_counter_ns()
    if job["mode"] == "edit":
        book.worksheet("Data").write("A3", number=-1)
    edited = perf_counter_ns()
    book.commit()
    committed = perf_counter_ns()
    ready = rss_kib()
    ready_peak = peak_kib()
    payload = None
    writing = perf_counter_ns()
    if job["source"] == "path":
        book.save(output)
    else:
        payload = book.to_bytes()
    duration = perf_counter_ns() - writing
    return {
        "build_ns": built - start if original is None else None,
        "open_ns": built - start if original is not None else None,
        "edit_ns": edited - built if job["mode"] == "edit" else None,
        "commit_ns": committed - edited,
        "output_ns": duration,
        "elapsed_ns": committed - start + duration,
        "rss_kib": before,
        "rss_ready_kib": ready,
        "peak_ready_kib": ready_peak,
        "rss_output_kib": rss_kib(),
        "peak_kib": peak_kib(),
        "python_bytes": len(payload) if payload is not None else 0,
    }, payload


def _links(archive: ZipFile, path: str, targets: dict[str, str]) -> dict[str, str]:
    root = ET.fromstring(archive.read(path))
    namespace = f"{{{validate._REL}}}"
    if root.tag != namespace + "Relationships" or len(root) != len(targets):
        raise ValueError(f"{path}: unexpected relationships")
    ids: dict[str, str] = {}
    for rel in root:
        target = rel.attrib["Target"]
        rid = rel.attrib["Id"]
        mode = "External" if target == _URL else "Internal"
        if (
            rel.tag != namespace + "Relationship"
            or not rid
            or rid in ids.values()
            or target in ids
            or rel.attrib["Type"] != targets.get(target)
            or rel.get("TargetMode", "Internal") != mode
        ):
            raise ValueError(f"{path}: unexpected link {rid} to {target}")
        ids[target] = rid
    return ids


def _package(archive: ZipFile, new: bool) -> str | None:
    """Check Ruxcel's two-sheet package, including the single external link."""
    office = validate._OFFICE
    package = {
        "xl/workbook.xml": office + "officeDocument",
        "docProps/core.xml": validate._REL + "/metadata/core-properties",
        "docProps/app.xml": office + "extended-properties",
    }
    workbook = {
        "worksheets/sheet1.xml": office + "worksheet",
        "worksheets/sheet2.xml": office + "worksheet",
        "styles.xml": office + "styles",
        "theme/theme1.xml": office + "theme",
    }
    if new:
        workbook["sharedStrings.xml"] = office + "sharedStrings"
    parts = {**package, **{"xl/" + k: v for k, v in workbook.items()}}
    names = {*parts, "[Content_Types].xml", "_rels/.rels", "xl/_rels/workbook.xml.rels"}
    link = None
    if new:
        path = "xl/worksheets/_rels/sheet2.xml.rels"
        names.add(path)
        link = _links(archive, path, {_URL: office + "hyperlink"})[_URL]
    if set(archive.namelist()) != names or len(archive.infolist()) != len(names):
        raise ValueError("O14 package parts differ")
    types = ET.fromstring(archive.read("[Content_Types].xml"))
    expected = {"/" + name: validate._CONTENT[kind] for name, kind in parts.items()}
    expected["rels"] = validate._MIME + "package.relationships+xml"
    expected["xml"] = "application/xml"
    if types.tag != validate._TYPES + "Types":
        raise ValueError("Invalid content types")
    for element in types:
        if element.tag == validate._TYPES + "Default":
            key = "Extension"
        elif element.tag == validate._TYPES + "Override":
            key = "PartName"
        else:
            raise ValueError(f"Unknown content type element {element.tag}")
        if expected.pop(element.attrib[key], None) != element.attrib["ContentType"]:
            raise ValueError("Invalid part MIME")
    if expected:
        raise ValueError("Missing O14 content types")
    _links(archive, "_rels/.rels", package)
    ids = _links(archive, "xl/_rels/workbook.xml.rels", workbook)
    book = ET.fromstring(archive.read("xl/workbook.xml"))
    sheets = book.findall(f"{_MAIN}sheets/{_MAIN}sheet")
    expected_sheets = [
        ("Data", ids["worksheets/sheet1.xml"]),
        ("Pad", ids["worksheets/sheet2.xml"]),
    ]
    if (
        book.tag != _MAIN + "workbook"
        or len({s.attrib["sheetId"] for s in sheets}) != 2
        or [(s.get("name"), s.get(_RID)) for s in sheets] != expected_sheets
    ):
        raise ValueError("Unexpected O14 worksheets or targets")
    for name in ("docProps/core.xml", "docProps/app.xml", "xl/theme/theme1.xml"):
        ET.fromstring(archive.read(name))
    return link


def _check_pad(
    pad: ET.Element,
    styles: bytes,
    strings: list[str],
    texts: list[str],
    link: str | None,
) -> None:
    formats = validate._styles(styles)
    cells = pad.findall(f"{_MAIN}sheetData/{_MAIN}row/{_MAIN}c")
    addresses = ["A1"]
    if link:
        addresses.extend(["B1", "C1", *(f"A{i}" for i in range(2, len(texts) + 2))])
    if pad.tag != _MAIN + "worksheet" or [c.get("r") for c in cells] != addresses:
        raise ValueError("Unexpected Pad cells")
    if not validate._matches(cells[0], 1, strings, formats, False):
        raise ValueError("Invalid Pad!A1")
    if not link:
        return
    style = ET.fromstring(styles)
    xf = style.findall(f"{_MAIN}cellXfs/{_MAIN}xf")[int(cells[0].attrib["s"])]
    font = style.findall(f"{_MAIN}fonts/{_MAIN}font")[int(xf.attrib["fontId"])]
    number = style.find(
        f"{_MAIN}numFmts/{_MAIN}numFmt[@numFmtId='{xf.attrib['numFmtId']}']"
    )
    bold = font.find(_MAIN + "b")
    if (
        bold is None
        or bold.get("val", "1") not in ("1", "true")
        or number is None
        or number.get("formatCode") != _FORMAT
    ):
        raise ValueError("Unexpected Pad!A1 format")
    formula = cells[1]
    if (
        formula.get("t", "n") != "n"
        or formula.findtext(_MAIN + "f") != _FORMULA[1:]
        or formula.findtext(_MAIN + "v") != "2"
        or len(formula) != 2
    ):
        raise ValueError("Unexpected Pad!B1 formula or cache")
    links = pad.findall(f"{_MAIN}hyperlinks/{_MAIN}hyperlink")
    if [(item.get("ref"), item.get(_RID)) for item in links] != [("C1", link)]:
        raise ValueError("Invalid Pad!C1 relationship")
    for cell, text in zip(cells[2:], chain([_LABEL], texts), strict=True):
        if not validate._matches(cell, text, strings, formats, False):
            raise ValueError(f"Unexpected Pad!{cell.get('r')} text")


def _preserved(original: Path, archive: ZipFile, edit: bool) -> None:
    with ZipFile(original) as source:
        if set(source.namelist()) != set(archive.namelist()):
            raise ValueError("O14 part list changed")
        for name in source.namelist():
            if edit and name == _DATA:
                continue
            if edit and name == _STYLES:
                # The patcher may append styles for A3. Old indices must still work.
                old = ET.fromstring(source.read(name))
                new = ET.fromstring(archive.read(name))
                for group in old:
                    current = new.find(group.tag)
                    if current is None or any(
                        ET.tostring(item) != ET.tostring(current[i])
                        for i, item in enumerate(group)
                    ):
                        raise ValueError("An existing style changed")
            elif source.read(name) != archive.read(name):
                raise ValueError(f"Untouched part changed: {name}")


def _validate(data: bytes, job: Record, original: Path | None, output: Path) -> Record:
    new = original is None
    values, texts, _ = _input(job["profile"], job["rows"])
    if job["mode"] == "edit":
        values[2][0] = -1
    if data[-22:-18] != b"PK\x05\x06" or data[-42:-38] == b"PK\x06\x07":
        raise ValueError("Expected a classic ZIP directory")
    with ZipFile(BytesIO(data)) as archive:
        parts = archive.infolist()
        for part in parts:
            offset = part.header_offset + 28
            if (
                part.extract_version >= 45
                or part.extra
                or data[offset : offset + 2] != b"\x00\x00"
                or part.compress_type not in (ZIP_STORED, ZIP_DEFLATED)
            ):
                raise ValueError(f"Unexpected ZIP entry {part.filename}")
        link = _package(archive, new)
        styles = archive.read(_STYLES)
        strings = validate._strings(archive, _SST) if new else []
        validate._worksheet(
            archive, _DATA, values, strings, validate._styles(styles), False
        )
        _check_pad(ET.fromstring(archive.read(_PAD)), styles, strings, texts, link)
        if original is not None:
            _preserved(original, archive, job["mode"] == "edit")
        pad_method = archive.getinfo(_PAD).compress_type

    # Repacking the trusted STORED padding with Deflate exceeds the normal 100:1.
    raised = bool(job.get("padding_mib")) and pad_method == ZIP_DEFLATED
    options = None
    if raised:
        options = ruxcel.OpenOptions(
            load_limits=ruxcel.LoadLimits(max_compression_ratio=2048)
        )
    book = (
        ruxcel.Workbook.open_read(output, options)
        if job["source"] == "path"
        else ruxcel.Workbook.open_read_bytes(data, options)
    )
    validate.validate_sheet(book.worksheet("Data"), values)
    pad = book.worksheet("Pad")
    first = pad.cell("A1")
    if first.type != ruxcel.CellType.NUMBER or first.number != 1:
        raise ValueError("Reopened Pad!A1 differs")
    if new:
        style = first.style
        formula, address = pad.cell("B1"), pad.cell("C1")
        if (
            style.number_format != _FORMAT
            or style.font is None
            or not style.font.bold
            or formula.type != ruxcel.CellType.FORMULA
            or formula.formula.expression != _FORMULA
            or formula.formula.cached_value != 2
            or address.type != ruxcel.CellType.LINK
            or address.link.url != _URL
            or address.link.display_text != _LABEL
        ):
            raise ValueError("Reopened Pad style, formula or link differs")
        for row, text in enumerate(texts, 2):
            cell = pad.cell(f"A{row}")
            if cell.type != ruxcel.CellType.TEXT or cell.value != text:
                raise ValueError(f"Reopened Pad!A{row} differs")
    return {
        "output_sha256": hashlib.sha256(data).hexdigest(),
        "output_zip_format": "classic",
        "output_pad_method": "deflate" if pad_method == ZIP_DEFLATED else "stored",
        "output_uncompressed_bytes": sum(part.file_size for part in parts),
        "output_max_part_bytes": max(part.file_size for part in parts),
        "output_max_ratio": max(part.file_size / part.compress_size for part in parts),
        "output_ratio_limit": 2048 if raised else 100,
    }


def run(job: Record, cache: Path) -> dict[str, object]:
    """Measure one write, leaving result.xlsx in the launcher's private directory."""
    original = cache / job["fixture"] if "fixture" in job else None
    folder = (cache / job["output_dir"]).resolve()
    if cache.resolve() not in folder.parents or any(folder.iterdir()):
        raise ValueError("Expected an empty O14 output directory inside the cache")
    output = folder / "result.xlsx"
    if job["source"] == "path":
        estimate = job.get("uncompressed_bytes", job["cells"] * 128)
        estimate += job.get("pad_text_rows", 0) * job.get("pad_text_width", 0)
        if shutil.disk_usage(output.parent).free < 2 * estimate:
            raise OSError("Insufficient space for output and temporary XLSX")
    result, payload = _write(job, original, output)
    if set(folder.iterdir()) != ({output} if job["source"] == "path" else set()):
        raise ValueError("Unexpected files after writing O14 result")
    if original is not None and sha256(original) != job["input_sha256"]:
        raise ValueError("O14 original was modified")
    data = output.read_bytes() if payload is None else payload
    try:
        stats = _validate(data, job, original, output)
    except (OSError, BadZipFile, ET.ParseError, LookupError, zlib.error) as err:
        raise ValueError(f"O14 output verification failed: {err}") from err
    return {**result, **stats, "size_bytes": len(data)}
