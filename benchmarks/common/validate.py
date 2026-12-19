import posixpath
import re
import zlib
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO
from typing import TYPE_CHECKING
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

if TYPE_CHECKING:
    from ruxcel import Worksheet

_COLUMNS = "ABCDEFGHIJKLMNOPQRST"
_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_OFFICE_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_OFFICE = _OFFICE_NS + "/"
_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
_TYPES = "{http://schemas.openxmlformats.org/package/2006/content-types}"
_MIME = "application/vnd.openxmlformats-"
_SHEET = _MIME + "officedocument.spreadsheetml."
_CONTENT = {
    _OFFICE + "officeDocument": _SHEET + "sheet.main+xml",
    _OFFICE + "worksheet": _SHEET + "worksheet+xml",
    _OFFICE + "styles": _SHEET + "styles+xml",
    _OFFICE + "sharedStrings": _SHEET + "sharedStrings+xml",
    _OFFICE + "theme": _MIME + "officedocument.theme+xml",
    _OFFICE + "extended-properties": _MIME + "officedocument.extended-properties+xml",
    _REL + "/metadata/core-properties": _MIME + "package.core-properties+xml",
}


def _format_kind(code: str) -> str:
    # Compare displayed date/time fields, ignoring quotes, escapes and locale IDs.
    fields = re.sub(r'"[^"]*"|\\.|_.|\*.|\[[^]]*\]', "", code.lower()).split(";")[0]
    # Minutes in hh:mm:ss are not the month of the date.
    stamp = re.search(r"h+\W+m+\W+s+", fields)
    calendar = (
        fields if stamp is None else fields[: stamp.start()] + fields[stamp.end() :]
    )
    calendar = calendar.replace("am/pm", "")
    if "y" in calendar and "m" in calendar and "d" in calendar:
        if "h" in calendar or "s" in calendar:
            return "other"
        return "datetime" if stamp else "date"
    if fields == "@":
        return "text"
    if fields == "general" or re.fullmatch(r"[#,0.]+", fields):
        return "number"
    return "other"


def validate_sheet(sheet: "Worksheet", expected: list[list[object]]) -> None:
    """Compare every public cell against the typed matrix, including omitted blanks."""
    from ruxcel import CellType

    kinds = {
        type(None): CellType.EMPTY,
        str: CellType.TEXT,
        int: CellType.NUMBER,
        bool: CellType.BOOLEAN,
        date: CellType.DATE,
        datetime: CellType.DATETIME,
    }
    if sheet.name != "Data":
        raise ValueError(f"Expected sheet Data, got {sheet.name!r}")
    for row, values in enumerate(expected, 1):
        for column, value in zip(_COLUMNS, values, strict=True):
            address = f"{column}{row}"
            cell = sheet.cell(address)
            kind = cell.type
            if kind != kinds.get(type(value)):
                raise ValueError(f"Data!{address}: expected {value!r}, got {kind}")
            if isinstance(value, datetime):
                fmt = _format_kind(cell.style.number_format or "")
                matches = cell.datetime == value and fmt == "datetime"
            elif isinstance(value, date):
                fmt = _format_kind(cell.style.number_format or "")
                matches = cell.date == value and fmt == "date"
            elif isinstance(value, bool):
                matches = cell.boolean is value
            elif isinstance(value, int):
                matches = cell.number == value
            else:
                matches = cell.value == ("" if value is None else value)
            if not matches:
                raise ValueError(
                    f"Data!{address}: expected {value!r}, got {cell.value!r} ({kind})"
                )


