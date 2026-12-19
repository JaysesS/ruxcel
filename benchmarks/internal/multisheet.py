"""I5. One immutable three-sheet XLSX and four separate path operations."""

import hashlib
import shutil
import zlib
from collections.abc import Iterator
from pathlib import Path
from time import perf_counter_ns
from xml.parsers.expat import ParserCreate
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile, ZipInfo

from common.measure import peak_kib, rss_kib
from common.series import Record, sha256

import ruxcel

_ROWS = {"control": 16, "normal": 10_000, "stress": 100_000}
_COLUMNS = "ABCDEFGHIJKLMNOPQRST"
_SHEETS = (1, 2, 3)
_MODES = ("open_read", "open_edit", "save", "save_edit")
_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_OFFICE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_RELS = "http://schemas.openxmlformats.org/package/2006/relationships"
_TYPES = "http://schemas.openxmlformats.org/package/2006/content-types"
_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml"
_LIMITS = {
    "max_compressed_bytes": 100 * 1024**2,
    "max_uncompressed_bytes": 1024**3,
    "max_compression_ratio": 100,
    "max_xml_depth": 128,
}


def _sheet_path(index: int) -> str:
    return f"xl/worksheets/sheet{index}.xml"


def _metadata(edited: bool) -> dict[str, bytes]:
    sheets = "".join(
        f'<sheet name="Data{s}" sheetId="{s}" r:id="rId{s}"/>' for s in _SHEETS
    )
    targets = "".join(
        f'<Relationship Id="rId{s}" Type="{_OFFICE}/worksheet" '
        f'Target="worksheets/sheet{s}.xml"/>'
        for s in _SHEETS
    )
    overrides = "".join(
        f'<Override PartName="/{_sheet_path(s)}" ContentType="{_MIME}.worksheet+xml"/>'
        for s in _SHEETS
    )
    # A changed workbook requests recalculation on the next open.
    calc = '<calcPr fullCalcOnLoad="1"/>' if edited else ""
    parts = {
        "[Content_Types].xml": (
            f'<Types xmlns="{_TYPES}">'
            '<Default Extension="rels" '
            'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Override PartName="/xl/workbook.xml" '
            f'ContentType="{_MIME}.sheet.main+xml"/>'
            f"{overrides}</Types>"
        ),
        "_rels/.rels": (
            f'<Relationships xmlns="{_RELS}">'
            f'<Relationship Id="rId1" Type="{_OFFICE}/officeDocument" '
            'Target="xl/workbook.xml"/>'
            "</Relationships>"
        ),
        "xl/workbook.xml": (
            f'<workbook xmlns="{_MAIN}" xmlns:r="{_OFFICE}">'
            f"<sheets>{sheets}</sheets>{calc}</workbook>"
        ),
        "xl/_rels/workbook.xml.rels": (
            f'<Relationships xmlns="{_RELS}">{targets}</Relationships>'
        ),
    }
    for s in _SHEETS:
        parts[f"xl/worksheets/_rels/sheet{s}.xml.rels"] = (
            f'<Relationships xmlns="{_RELS}">'
            f'<Relationship Id="rId1" Type="{_OFFICE}/hyperlink" '
            f'Target="https://example.com/sheet-{s}" TargetMode="External"/>'
            "</Relationships>"
        )
    return {path: xml.encode() for path, xml in parts.items()}


def _sheet_xml(index: int, rows: int) -> Iterator[bytes]:
    """Write inline text to avoid retaining a three-million-entry string table."""
    yield (
        f'<worksheet xmlns="{_MAIN}" xmlns:r="{_OFFICE}">'
        f'<dimension ref="A1:T{rows}"/>'
        '<cols><col min="3" max="3" width="18" customWidth="1"/></cols><sheetData>'
    ).encode()
    for r in range(1, rows + 1):
        height = ' ht="24" customHeight="1"' if r == 2 else ""
        cells = [f'<row r="{r}"{height}>']
        base = 10_000_000 * index + 20 * (r - 1)
        for c, column in enumerate(_COLUMNS, 1):
            if r == 1 and c in (2, 5):
                continue
            number = base + c
            if r == 2 and c == 3:
                text = f"https://example.com/sheet-{index}"
            elif c % 2:
                cells.append(f'<c r="{column}{r}"><v>{number}</v></c>')
                continue
            else:
                text = f"item-{number}"
            cells.append(f'<c r="{column}{r}" t="inlineStr"><is><t>{text}</t></is></c>')
        cells.append("</row>")
        yield "".join(cells).encode()
    yield (
        b'</sheetData><mergeCells count="2"><mergeCell ref="A1:B1"/>'
        b'<mergeCell ref="D1:E1"/></mergeCells>'
        b'<hyperlinks><hyperlink ref="C2" r:id="rId1"/></hyperlinks></worksheet>'
    )


