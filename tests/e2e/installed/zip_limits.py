from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

import pytest
from workbook import assert_package_relationships

import ruxcel


def _compressed_bytes(data: bytes, entry: ZipInfo) -> bytes:
    offset = entry.header_offset
    assert data[offset : offset + 4] == b"PK\x03\x04"
    name = int.from_bytes(data[offset + 26 : offset + 28], "little")
    extra = int.from_bytes(data[offset + 28 : offset + 30], "little")
    start = offset + 30 + name + extra
    return data[start : start + entry.compress_size]


@pytest.mark.parametrize("edit", [False, True])
def test_patch_reuses_only_unchanged_deflate(edit: bool) -> None:
    # Arrange
    book = ruxcel.Workbook.new()
    book.add_worksheet("Keep").write_matrix("A1", [[i] for i in range(500)])
    book.add_worksheet("Change").write("A1", link="https://example.com/old")
    keep = "xl/worksheets/sheet1.xml"
    stored = "[Content_Types].xml"
    source = BytesIO()
    with (
        ZipFile(BytesIO(book.to_bytes())) as original,
        ZipFile(source, "w", compression=ZIP_DEFLATED, compresslevel=1) as archive,
    ):
        for name in original.namelist():
            contents = original.read(name)
            if name == keep:
                contents = b"\xef\xbb\xbf" + contents
            if name == "xl/workbook.xml":
                contents = contents.replace(
                    b'fullCalcOnLoad="1"', b'fullCalcOnLoad="0"'
                )
            method = ZIP_STORED if name == stored else ZIP_DEFLATED
            archive.writestr(name, contents, compress_type=method)
    data = source.getvalue()
    opened = ruxcel.Workbook.open_edit_bytes(data)
    url = "https://example.com/new" if edit else "https://example.com/old"

    # Act
    if edit:
        opened.worksheet("Change").write("A1", link=url)
    saved = opened.to_bytes()

    # Assert
    assert_package_relationships(saved)
    with ZipFile(BytesIO(data)) as before, ZipFile(BytesIO(saved)) as after:
        assert after.testzip() is None
        assert all(item.extract_version < 45 for item in after.infolist())
        assert after.getinfo(stored).compress_type == ZIP_DEFLATED
        assert after.read(stored) == before.read(stored)
        assert after.read(keep) == before.read(keep)
        assert _compressed_bytes(saved, after.getinfo(keep)) == _compressed_bytes(
            data, before.getinfo(keep)
        )
        workbook = ElementTree.fromstring(after.read("xl/workbook.xml"))
        (settings,) = workbook.findall("{*}calcPr")
        assert settings.get("fullCalcOnLoad") == ("1" if edit else "0")
        rels = after.read("xl/worksheets/_rels/sheet2.xml.rels")
        assert url.encode() in rels
    reopened = ruxcel.Workbook.open_read_bytes(saved)
    assert reopened.worksheet("Keep").cell("A500").number == 499
    assert reopened.worksheet("Change").cell("A1").link.url == url


@pytest.mark.parametrize("opened", [False, True], ids=["new", "edited"])
@pytest.mark.parametrize("render", [False, True], ids=["direct", "rendered"])
def test_small_workbooks_use_classic_zip(
    tmp_path: Path, opened: bool, render: bool
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Data").write("A1", text="Keep")
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    workbook.worksheet("Data").write("B1", error=ruxcel.ExcelError.NA)
    if render:
        workbook = ruxcel.Template.compile(workbook).render({})
    target = tmp_path / "report.xlsx"

    # Act
    data = workbook.to_bytes()
    workbook.save(target)

    # Assert
    for package in (data, target.read_bytes()):
        assert package[-22:-18] == b"PK\x05\x06"
        assert package[-42:-38] != b"PK\x06\x07"
        with ZipFile(BytesIO(package)) as archive:
            assert archive.testzip() is None
            for entry in archive.infolist():
                assert entry.extract_version < 45
                assert not entry.extra
                offset = entry.header_offset
                assert package[offset + 28 : offset + 30] == b"\x00\x00"

        sheet = ruxcel.Workbook.open_read_bytes(package).worksheet("Data")
        assert sheet.cell("A1").value == "Keep"
        assert sheet.cell("B1").error == ruxcel.ExcelError.NA


def test_zip_directory_overflow_preserves_workbook_and_target(tmp_path: Path) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Data").write("A1", text="Keep")
    original = source.to_bytes()
    target = tmp_path / "report.xlsx"
    target.write_bytes(original)
    package = BytesIO(original)
    with ZipFile(package, "a") as archive:
        for index in range(65_535 - len(archive.infolist())):
            archive.writestr(f"extra/{index}.xml", b"<x/>")
    workbook = ruxcel.Workbook.open_edit_bytes(package.getvalue())
    sheet = workbook.worksheet("Data")
    sheet.write("B2", link="https://example.org")
    sheet.write_matrix("C3", [[42]])

    # Act / Assert
    with pytest.raises(OSError, match="to_bytes.*ZIP64"):
        workbook.to_bytes()
    with pytest.raises(OSError, match=r"save.*report\.xlsx.*ZIP64"):
        workbook.save(target)
    assert target.read_bytes() == original
    assert list(tmp_path.iterdir()) == [target]
    assert sheet.cell("B2").link.url == "https://example.org"
    assert sheet.cell("C3").number == 42

    # Act
    sheet.cell("B2").clear()
    workbook.save(target)

    # Assert
    with ZipFile(target) as saved:
        assert len(saved.infolist()) == 65_535
        assert "xl/worksheets/_rels/sheet1.xml.rels" not in saved.namelist()
        xml = ElementTree.fromstring(saved.read("xl/worksheets/sheet1.xml"))
        assert xml.findtext(".//{*}c[@r='C3']/{*}v") == "42"
    assert target.read_bytes()[-42:-38] != b"PK\x06\x07"
    reopened = ruxcel.Workbook.open_read(target).worksheet("Data")
    assert reopened.cell("A1").value == "Keep"
    assert reopened.cell("C3").number == 42


def test_plain_writer_repeated_save_then_formatting(tmp_path: Path) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Data")
    sheet.write_matrix("A1", [[12.5, "item", True, None]])
    target = tmp_path / "plain.xlsx"

    # Act
    original = workbook.to_bytes()
    workbook.save(target)
    sheet.cell("A1").set_style(ruxcel.Style(number_format="0.00"))
    sheet.write("D1", text="")
    sheet.merge("A2:B2")
    changed = workbook.to_bytes()

    # Assert
    for package in [original, target.read_bytes()]:
        assert package[-42:-38] != b"PK\x06\x07"
        with ZipFile(BytesIO(package)) as archive:
            assert archive.testzip() is None
            assert all(item.extract_version < 45 for item in archive.infolist())
        plain = ruxcel.Workbook.open_read_bytes(package).worksheet("Data")
        assert plain.cell("A1").number == 12.5
        assert plain.cell("B1").value == "item"
        assert plain.cell("C1").boolean is True
        assert plain.cell("D1").type is ruxcel.CellType.EMPTY
    with ZipFile(BytesIO(changed)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        assert xml.find(".//{*}mergeCell[@ref='A2:B2']") is not None
    edited = ruxcel.Workbook.open_read_bytes(changed).worksheet("Data")
    assert edited.cell("A1").style.number_format == "0.00"
    assert edited.cell("D1").type is ruxcel.CellType.TEXT
