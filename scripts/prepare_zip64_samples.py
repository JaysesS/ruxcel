import subprocess
import sys
from io import BytesIO
from pathlib import Path
from struct import pack, unpack_from
from xml.etree import ElementTree
from zipfile import ZipFile

import ruxcel

SHEET = "xl/worksheets/sheet1.xml"
CASES = {"new": 10, "edited": 21}


def _controls(directory: Path) -> None:
    book = ruxcel.Workbook.new()
    book.add_worksheet("Data")
    style = ruxcel.Style(number_format="0.00", font=ruxcel.Font(bold=True))
    for branch, amount in CASES.items():
        if branch == "edited":
            book = ruxcel.Workbook.open_edit(directory / "zip32-new.xlsx")
        sheet = book.worksheet("Data")
        sheet.write("A1", number=amount, style=style)
        sheet.write("B1", formula=ruxcel.Formula("=A1*2", amount * 2))
        sheet.write("C1", error=ruxcel.ExcelError.NA)
        sheet.write("D1", text=branch)
        book.save(directory / f"zip32-{branch}.xlsx")


def _check_directory(data: bytes, count: int, extended: bool) -> None:
    end = len(data) - 22
    assert data[end : end + 4] == b"PK\x05\x06"
    assert data[-2:] == b"\0\0"
    local, total, size, offset = unpack_from("<HHII", data, end + 8)
    if extended:
        assert local == total == 0xFFFF
        signature, disk, position, disks = unpack_from("<4sIQI", data, end - 20)
        assert (signature, disk, position, disks) == (b"PK\x06\x07", 0, end - 76, 1)
        assert unpack_from("<4sQ", data, position) == (b"PK\x06\x06", 44)
        assert unpack_from("<QQQQ", data, position + 24) == (count, count, size, offset)
        end = position
    else:
        assert local == total == count
    assert offset + size == end
    assert data[offset : offset + 4] == b"PK\x01\x02"


def _parts(data: bytes, variant: str) -> dict[str, bytes]:
    result: dict[str, bytes] = {}
    with ZipFile(BytesIO(data)) as archive:
        entries = archive.infolist()
        _check_directory(data, len(entries), variant == "zip64-directory")
        assert archive.testzip() is None
        for entry in entries:
            name = entry.filename
            assert name not in result
            offset = entry.header_offset
            assert data[offset : offset + 4] == b"PK\x03\x04"
            version, flags = unpack_from("<HH", data, offset + 4)
            assert version == entry.extract_version
            assert flags == entry.flag_bits
            crc, compressed, size, length, extra = unpack_from("<IIIHH", data, offset + 14)
            assert crc == entry.CRC
            start = offset + 30
            assert data[start : start + length] == name.encode()
            start += length
            assert data[start : start + extra] == entry.extra
            if name == SHEET and variant != "zip32":
                assert version == 45
                assert size == compressed == 0xFFFFFFFF
                assert entry.extra == pack("<HHQQ", 1, 16, entry.file_size, entry.compress_size)
            else:
                assert version < 45
                assert extra == 0
                assert (size, compressed) == (entry.file_size, entry.compress_size)
            result[name] = archive.read(entry)
            ElementTree.fromstring(result[name])
    return result


def _verify(directory: Path, branch: str, amount: int) -> None:
    controls = _parts((directory / f"zip32-{branch}.xlsx").read_bytes(), "zip32")
    sheet_xml = ElementTree.fromstring(controls[SHEET])
    amount_cell = sheet_xml.find(".//{*}c[@r='A1']")
    assert amount_cell is not None
    styles = ElementTree.fromstring(controls["xl/styles.xml"])
    xf = styles.findall("{*}cellXfs/{*}xf")[int(amount_cell.attrib["s"])]
    font = styles.findall("{*}fonts/{*}font")[int(xf.attrib["fontId"])]
    assert font.find("{*}b") is not None
    number_format = xf.attrib["numFmtId"]
    code = styles.find(f"{{*}}numFmts/{{*}}numFmt[@numFmtId='{number_format}']")
    assert code is not None
    assert code.attrib["formatCode"] == "0.00"
    assert sheet_xml.findtext(".//{*}c[@r='A1']/{*}v") == str(amount)
    assert sheet_xml.findtext(".//{*}c[@r='B1']/{*}f") == "A1*2"
    assert sheet_xml.findtext(".//{*}c[@r='B1']/{*}v") == str(amount * 2)
    assert sheet_xml.findtext(".//{*}c[@r='C1'][@t='e']/{*}v") == "#N/A"
    for variant in ("zip32", "zip64-part", "zip64-directory"):
        path = directory / f"{variant}-{branch}.xlsx"
        data = path.read_bytes()
        assert _parts(data, variant) == controls
        for book in (ruxcel.Workbook.open_read(path), ruxcel.Workbook.open_edit_bytes(data)):
            sheet = book.worksheet("Data")
            assert sheet.cell("A1").number == amount
            style = sheet.cell("A1").style
            assert style.font is not None
            assert style.font.bold
            assert style.number_format == "0.00"
            assert sheet.cell("B1").formula.expression == "=A1*2"
            assert sheet.cell("B1").formula.cached_value == amount * 2
            assert sheet.cell("C1").error == ruxcel.ExcelError.NA
            assert sheet.cell("D1").value == branch
        print(f"{path.name}  {len(data)} bytes  {len(controls)} parts")


def main() -> None:
    if not __debug__:
        raise SystemExit("Run without -O to enable all fixture checks")
    directory = Path(sys.argv[1]).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    _controls(directory)
    subprocess.run(
        [
            "cargo",
            "run",
            "--locked",
            "--manifest-path",
            "src/adapters/Cargo.toml",
            "--example",
            "zip64_samples",
            str(directory),
        ],
        cwd=Path(__file__).resolve().parents[1],
        check=True,
    )
    for branch, amount in CASES.items():
        _verify(directory, branch, amount)


if __name__ == "__main__":
    main()
