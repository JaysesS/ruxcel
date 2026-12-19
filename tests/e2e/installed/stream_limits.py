import inspect
from io import BytesIO
from math import ceil
from pathlib import Path
from zipfile import ZipFile

import pytest
from workbook import _load_limit_package, _replace_zip_part

import ruxcel


def _source(data: bytes, as_path: bool, tmp_path: Path) -> bytes | Path:
    if as_path:
        path = tmp_path / "input.xlsx"
        path.write_bytes(data)
        return path
    return data


def _rows() -> bytes:
    book = ruxcel.Workbook.new()
    book.add_worksheet("Data").write_matrix(
        "A1", [["one"], ["two"], ["three"], ["four"]]
    )
    book.add_worksheet("Other").write("A1", number=1)
    return book.to_bytes()


@pytest.fixture
def multiple_blocks() -> bytes:
    book = ruxcel.Workbook.new()
    book.add_worksheet("Data").write_matrix("A1", [[i] for i in range(3000)])
    data = book.to_bytes()
    with ZipFile(BytesIO(data)) as archive:
        assert archive.getinfo("xl/worksheets/sheet1.xml").compress_size > 8192
    return data


@pytest.mark.parametrize("metadata", [False, True])
def test_scan_keeps_original_file_after_replace(
    multiple_blocks: bytes, metadata: bool, tmp_path: Path
) -> None:
    # Arrange
    source = tmp_path / "input.xlsx"
    source.write_bytes(multiple_blocks)
    replacement = tmp_path / "replacement.xlsx"
    replacement.write_bytes(_rows())
    config = ruxcel.BatchConfig(end_column="A", batch_size=73, metadata=metadata)

    # Act
    with ruxcel.scan_batches(source, sheet="Data", config=config) as scan:
        first = next(scan)
        replacement.replace(source)
        values = [row[0].number for batch in scan for row in batch.rows]
    with ruxcel.scan_batches(source, sheet="Data", config=config) as reopened:
        current = next(reopened)

    # Assert
    assert [row[0].number for row in first.rows] + values == list(range(3000))
    assert current.rows[0][0].value == "one"


@pytest.mark.parametrize("metadata", [False, True])
@pytest.mark.parametrize("damage", ["CRC", "uncompressed size"])
def test_scan_invalid_final_block_matches_bytes(
    multiple_blocks: bytes, metadata: bool, damage: str, tmp_path: Path
) -> None:
    # Arrange
    data = bytearray(multiple_blocks)
    name = "xl/worksheets/sheet1.xml"
    with ZipFile(BytesIO(data)) as archive:
        info = archive.getinfo(name)
    header = data.index(name.encode(), data.index(b"PK\x01\x02")) - 46
    field, value = (14, info.CRC ^ 1) if damage == "CRC" else (22, info.file_size - 1)
    for offset in (header + field + 2, info.header_offset + field):
        data[offset : offset + 4] = value.to_bytes(4, "little")
    config = ruxcel.BatchConfig(end_column="A", batch_size=73, metadata=metadata)
    prefixes: list[list[int]] = []

    # Act
    for as_path in [False, True]:
        source = _source(bytes(data), as_path, tmp_path)
        with ruxcel.scan_batches(source, sheet="Data", config=config) as scan:
            starts: list[int] = []
            with pytest.raises(OSError, match=rf"^scan_batches: .*{damage}$"):
                for batch in scan:
                    starts.append(batch.start_row)
            prefixes.append(starts)
            assert next(scan, None) is None

    # Assert
    assert prefixes[0] == prefixes[1]
    assert bool(prefixes[0]) is not metadata


def test_limits_signature() -> None:
    # Arrange
    defaults = [104_857_600, 1_073_741_824, 100, 128]
    config = ruxcel.BatchConfig(end_column="A")

    # Act
    parameters = inspect.signature(ruxcel.LoadLimits).parameters
    scan = inspect.signature(ruxcel.scan_batches).parameters

    # Assert
    assert list(parameters) == [
        "max_compressed_bytes",
        "max_uncompressed_bytes",
        "max_compression_ratio",
        "max_xml_depth",
    ]
    assert [p.default for p in parameters.values()] == defaults
    assert all(
        p.kind == inspect.Parameter.POSITIONAL_OR_KEYWORD for p in parameters.values()
    )
    assert list(scan) == ["source", "sheet", "config", "load_limits"]
    assert scan["source"].kind == inspect.Parameter.POSITIONAL_OR_KEYWORD
    assert all(
        scan[name].kind == inspect.Parameter.KEYWORD_ONLY for name in list(scan)[1:]
    )
    assert scan["load_limits"].default is None

    # Act / Assert
    with pytest.raises(TypeError):
        ruxcel.LoadLimits(1, max_compressed_bytes=2)  # type: ignore[misc]
    with pytest.raises(TypeError):
        ruxcel.scan_batches(b"", ruxcel.LoadLimits(), sheet="Data", config=config)  # type: ignore[misc, arg-type]
    with pytest.raises(TypeError):
        ruxcel.scan_batches(b"", sheet="Data", config=config, load_limits=False)  # type: ignore[arg-type]