def _create(path: Path, rows: int) -> None:
    with ZipFile(path, "w", allowZip64=False) as archive:
        for name, xml in _metadata(False).items():
            archive.writestr(ZipInfo(name), xml, compress_type=ZIP_DEFLATED)
        for index in _SHEETS:
            info = ZipInfo(_sheet_path(index))
            info.compress_type = ZIP_DEFLATED
            with archive.open(info, "w") as stream:
                for chunk in _sheet_xml(index, rows):
                    stream.write(chunk)
    path.with_suffix(".sha256").write_text(f"{sha256(path)}  {path.name}\n")


def _reference(rows: int) -> dict[str, str]:
    """Calculate expected XML independently of Ruxcel, including the edited A3."""
    result = {}
    edited = hashlib.sha256()
    for index in _SHEETS:
        original = hashlib.sha256()
        parser = ParserCreate(namespace_separator=" ")
        for line, chunk in enumerate(_sheet_xml(index, rows)):
            parser.Parse(chunk, False)
            original.update(chunk)
            if index == 2:
                if line == 3:
                    old = b'<c r="A3"><v>20000041</v></c>'
                    if chunk.count(old) != 1:
                        raise ValueError("Missing I5 reference Data2!A3")
                    chunk = chunk.replace(old, b'<c r="A3"><v>-1</v></c>')
                edited.update(chunk)
        parser.Parse(b"", True)
        result[_sheet_path(index)] = original.hexdigest()
    result["edited"] = edited.hexdigest()
    return result


def _inspect(path: Path, reference: dict[str, str], edited: bool) -> Record:
    """Check all expanded bytes, including ZIP CRCs, against the validated XML."""
    if path.stat().st_size > _LIMITS["max_compressed_bytes"]:
        raise ValueError(f"{path.name} exceeds compressed LoadLimits")
    metadata = _metadata(edited)
    sheets = {_sheet_path(i): reference[_sheet_path(i)] for i in _SHEETS}
    if edited:
        sheets[_sheet_path(2)] = reference["edited"]
    parts: Record = {}
    with ZipFile(path) as archive:
        if sorted(archive.namelist()) != sorted([*metadata, *sheets]):
            raise ValueError(f"Unexpected I5 ZIP members in {path.name}")
        total = sum(part.file_size for part in archive.infolist())
        if total > _LIMITS["max_uncompressed_bytes"]:
            raise ValueError(f"{path.name} exceeds uncompressed LoadLimits")
        for info in archive.infolist():
            name = info.filename
            if info.file_size > _LIMITS["max_compression_ratio"] * info.compress_size:
                raise ValueError(f"{name} exceeds compression ratio limit")
            if info.compress_type not in (ZIP_DEFLATED, ZIP_STORED):
                raise ValueError(f"Unexpected I5 compression for {name}")
            if name in sheets:
                digest = hashlib.sha256()
                with archive.open(info) as stream:
                    while chunk := stream.read(1024**2):
                        digest.update(chunk)
                if digest.hexdigest() != sheets[name]:
                    raise ValueError(f"Unexpected I5 worksheet XML in {name}")
            else:
                if archive.read(info) != metadata[name]:
                    raise ValueError(f"Unexpected metadata or relationship in {name}")
                ParserCreate(namespace_separator=" ").Parse(metadata[name], True)
            parts[name] = {
                "method": "deflate" if info.compress_type == ZIP_DEFLATED else "stored",
                "bytes": info.file_size,
                "compressed_bytes": info.compress_size,
                "crc32": f"{info.CRC:08x}",
            }
    return parts


def _space(cache: Path, rows: int) -> None:
    # Allow for the original, temporary and final copies even without compression.
    budget = 3 * (3 * rows * (20 * 80 + 32) + 64 * 1024)
    if shutil.disk_usage(cache).free < budget:
        raise OSError(f"Insufficient free space for I5, need {budget} bytes")