def _relationships(archive: ZipFile) -> dict[str, tuple[str, str, str]]:
    """Resolve each relationship by owner and id before interpreting any worksheet data."""
    names = {entry.filename for entry in archive.infolist() if not entry.is_dir()}
    if len({name.lower() for name in archive.namelist()}) != len(archive.infolist()):
        raise ValueError("Duplicate ZIP part")
    types = ET.fromstring(archive.read("[Content_Types].xml"))
    if types.tag != _TYPES + "Types":
        raise ValueError("Invalid content types root")
    defaults: dict[str, str] = {}
    overrides: dict[str, str] = {}
    for entry in types:
        if entry.tag == _TYPES + "Override":
            key = entry.attrib["PartName"].removeprefix("/")
            if key not in names:
                raise ValueError(f"Missing part {key!r} referenced by content types")
            table = overrides
        elif entry.tag == _TYPES + "Default":
            key = entry.attrib["Extension"].lower()
            table = defaults
        else:
            raise ValueError(f"Invalid content types entry {entry.tag}")
        if key in table:
            raise ValueError(f"Duplicate content type for {key}")
        table[key] = entry.attrib["ContentType"]

    names.remove("[Content_Types].xml")
    mime = {
        name: overrides.get(name, defaults.get(name.rsplit(".", 1)[-1].lower(), ""))
        for name in names
    }
    relationships: dict[str, tuple[str, str, str]] = {}
    targets: set[str] = set()
    for part in sorted(name for name in names if name.endswith(".rels")):
        if mime[part] != _MIME + "package.relationships+xml":
            raise ValueError(f"{part}: wrong relationships MIME")
        base, folder = posixpath.split(posixpath.dirname(part))
        owner = posixpath.join(base, posixpath.basename(part)[:-5])
        if folder != "_rels" or (owner and owner not in names):
            raise ValueError(f"{part}: missing relationship owner")
        root = ET.fromstring(archive.read(part))
        if root.tag != f"{{{_REL}}}Relationships":
            raise ValueError(f"{part}: invalid root")
        ids: set[str] = set()
        for rel in root:
            rid = rel.attrib["Id"]
            kind = rel.attrib["Type"]
            if rel.tag != f"{{{_REL}}}Relationship" or not rid or rid in ids:
                raise ValueError(f"{part}: invalid relationship {rid!r}")
            if rel.get("TargetMode", "Internal") != "Internal":
                raise ValueError(f"{part} {rid}: unexpected external link")
            target = posixpath.normpath(
                posixpath.join(base, rel.attrib["Target"])
            ).lstrip("/")
            if kind not in _CONTENT or kind in relationships:
                raise ValueError(
                    f"{part} {rid}: unexpected or repeated relationship {kind}"
                )
            if target not in mime or mime[target] != _CONTENT[kind]:
                raise ValueError(
                    f"{part} {rid}: missing target or wrong MIME for {target!r}"
                )
            ids.add(rid)
            targets.add(target)
            relationships[kind] = owner, rid, target
    for part in names - targets:
        if not part.endswith(".rels"):
            raise ValueError(f"Unreferenced part {part}")
    return relationships


def _styles(xml: bytes) -> list[str]:
    root = ET.fromstring(xml)
    if root.tag != _MAIN + "styleSheet":
        raise ValueError("Unexpected styles root")
    codes = {
        0: "General",
        1: "0",
        2: "0.00",
        3: "#,##0",
        4: "#,##0.00",
        14: "m/d/yy",
        15: "d-mmm-yy",
        49: "@",
    }
    for item in root.findall(f"{_MAIN}numFmts/{_MAIN}numFmt"):
        index = int(item.attrib["numFmtId"])
        if index in codes:
            raise ValueError(f"Repeated number format {index}")
        codes[index] = item.attrib["formatCode"]
    result = []
    for xf in root.findall(f"{_MAIN}cellXfs/{_MAIN}xf"):
        index = int(xf.get("numFmtId", "0"))
        if index not in codes:
            raise ValueError(f"Missing or unexpected number format {index}")
        result.append(
            "number"
            if xf.get("applyNumberFormat") in ("0", "false")
            else _format_kind(codes[index])
        )
    return result


_ESCAPE = re.compile(r"_x([0-9a-fA-F]{4})_")


def _decode(text: str) -> str:
    return _ESCAPE.sub(lambda match: chr(int(match.group(1), 16)), text)