@pytest.mark.parametrize("as_path", [False, True])
@pytest.mark.parametrize("metadata", [False, True])
def test_scan_inclusive_limits(as_path: bool, metadata: bool, tmp_path: Path) -> None:
    # Arrange
    data = _load_limit_package()
    source = _source(data, as_path, tmp_path)
    config = ruxcel.BatchConfig(end_column="B", metadata=metadata)
    with ZipFile(BytesIO(data)) as archive:
        total = sum(item.file_size for item in archive.infolist())
    bounds = [len(data), total, 10, 17]
    keys = list(inspect.signature(ruxcel.LoadLimits).parameters)

    # Act
    for limits in [
        ruxcel.LoadLimits(*bounds),
        ruxcel.LoadLimits(len(data)),
        ruxcel.LoadLimits(len(data), total, max_compression_ratio=10, max_xml_depth=17),
        ruxcel.LoadLimits(**dict(zip(keys, bounds, strict=True))),
    ]:
        with ruxcel.scan_batches(
            source=source, sheet="Sales", config=config, load_limits=limits
        ) as scan:
            batches = list(scan)
        options = ruxcel.OpenOptions(load_limits=limits)
        book = (
            ruxcel.Workbook.open_read(source, options)
            if isinstance(source, Path)
            else ruxcel.Workbook.open_read_bytes(source, options)
        )

        # Assert
        assert (
            batches[0].rows[1][1].value
            == book.worksheet("Sales").cell("B2").value
            == "Original"
        )

    # Act / Assert
    for index, reason in enumerate(
        ["compressed size", "uncompressed size", "compression ratio", "nesting depth"]
    ):
        lower = bounds.copy()
        lower[index] -= 1
        limits = ruxcel.LoadLimits(*lower)
        with ruxcel.scan_batches(
            source, sheet="Sales", config=config, load_limits=limits
        ) as scan:
            with pytest.raises(
                OSError, match=rf"^scan_batches: .*exceeds {reason} limit$"
            ):
                next(scan)
            assert next(scan, None) is None


@pytest.mark.parametrize("as_path", [False, True])
@pytest.mark.parametrize("metadata", [False, True])
def test_trusted_source_ratio(as_path: bool, metadata: bool, tmp_path: Path) -> None:
    # Arrange
    book = ruxcel.Workbook.new()
    text = "a" * 32767
    book.add_worksheet("Data").write("A1", text=text)
    data = book.to_bytes()
    source = _source(data, as_path, tmp_path)
    config = ruxcel.BatchConfig(end_column="A", metadata=metadata)
    with ZipFile(BytesIO(data)) as archive:
        part = archive.getinfo("xl/sharedStrings.xml")
        ratio = ceil(part.file_size / part.compress_size)
    assert ratio > 100

    # Act / Assert
    for scan in [
        ruxcel.scan_batches(source, sheet="Data", config=config),
        ruxcel.scan_batches(
            source=source, sheet="Data", config=config, load_limits=None
        ),
        ruxcel.scan_batches(
            source, sheet="Data", config=config, load_limits=ruxcel.LoadLimits()
        ),
    ]:
        with (
            scan,
            pytest.raises(
                OSError, match="^scan_batches: XLSX exceeds compression ratio limit$"
            ),
        ):
            next(scan)

    # Act
    limits = ruxcel.LoadLimits(max_compression_ratio=ratio)
    with ruxcel.scan_batches(
        source, sheet="Data", config=config, load_limits=limits
    ) as scan:
        batches = list(scan)

    # Assert
    assert batches[0].rows[0][0].value == text


@pytest.mark.parametrize("as_path", [False, True])
@pytest.mark.parametrize("metadata", [False, True])
@pytest.mark.parametrize("column", ["A", "B"])
def test_scan_depth_failure_keeps_complete_batches(
    as_path: bool, metadata: bool, column: str, tmp_path: Path
) -> None:
    # Arrange
    deep = "<ext>" * 12 + "<x/>" + "</ext>" * 12
    data = _replace_zip_part(
        _rows(),
        "xl/worksheets/sheet1.xml",
        lambda xml: xml.replace(
            '<c r="A4" t="s"><v>3</v></c>',
            f'<c r="{column}4" t="inlineStr"><is><t>4</t>{deep}</is></c>',
        ),
    )
    source = _source(data, as_path, tmp_path)
    config = ruxcel.BatchConfig(end_column="A", batch_size=2, metadata=metadata)
    limits = ruxcel.LoadLimits(max_xml_depth=16)

    # Act
    with ruxcel.scan_batches(
        source, sheet="Other", config=config, load_limits=limits
    ) as other:
        unaffected = list(other)
    with ruxcel.scan_batches(
        source, sheet="Data", config=config, load_limits=limits
    ) as scan:
        first = None if metadata else next(scan)

        # Act / Assert
        with pytest.raises(
            OSError, match="^scan_batches: XML exceeds nesting depth limit$"
        ):
            next(scan)
        assert next(scan, None) is None
        if first is not None:
            assert [row[0].value for row in first.rows] == ["one", "two"]
        assert unaffected[0].rows[0][0].number == 1


