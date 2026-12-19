import hashlib
from datetime import date, datetime
from pathlib import Path

import pytest
from common import cache, data


def test_p3_numbers_and_text_profiles() -> None:
    # Arrange
    rows = 16

    # Act
    numbers = cache.generate("numbers", rows)
    repeated = cache.generate("repeated", rows)
    unique = cache.generate("unique", rows)

    # Assert
    assert [v for row in numbers for v in row] == list(range(-100_000, -99_680))
    items = (v for row in repeated for v in row)
    distinct_items = (v for row in unique for v in row)
    for index, (item, distinct) in enumerate(zip(items, distinct_items, strict=True)):
        assert item == f"item-{index % 256:010d}"
        assert distinct == f"item-{index:010d}"
        assert len(str(item)) == len(str(distinct)) == 15


def test_p3_mixed_keeps_distinct_vocabularies_and_exact_types() -> None:
    # Arrange
    rows = 16

    # Act
    values = cache.generate("mixed", rows)

    # Assert
    assert values[0][8] == "uniq-0000000008"
    assert values[13][4] == "item-0000000008"
    assert {v for row in values for v in row[4:8]}.isdisjoint(
        v for row in values for v in row[8:12]
    )
    for index, row in enumerate(values):
        assert [type(v) for v in row] == (
            [int] * 4
            + [str] * 8
            + [bool, bool, date, date, datetime, datetime, type(None), str]
        )
        assert row[12:14] == [index % 2 == 0, index % 2 == 1]
        assert row[18:] == [None, ""]
    assert values[0][14:18] == [
        date(2020, 1, 15),
        date(2020, 1, 16),
        datetime.fromisoformat("2020-01-17T12:34:56"),
        datetime.fromisoformat("2020-01-18T12:34:56"),
    ]


def test_control_round_trip_keeps_edge_cases(tmp_path: Path) -> None:
    # Arrange
    cache.prepare(tmp_path, "numbers", 16, control=True)
    cache.prepare(tmp_path, "mixed", 16, control=True)

    # Act
    numbers = cache.load_matrix(tmp_path, "numbers", 16, control=True)
    mixed = cache.load_matrix(tmp_path, "mixed", 16, control=True)

    # Assert
    assert numbers[0][:3] == [0, 999_999_999_999_999, -999_999_999_999_999]
    assert mixed[0][8:12] == ["Чай & <кофе>", "  text  ", "=1+1", "https://example.com"]
    assert mixed[0][14] == date(2020, 2, 29)
    assert mixed[0][16] == datetime.fromisoformat("2020-02-29T00:00:00")
    assert mixed[0][18:] == [None, ""]


@pytest.mark.parametrize("profile", data.PROFILES)
def test_cache_hit_and_private_matrix(tmp_path: Path, profile: str) -> None:
    # Arrange
    expected = cache.generate(profile, 16)
    first = cache.prepare(tmp_path, profile, 16)
    fixture = tmp_path / str(first["fixture"])
    one = cache.load_matrix(tmp_path, profile, 16)
    one[0][0] = "changed"

    # Act
    second = cache.prepare(tmp_path, profile, 16)
    two, verified = cache.read_verified(tmp_path, profile, 16)

    # Assert
    assert first["cache_hit"] is False
    assert second == {**first, "cache_hit": True}
    assert second == {**verified, "cache_hit": True}
    assert second["input_bytes"] == fixture.stat().st_size
    assert second["cache_sha256"] == hashlib.sha256(fixture.read_bytes()).hexdigest()
    assert second["input_sha256"] == data.matrix_hash(expected) == data.matrix_hash(two)
    assert two == expected


def test_repeated_values_share_objects_after_load(tmp_path: Path) -> None:
    # Arrange
    cache.prepare(tmp_path, "repeated", 16)
    cache.prepare(tmp_path, "mixed", 65)

    # Act
    repeated = cache.load_matrix(tmp_path, "repeated", 16)
    mixed = cache.load_matrix(tmp_path, "mixed", 65)

    # Assert
    assert repeated[0][0] is repeated[12][16]
    assert mixed[0][4] is mixed[64][4]
    assert mixed[0][15] is mixed[1][14]
    assert mixed[0][17] is mixed[1][16]


def test_keys_separate_control_size_profile_and_versions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    baseline = cache.prepare(tmp_path, "numbers", 16)

    # Act
    variants = [
        cache.prepare(tmp_path, "numbers", 16, control=True),
        cache.prepare(tmp_path, "numbers", 17),
        cache.prepare(tmp_path, "mixed", 16),
    ]
    with monkeypatch.context() as changes:
        changes.setattr(cache, "CACHE_VERSION", cache.CACHE_VERSION + 1)
        variants.append(cache.prepare(tmp_path, "numbers", 16))
    with monkeypatch.context() as changes:
        changes.setattr(data, "VERSION", data.VERSION + 1)
        variants.append(cache.prepare(tmp_path, "numbers", 16))

    # Assert
    assert all(v["cache_hit"] is False for v in variants)
    assert len({v["fixture"] for v in [baseline, *variants]}) == len(variants) + 1
    assert cache.prepare(tmp_path, "numbers", 16)["cache_hit"] is True


@pytest.mark.parametrize("damage", ["json", "bytes", "typed", "missing", "no-digest"])
def test_worker_rejects_damaged_input_and_prepare_repairs_it(
    tmp_path: Path, damage: str
) -> None:
    # Arrange
    first = cache.prepare(tmp_path, "mixed", 16)
    fixture = tmp_path / str(first["fixture"])
    if damage == "json":
        fixture.write_bytes(b"not JSON\n")
    elif damage == "bytes":
        # A leading space keeps the typed sequence unchanged.
        fixture.write_bytes(b" " + fixture.read_bytes())
    elif damage == "typed":
        manifest = fixture.with_suffix(".sha256")
        digest = str(first["input_sha256"]).encode()
        manifest.write_bytes(manifest.read_bytes().replace(digest, b"0" * 64))
    elif damage == "missing":
        fixture.unlink()
    else:
        fixture.with_suffix(".sha256").unlink()

    # Act
    with pytest.raises((ValueError, FileNotFoundError)):
        cache.load_matrix(tmp_path, "mixed", 16)
    repaired = cache.prepare(tmp_path, "mixed", 16)

    # Assert
    assert repaired == first
    assert cache.load_matrix(tmp_path, "mixed", 16) == cache.generate("mixed", 16)