def _text(element: ET.Element) -> str:
    strings = element.findall(_MAIN + "t") + element.findall(f"{_MAIN}r/{_MAIN}t")
    return "".join(_decode(run.text or "") for run in strings)


def _strings(archive: ZipFile, path: str) -> list[str]:
    result = []
    with archive.open(path) as stream:
        events = ET.iterparse(stream, ("start", "end"))
        _, root = next(events)
        if root.tag != _MAIN + "sst":
            raise ValueError(f"{path}: invalid shared strings root")
        for event, item in events:
            if event == "end" and item.tag == _MAIN + "si":
                result.append(_text(item))
                root.clear()
    return result


def _serial(value: date, use_1904: bool) -> float:
    day = value.date() if isinstance(value, datetime) else value
    if use_1904:
        days = (day - date(1904, 1, 1)).days
    else:
        days = (day - date(1899, 12, 31)).days + int(day >= date(1900, 3, 1))
    if isinstance(value, datetime):
        return days + (value.hour * 3600 + value.minute * 60 + value.second) / 86400
    return days


def _matches(
    cell: ET.Element,
    value: object,
    strings: list[str],
    formats: list[str],
    use_1904: bool,
) -> bool:
    style = int(cell.get("s", "0"))
    if not 0 <= style < len(formats) or len(cell) > 1:
        return False
    kind = cell.get("t", "n")
    fmt = formats[style]
    text_format = isinstance(value, str) and fmt == "text"
    if not isinstance(value, date) and fmt != "number" and not text_format:
        return False
    if kind == "inlineStr":
        inline = cell.find(_MAIN + "is")
        return isinstance(value, str) and inline is not None and _text(inline) == value
    if value is None:
        return kind in ("n", "b", "str") and not len(cell)
    if not len(cell) or cell[0].tag != _MAIN + "v" or len(cell[0]):
        return False
    raw = cell[0].text or ""
    if isinstance(value, str):
        if kind == "s":
            index = int(raw)
            return 0 <= index < len(strings) and strings[index] == value
        return kind == "str" and _decode(raw) == value
    if isinstance(value, bool):
        return kind == "b" and raw in (("1", "true") if value else ("0", "false"))
    if kind != "n":
        return False
    if isinstance(value, date):
        required = "datetime" if isinstance(value, datetime) else "date"
        return (
            fmt == required and abs(float(raw) - _serial(value, use_1904)) * 86400 < 0.5
        )
    return type(value) is int and Decimal(raw) == value


def _worksheet(
    archive: ZipFile,
    path: str,
    expected: list[list[object]],
    strings: list[str],
    formats: list[str],
    use_1904: bool,
) -> None:
    with archive.open(path) as stream:
        events = ET.iterparse(stream, ("start", "end"))
        _, root = next(events)
        if root.tag != _MAIN + "worksheet":
            raise ValueError(f"{path}: invalid worksheet root")
        sheet_data = None
        row_number = 0
        parents = [root.tag]
        for event, item in events:
            if event == "start":
                if item.tag == _MAIN + "sheetData":
                    if sheet_data is not None or len(parents) != 1:
                        raise ValueError("Data: duplicate or misplaced sheetData")
                    sheet_data = item
                elif item.tag == _MAIN + "row" and parents[-1] != _MAIN + "sheetData":
                    raise ValueError(f"Data: misplaced row {item.get('r')}")
                elif item.tag == _MAIN + "c" and parents[-1] != _MAIN + "row":
                    raise ValueError(f"Data: misplaced cell {item.get('r')}")
                elif (
                    item.tag == _MAIN + "dimension"
                    and item.get("ref") != f"A1:T{len(expected)}"
                ):
                    raise ValueError(f"Data: incorrect dimension {item.get('ref')}")
                elif item.tag in (
                    _MAIN + "hyperlinks",
                    _MAIN + "mergeCells",
                    _MAIN + "tableParts",
                ):
                    raise ValueError(f"Data: unexpected {item.tag}")
                parents.append(item.tag)
                continue
            parents.pop()
            if item.tag != _MAIN + "row":
                continue
            row_number += 1
            if (
                sheet_data is None
                or item.get("r") != str(row_number)
                or row_number > len(expected)
            ):
                raise ValueError(
                    f"Data: unexpected row {item.get('r')}, expected row {row_number}"
                )
            cells = iter(item)
            cell = next(cells, None)
            for column, value in zip(_COLUMNS, expected[row_number - 1], strict=True):
                address = f"{column}{row_number}"
                if cell is None or cell.get("r") != address:
                    if value is None:
                        continue
                    actual = cell.get("r") if cell is not None else "end of row"
                    raise ValueError(f"Data!{address}: missing cell, found {actual}")
                try:
                    valid = cell.tag == _MAIN + "c" and _matches(
                        cell, value, strings, formats, use_1904
                    )
                except (ValueError, InvalidOperation) as error:
                    raise ValueError(
                        f"Data!{address}: invalid value or style"
                    ) from error
                if not valid:
                    actual = ET.tostring(cell, encoding="unicode")
                    raise ValueError(
                        f"Data!{address}: expected {value!r}, got {actual}"
                    )
                cell = next(cells, None)
            if cell is not None:
                raise ValueError(f"Data: extra cell {cell.get('r')}")
            sheet_data.clear()
        if row_number != len(expected):
            raise ValueError(f"Data: expected {len(expected)} rows, got {row_number}")


