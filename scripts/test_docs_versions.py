from pathlib import Path

import pytest

from scripts.docs_versions import assemble


def test_latest_survives_late_release_and_dev_change(tmp_path: Path) -> None:
    # Arrange
    archive = tmp_path / "archive"
    for name in ("0.10.0", "0.2.0", "dev"):
        folder = archive / name
        (folder / "search").mkdir(parents=True)
        (folder / "search/search_index.json").write_text("{}")
        (folder / "index.html").write_text(name)

    # Act
    assemble(archive, tmp_path / "first")
    (archive / "dev/index.html").write_text("new development")
    assemble(archive, tmp_path / "next")

    # Assert
    for stage in ("first", "next"):
        assert (tmp_path / stage / "latest/index.html").read_text() == "0.10.0"
        assert (tmp_path / stage / "0.2.0/index.html").read_text() == "0.2.0"
    assert (tmp_path / "next/dev/index.html").read_text() == "new development"
    assert (tmp_path / "first/dev/index.html").read_text() == "dev"


def test_reject_incomplete_archive(tmp_path: Path) -> None:
    # Arrange
    archive = tmp_path / "archive"
    (archive / "1.0.0").mkdir(parents=True)
    dest = tmp_path / "pages"

    # Act
    with pytest.raises(ValueError, match="Incomplete website"):
        assemble(archive, dest)

    # Assert
    assert not dest.exists()
