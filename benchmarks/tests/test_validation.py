from io import BytesIO
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

import pytest
from common import cache, pairs, validate
from common.writer import prepare_ruxcel

import ruxcel

_SHEET = "xl/worksheets/sheet1.xml"
_RELS = "xl/_rels/workbook.xml.rels"
_EMPTY = b'<c r="T2" t="inlineStr"><is><t></t></is></c>'


def _repack(source: bytes, part: str | None = None, old: bytes = b"", new: bytes = b"") -> bytes:
    output = BytesIO()
    with ZipFile(BytesIO(source)) as archive, ZipFile(output, "w", ZIP_STORED) as copy:
        if part is not None:
            assert part in archive.namelist()
        for path in reversed(archive.namelist()):
            content = archive.read(path)
            if path == part:
                if not old:
                    continue
                assert old in content
                content = content.replace(old, new, 1)
            copy.writestr(path, content)
    return output.getvalue()


@pytest.mark.parametrize(
    ("profile", "old", "new", "address"),
    [
        ("numbers", b'<c r="A1"><v>0</v></c>', b"", "A1"),
        ("numbers", b'<c r="A1">', b'<c r="A1" t="b">', "A1"),
        ("numbers", b"<v>999999999999999</v>", b"<v>999999999999999.1</v>", "B1"),
        ("numbers", b"<v>-99961</v>", b"<v>-99962</v>", "T2"),
        ("mixed", b'<c r="M1" t="b">', b'<c r="M1">', "M1"),
        ("mixed", b'<c r="O1" s="2">', b'<c r="O1">', "O1"),
        ("mixed", b'<c r="Q1" s="3">', b'<c r="Q1" s="2">', "Q1"),
        ("mixed", _EMPTY, b'<c r="S2" t="str"><v/></c>' + _EMPTY, "S2"),
        ("mixed", _EMPTY, b'<c r="T2"/>', "T2"),
        ("mixed", _EMPTY, b"", "T2"),
        ("mixed", b'<c r="T2"', b'<c r="U2"', "T2"),
    ],
)
def test_independent_check_rejects_bad_cell(
    profile: str, old: bytes, new: bytes, address: str
) -> None:
    # Arrange
    expected = cache.generate(profile, 2, control=True)
    original = prepare_ruxcel("matrix")(expected)

    # Act
    changed = _repack(original, _SHEET, old, new)

    # Assert
    with pytest.raises(ValueError, match=f"Data!{address}:"):
        validate.validate_matrix(changed, expected, reopen=False)


@pytest.mark.parametrize(
    ("part", "old", "new", "error"),
    [
        (_SHEET, b"", b"", "Missing part"),
        (_RELS, b"worksheets/sheet1.xml", b"worksheets/wrong.xml", "missing target"),
        ("xl/workbook.xml", b'r:id="rId1"', b'r:id="rId2"', "relationship ID"),
    ],
)
def test_independent_check_rejects_broken_package(
    part: str, old: bytes, new: bytes, error: str
) -> None:
    # Arrange
    expected = cache.generate("numbers", 2)
    original = prepare_ruxcel("matrix")(expected)

    # Act
    changed = _repack(original, part, old, new)

    # Assert
    with pytest.raises(ValueError, match=error):
        validate.validate_matrix(changed, expected, reopen=False)


@pytest.mark.parametrize(
    ("part", "old", "new"),
    [
        (None, b"", b""),
        (_SHEET, _EMPTY, b'<c r="S2"/>' + _EMPTY),
        ("xl/styles.xml", b'yyyy-mm-dd"', b'dd/mm/yyyy"'),
    ],
)
def test_equivalent_xlsx_is_accepted(part: str | None, old: bytes, new: bytes) -> None:
    # Arrange
    expected = cache.generate("mixed", 2, control=True)
    original = prepare_ruxcel("matrix")(expected)

    # Act
    packed = _repack(original, part, old, new)

    # Assert
    assert packed != original
    validate.validate_matrix(packed, expected, reopen=False)