def _validate_package(archive: ZipFile, expected: list[list[object]]) -> None:
    links = _relationships(archive)
    owner, _, book = links[_OFFICE + "officeDocument"]
    sheet_owner, rid, sheet = links[_OFFICE + "worksheet"]
    if owner or sheet_owner != book:
        raise ValueError("Unexpected workbook or worksheet relationship owner")
    workbook = ET.fromstring(archive.read(book))
    sheets = workbook.findall(f"{_MAIN}sheets/{_MAIN}sheet")
    if (
        workbook.tag != _MAIN + "workbook"
        or len(sheets) != 1
        or sheets[0].get("name") != "Data"
    ):
        raise ValueError("Expected one worksheet named Data")
    if sheets[0].get(f"{{{_OFFICE_NS}}}id") != rid:
        raise ValueError("Data: worksheet relationship ID mismatch")
    properties = workbook.find(_MAIN + "workbookPr")
    system = properties.get("date1904", "0") if properties is not None else "0"
    if system not in ("0", "1", "true", "false"):
        raise ValueError(f"Invalid date1904 value {system!r}")

    formats = ["number"]
    strings = []
    for kind, (source, _, part) in links.items():
        if kind in (_OFFICE + "styles", _OFFICE + "sharedStrings") and source != book:
            raise ValueError(f"{part}: invalid workbook relationship")
        if kind == _OFFICE + "styles":
            formats = _styles(archive.read(part))
        elif kind == _OFFICE + "sharedStrings":
            strings = _strings(archive, part)
        elif part not in (book, sheet):
            ET.fromstring(archive.read(part))
    _worksheet(archive, sheet, expected, strings, formats, system in ("1", "true"))


def validate_matrix(
    data: bytes, expected: list[list[object]], *, reopen: bool = True
) -> None:
    """Check all XML parts and CRCs, then optionally verify the installed Ruxcel API."""
    try:
        # ZipFile verifies each CRC as its entry is consumed. The sheet and SST
        # are read incrementally, before constructing a separate read workbook.
        with ZipFile(BytesIO(data)) as archive:
            _validate_package(archive, expected)
    except (
        BadZipFile,
        ET.ParseError,
        LookupError,
        OSError,
        RuntimeError,
        zlib.error,
    ) as error:
        raise ValueError(f"Invalid XLSX package: {error}") from error
    if reopen:
        from ruxcel import Workbook

        try:
            validate_sheet(Workbook.open_read_bytes(data).worksheet("Data"), expected)
        except (OSError, TypeError, ValueError) as error:
            raise ValueError(f"Ruxcel round trip failed: {error}") from error