@pytest.mark.parametrize(
    "part",
    [
        "xl/workbook.xml",
        "xl/_rels/workbook.xml.rels",
        "[Content_Types].xml",
        "xl/styles.xml",
        "xl/sharedStrings.xml",
    ],
)
def test_scan_checks_metadata_xml_depth(part: str) -> None:
    # Arrange
    deep = "<ext>" * 15 + "<x/>" + "</ext>" * 15
    source = _replace_zip_part(
        _rows(),
        part,
        lambda xml: xml[: xml.rindex("</")] + deep + xml[xml.rindex("</") :],
    )
    config = ruxcel.BatchConfig(end_column="A")
    limits = ruxcel.LoadLimits(max_xml_depth=16)

    # Act / Assert
    with (
        ruxcel.scan_batches(
            source, sheet="Data", config=config, load_limits=limits
        ) as scan,
        pytest.raises(OSError, match="^scan_batches: XML exceeds nesting depth limit$"),
    ):
        next(scan)


@pytest.mark.parametrize("as_path", [False, True])
@pytest.mark.parametrize("metadata", [False, True])
def test_unread_sheet_declared_limits(
    as_path: bool, metadata: bool, tmp_path: Path
) -> None:
    # Arrange
    data = _replace_zip_part(
        _rows(),
        "xl/worksheets/sheet2.xml",
        lambda xml: xml.replace("</worksheet>", " " * 30000 + "</worksheet>"),
    )
    config = ruxcel.BatchConfig(end_column="A", metadata=metadata)
    with ZipFile(BytesIO(data)) as archive:
        unread = archive.getinfo("xl/worksheets/sheet2.xml")
        total = sum(item.file_size for item in archive.infolist())
    source = _source(data, as_path, tmp_path)
    ratio = ceil(unread.file_size / unread.compress_size)
    assert ratio > 20

    # Act / Assert
    for limits, reason in [
        (ruxcel.LoadLimits(max_compression_ratio=ratio - 1), "compression ratio"),
        (
            ruxcel.LoadLimits(
                max_compression_ratio=ratio, max_uncompressed_bytes=total - 1
            ),
            "uncompressed size",
        ),
    ]:
        with (
            ruxcel.scan_batches(
                source, sheet="Data", config=config, load_limits=limits
            ) as scan,
            pytest.raises(
                OSError, match=f"^scan_batches: XLSX exceeds {reason} limit$"
            ),
        ):
            next(scan)


@pytest.mark.parametrize("as_path", [False, True])
@pytest.mark.parametrize("metadata", [False, True])
@pytest.mark.parametrize("part", ["xl/worksheets/sheet1.xml", "xl/sharedStrings.xml"])
def test_scan_counts_inflated_bytes(
    part: str, as_path: bool, metadata: bool, tmp_path: Path
) -> None:
    # Arrange
    data = bytearray(
        _replace_zip_part(
            _rows(),
            part,
            lambda xml: xml[: xml.rindex("</")] + " " * 12000 + xml[xml.rindex("</") :],
        )
    )
    with ZipFile(BytesIO(data)) as archive:
        total = sum(item.file_size for item in archive.infolist())
        info = archive.getinfo(part)
    directory = data.index(b"PK\x01\x02")
    header = data.index(part.encode(), directory) - 46
    assert data[header : header + 4] == b"PK\x01\x02"
    config = ruxcel.BatchConfig(end_column="A", metadata=metadata)
    ratio = ceil(info.file_size / info.compress_size) - 1
    assert ratio > 10

    # Act / Assert
    for field, value, limits, reason in [
        (
            22,
            info.file_size - 1,
            ruxcel.LoadLimits(max_uncompressed_bytes=total - 1),
            "uncompressed size",
        ),
        (
            22,
            ratio * info.compress_size,
            ruxcel.LoadLimits(max_compression_ratio=ratio),
            "compression ratio",
        ),
        (
            18,
            info.compress_size + 30,
            ruxcel.LoadLimits(max_compression_ratio=ratio),
            "compression ratio",
        ),
    ]:
        altered = data.copy()
        for offset in [header + field + 2, info.header_offset + field]:
            altered[offset : offset + 4] = value.to_bytes(4, "little")
        source = _source(bytes(altered), as_path, tmp_path)
        with ruxcel.scan_batches(
            source, sheet="Data", config=config, load_limits=limits
        ) as scan:
            with pytest.raises(
                OSError, match=f"^scan_batches: XLSX exceeds {reason} limit$"
            ):
                next(scan)
            assert next(scan, None) is None