def test_worker_reopens_ruxcel_output_after_timer_and_peak(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    prepared = cache.prepare(tmp_path, "mixed", 2, control=True)
    events: list[str] = []
    check_sheet = validate.validate_sheet

    def timer() -> int:
        events.append("clock")
        return len(events)

    def peak() -> int:
        events.append("peak")
        return 10

    def inspect(sheet: ruxcel.Worksheet, expected: list[list[object]]) -> None:
        events.append("reopen")
        check_sheet(sheet, expected)

    monkeypatch.setattr(pairs, "CACHE", tmp_path)
    monkeypatch.setattr(pairs, "perf_counter_ns", timer)
    monkeypatch.setattr(pairs, "rss_kib", lambda: 5)
    monkeypatch.setattr(pairs, "peak_kib", peak)
    monkeypatch.setattr(validate, "validate_sheet", inspect)

    # Act
    result = pairs.worker(
        {
            **prepared,
            "profile": "mixed",
            "rows": 2,
            "control": True,
            "pair": "openpyxl",
            "participant": "ruxcel",
            "mode": "matrix",
        }
    )

    # Assert
    assert result["elapsed_ns"] == 1
    assert result["size_bytes"] > 0
    assert events.index("peak") < events.index("reopen")


def test_repeated_zip_uses_only_fully_validated_xml_for_same_input() -> None:
    # Arrange
    from common.data import matrix_hash
    from common.recheck import verify

    rows = cache.generate("mixed", 2, control=True)
    data = prepare_ruxcel("matrix")(rows)
    repacked = _repack(data)
    other = _repack(data, _SHEET, _EMPTY, b'<c r="S2"/>' + _EMPTY)
    expected = matrix_hash(rows)
    reference, mode = verify(data, rows, expected, None, reopen=True)

    # Act
    same = verify(repacked, rows, expected, reference, reopen=True)
    changed = verify(other, rows, expected, reference, reopen=False)

    # Assert
    assert mode == "semantic"
    assert same == (reference, "identical-xml")
    assert changed[0] != reference
    assert changed[1] == "semantic"


@pytest.mark.parametrize(
    ("part", "old", "new", "reason"),
    [
        (_SHEET, _EMPTY, b"", "Data!T2: missing cell"),
        (_SHEET, b'<c r="Q1" s="3">', b'<c r="Q1" s="2">', "Data!Q1: expected"),
        (_RELS, b"worksheets/sheet1.xml", b"worksheets/wrong.xml", "missing target"),
        ("xl/styles.xml", b'yyyy-mm-dd"', b'General"', "Data!O1: expected"),
        ("docProps/core.xml", b"<?xml", b"<broken", "Invalid XLSX:"),
    ],
)
def test_repeated_input_rejects_bad_last_cell_style_relation_or_xml(
    part: str, old: bytes, new: bytes, reason: str
) -> None:
    # Arrange
    from common.data import matrix_hash
    from common.recheck import verify

    rows = cache.generate("mixed", 2, control=True)
    data = prepare_ruxcel("matrix")(rows)
    expected = matrix_hash(rows)
    reference, _ = verify(data, rows, expected, None, reopen=False)

    # Act
    changed = _repack(data, part, old, new)

    # Assert
    with pytest.raises(ValueError, match=reason):
        verify(changed, rows, expected, reference, reopen=False)
    with pytest.raises(ValueError, match="mutated"):
        verify(data, rows[:-1], expected, reference, reopen=False)


def test_datetime_format_requires_month_as_well_as_minutes() -> None:
    # Arrange
    expected = cache.generate("mixed", 2, control=True)
    original = prepare_ruxcel("matrix")(expected)

    # Act
    changed = _repack(original, "xl/styles.xml", b"yyyy-mm-dd hh:mm:ss", b"yyyy-dd hh:mm:ss")

    # Assert
    with pytest.raises(ValueError, match="Data!Q1:"):
        validate.validate_matrix(changed, expected, reopen=False)