def jobs(cache: Path, size: str) -> list[Record]:
    """Prepare and verify one canonical source shared across all four modes."""
    rows = _ROWS[size]
    cache.mkdir(parents=True, exist_ok=True)
    _space(cache, rows)
    path = cache / f"i5-v1-3x{rows}x20.xlsx"
    manifest = path.with_suffix(".sha256")
    digest = sha256(path) if path.is_file() else ""
    if (
        not digest
        or not manifest.is_file()
        or manifest.read_bytes() != f"{digest}  {path.name}\n".encode()
    ):
        _create(path, rows)
        digest = sha256(path)
        if manifest.read_bytes() != f"{digest}  {path.name}\n".encode():
            raise ValueError(f"Invalid I5 cache {path.name}")
    reference = _reference(rows)
    parts = _inspect(path, reference, False)
    common = {
        "case": "I5",
        "profile": "alternating",
        "label": size,
        "participant": "ruxcel",
        "pair": None,
        "source": "path",
        "rows": rows,
        "columns": 20,
        "sheets": ["Data1", "Data2", "Data3"],
        "fixture": path.name,
        "input_sha256": digest,
        "input_bytes": path.stat().st_size,
        "uncompressed_bytes": sum(p["bytes"] for p in parts.values()),
        "max_ratio": max(p["bytes"] / p["compressed_bytes"] for p in parts.values()),
        "zip_format": "classic",
        "input_parts": parts,
        "sheet_sha256": reference,
        "load_limits": _LIMITS,
        "input_compression": f"zipfile Deflate, zlib {zlib.ZLIB_RUNTIME_VERSION}",
    }
    return [{**common, "mode": mode} for mode in _MODES]


def _check_cells(
    book: ruxcel.ReadWorkbook | ruxcel.Workbook, rows: int, edited: bool
) -> None:
    for index in _SHEETS:
        name = f"Data{index}"
        sheet = book.worksheet(name)
        if (
            sheet.name != name
            or sheet.column_width("C") != 18
            or sheet.row_height(2) != 24
        ):
            raise ValueError(f"Unexpected layout in {name}")
        for row in range(1, rows + 1):
            for col, letter in enumerate(_COLUMNS, 1):
                address = f"{letter}{row}"
                cell = sheet.cell(address)
                kind = cell.type
                n = 10_000_000 * index + 20 * (row - 1) + col
                if row == 1 and col in (2, 5):
                    valid = kind == ruxcel.CellType.EMPTY and cell.value == ""
                elif row == 2 and col == 3:
                    url = f"https://example.com/sheet-{index}"
                    valid = (
                        kind == ruxcel.CellType.LINK
                        and cell.value == url
                        and cell.link.url == url
                    )
                elif col % 2 == 0:
                    valid = kind == ruxcel.CellType.TEXT and cell.value == f"item-{n}"
                else:
                    expected = -1 if edited and index == 2 and address == "A3" else n
                    valid = kind == ruxcel.CellType.NUMBER and cell.number == expected
                if not valid:
                    raise ValueError(
                        f"Unexpected {name}!{address}: {kind} {cell.value!r}"
                    )


def run(job: Record, cache: Path) -> dict[str, object]:
    """Time one open or only save(path), keeping full validation outside peak RSS."""
    path = cache / job["fixture"]
    rows, mode = job["rows"], job["mode"]
    if mode not in _MODES or rows != _ROWS[job["label"]]:
        raise ValueError("Unknown I5 mode or size")
    if sha256(path) != job["input_sha256"] or path.stat().st_size != job["input_bytes"]:
        raise ValueError(f"Invalid I5 input {path.name}")
    _space(cache, rows)
    edited = mode == "save_edit"
    result: Record = {"input_sha256": job["input_sha256"], "reopened": False}
    try:
        if mode in ("open_read", "open_edit"):
            opener = (
                ruxcel.Workbook.open_read
                if mode == "open_read"
                else ruxcel.Workbook.open_edit
            )
            rss = rss_kib()
            start = perf_counter_ns()
            opened = opener(path)
            elapsed = perf_counter_ns() - start
            peak = peak_kib()
            _check_cells(opened, rows, False)
        else:
            folder = cache / job["output_dir"]
            if not folder.resolve().is_relative_to(cache.resolve()):
                raise ValueError("I5 output must be inside the cache")
            folder.mkdir(parents=True, exist_ok=True)
            output = folder / "result.xlsx"
            if output.exists():
                raise ValueError("I5 requires a fresh output")
            book = ruxcel.Workbook.open_edit(path)
            if edited:
                book.worksheet("Data2").write("A3", number=-1)
            rss = rss_kib()
            start = perf_counter_ns()
            book.save(output)
            elapsed = perf_counter_ns() - start
            peak = peak_kib()
            del book
            result["size_bytes"] = output.stat().st_size
            result["output_parts"] = _inspect(output, job["sheet_sha256"], edited)
            if job["label"] == "control" or job.get("reopen"):
                _check_cells(ruxcel.Workbook.open_read(output), rows, edited)
                result["reopened"] = True
    except (BadZipFile, zlib.error) as error:
        raise ValueError(f"Invalid I5 ZIP: {error}") from error
    finally:
        if sha256(path) != job["input_sha256"]:
            raise ValueError(f"Original I5 input changed: {path.name}")
    return {**result, "rss_kib": rss, "peak_kib": peak, "elapsed_ns": elapsed}