def test_hyperlink_relationship_depth_requires_metadata() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Data").write("A1", link="https://example.org")
    deep = "<ext>" * 15 + "<x/>" + "</ext>" * 15
    source = _replace_zip_part(
        workbook.to_bytes(),
        "xl/worksheets/_rels/sheet1.xml.rels",
        lambda xml: xml.replace("</Relationships>", deep + "</Relationships>"),
    )
    limits = ruxcel.LoadLimits(max_xml_depth=16)
    plain = ruxcel.BatchConfig(end_column="A")
    linked = ruxcel.BatchConfig(end_column="A", metadata=True)

    # Act
    with ruxcel.scan_batches(
        source, sheet="Data", config=plain, load_limits=limits
    ) as scan:
        batches = list(scan)

    # Assert
    assert batches[0].rows[0][0].value == "https://example.org"

    # Act / Assert
    with (
        ruxcel.scan_batches(
            source, sheet="Data", config=linked, load_limits=limits
        ) as scan,
        pytest.raises(OSError, match="^scan_batches: XML exceeds nesting depth limit$"),
    ):
        next(scan)


@pytest.mark.parametrize("as_path", [False, True])
def test_late_uncompressed_limit_returns_valid_prefix(
    as_path: bool, tmp_path: Path
) -> None:
    # Arrange
    data = bytearray(_rows())
    name = "xl/worksheets/sheet1.xml"
    with ZipFile(BytesIO(data)) as archive:
        total = sum(item.file_size for item in archive.infolist())
        info = archive.getinfo(name)
        allowed = archive.read(name).index(b'<row r="4"')
    header = data.index(name.encode(), data.index(b"PK\x01\x02")) - 46
    for offset in (header + 24, info.header_offset + 22):
        data[offset : offset + 4] = allowed.to_bytes(4, "little")
    source = _source(bytes(data), as_path, tmp_path)
    config = ruxcel.BatchConfig(end_column="A", batch_size=2)
    limits = ruxcel.LoadLimits(max_uncompressed_bytes=total - info.file_size + allowed)

    # Act
    with ruxcel.scan_batches(
        source, sheet="Data", config=config, load_limits=limits
    ) as scan:
        first = next(scan)

        # Act / Assert
        with pytest.raises(
            OSError, match="^scan_batches: XLSX exceeds uncompressed size limit$"
        ):
            next(scan)
        assert [row[0].value for row in first.rows] == ["one", "two"]
        assert next(scan, None) is None


@pytest.mark.parametrize("as_path", [False, True])
@pytest.mark.parametrize("metadata", [False, True])
@pytest.mark.parametrize("padding", [4500, 8500])
def test_actual_ratio_failure_preserves_previous_batch(
    as_path: bool, metadata: bool, padding: int, tmp_path: Path
) -> None:
    # Arrange
    name = "xl/worksheets/sheet1.xml"
    data = bytearray(
        _replace_zip_part(
            _rows(),
            name,
            lambda xml: xml.replace('<row r="4"', " " * padding + '<row r="4"'),
        )
    )
    with ZipFile(BytesIO(data)) as archive:
        info = archive.getinfo(name)
        ratio = ceil(info.file_size / info.compress_size) - 1
        assert archive.read(name).index(b"</row>") < info.compress_size * ratio
    header = data.index(name.encode(), data.index(b"PK\x01\x02")) - 46
    for offset in (header + 20, info.header_offset + 18):
        data[offset : offset + 4] = (info.compress_size + 30).to_bytes(4, "little")
    source = _source(bytes(data), as_path, tmp_path)
    config = ruxcel.BatchConfig(end_column="A", batch_size=2, metadata=metadata)
    limits = ruxcel.LoadLimits(max_compression_ratio=ratio)

    # Act
    with ruxcel.scan_batches(
        source, sheet="Data", config=config, load_limits=limits
    ) as scan:
        first = None if metadata else next(scan)

        # Act / Assert
        with pytest.raises(
            OSError, match="^scan_batches: XLSX exceeds compression ratio limit$"
        ):
            next(scan)
        assert next(scan, None) is None
        if first is not None:
            assert [row[0].value for row in first.rows] == ["one", "two"]
