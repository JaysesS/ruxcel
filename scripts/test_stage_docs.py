import json
from email.message import Message
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import pytest

from scripts import stage_docs

RELEASE = {
    "version": "0.2.3",
    "wheel": "ruxcel-0.2.3-cp314-cp314-manylinux_2_34_x86_64.whl",
    "revision": "a" * 40,
    "sha256": "1" * 64,
}
URL = "https://files.pythonhosted.org/packages/" + RELEASE["wheel"]


def metadata(url: str = URL, *, yanked: bool = False) -> bytes:
    return json.dumps(
        {
            "info": {"name": "ruxcel", "version": RELEASE["version"], "yanked": False},
            "urls": [
                {
                    "yanked": yanked,
                    "filename": RELEASE["wheel"],
                    "url": url,
                    "packagetype": "bdist_wheel",
                    "digests": {"sha256": RELEASE["sha256"]},
                }
            ],
        }
    ).encode()


def test_delayed_wheel() -> None:
    # Arrange
    record = {**RELEASE, "wheel": RELEASE["wheel"].replace("314", "313")}

    # Act
    pending = stage_docs.verified_url(record, metadata(), RELEASE["revision"])
    ready = stage_docs.verified_url(RELEASE, metadata(), RELEASE["revision"])

    # Assert
    assert pending is None
    assert ready == URL


@pytest.mark.parametrize(
    ("key", "value"),
    [("revision", "b" * 40), ("version", "0.2.4"), ("version", "0.2.3rc1"), ("sha256", "2" * 64)],
)
def test_wrong_release_identity(key: str, value: str) -> None:
    # Arrange
    record = {**RELEASE, key: value}

    # Act / Assert
    with pytest.raises(ValueError, match=r"Invalid release identity|Unverified PyPI file"):
        stage_docs.verified_url(record, metadata(), RELEASE["revision"])


@pytest.mark.parametrize(
    "response",
    [
        metadata(URL.replace("files.pythonhosted.org", "test-files.pythonhosted.org")),
        metadata(yanked=True),
    ],
)
def test_bad_provenance(response: bytes) -> None:
    # Arrange
    record = RELEASE.copy()

    # Act / Assert
    with pytest.raises(ValueError, match="Unverified PyPI file"):
        stage_docs.verified_url(record, response, RELEASE["revision"])


def test_wrong_binary(tmp_path: Path) -> None:
    # Arrange
    with patch.object(stage_docs, "urlopen") as request:
        data = request.return_value.__enter__.return_value
        data.geturl.side_effect = ["https://pypi.org/pypi/ruxcel/0.2.3/json", URL]
        data.read.side_effect = [metadata(), b"other"]

        # Act
        with pytest.raises(ValueError, match="Downloaded wheel differs"):
            stage_docs.download(RELEASE, tmp_path, RELEASE["revision"])

    # Assert
    assert not (tmp_path / RELEASE["wheel"]).exists()


def test_reconcile_late_release_retry_and_recovery(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    monkeypatch.chdir(tmp_path)
    archive = tmp_path / "retained"
    newer = {**RELEASE, "version": "0.10.0", "wheel": RELEASE["wheel"].replace("0.2.3", "0.10.0")}
    records = [RELEASE, newer]
    dev = "b" * 40

    def export(revision: str, dest: Path) -> None:
        (dest / "dist").mkdir(parents=True)
        (dest / "dist/ruxcel.whl").touch()
        (dest / "search").mkdir()
        (dest / "search/search_index.json").write_text("{}")
        (dest / "index.html").write_text(revision if dest.name == "dev" else dest.name)

    def built(source: Path, *args: str | Path) -> Path:
        return source

    with (
        patch.object(stage_docs, "snapshot", side_effect=export),
        patch("subprocess.run"),
        patch.object(stage_docs, "build", side_effect=built) as build,
        patch.object(
            stage_docs, "download", side_effect=[None, Path("new.whl"), Path("late.whl")]
        ) as fetch,
    ):
        # Act
        stage_docs.reconcile(archive, tmp_path / "first", dev, records)
        stage_docs.reconcile(archive, tmp_path / "next", "d" * 40, records)
        build.side_effect = ValueError("Broken dev")
        with pytest.raises(ValueError, match="Broken dev"):
            stage_docs.reconcile(archive, tmp_path / "failed", dev, records)
        build.side_effect = built
        stage_docs.reconcile(archive, tmp_path / "recovered", dev, records)

    # Assert
    assert fetch.call_count == 3
    assert not (tmp_path / "first/0.2.3").exists()
    assert not (tmp_path / "failed").exists()
    for name in ("first", "next", "recovered"):
        assert (tmp_path / name / "latest/index.html").read_text() == "0.10.0"
    assert (tmp_path / "next/dev/index.html").read_text() == "d" * 40
    assert (tmp_path / "recovered/dev/index.html").read_text() == dev
    assert (tmp_path / "recovered/0.2.3/index.html").read_text() == "0.2.3"


def test_wait_for_missing_package(tmp_path: Path) -> None:
    # Arrange
    missing = HTTPError(
        "https://pypi.org/pypi/ruxcel/0.2.3/json", 404, "Not found", Message(), None
    )

    # Act
    with patch.object(stage_docs, "urlopen", side_effect=missing):
        result = stage_docs.download(RELEASE, tmp_path, RELEASE["revision"])

    # Assert
    assert result is None
    assert not list(tmp_path.iterdir())
