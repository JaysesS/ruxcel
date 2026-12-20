import json
from pathlib import Path
from unittest.mock import patch

import pytest
from common.series import ROOT

from scripts.docs_versions import assemble
from scripts.site_w1 import render
from scripts.stage_docs import update_comparison


def stage_pages(tmp_path: Path) -> Path:
    archive = tmp_path / "archive"
    for name in ("dev", "0.1.0", "0.2.0"):
        folder = archive / name
        for route in ("api", "guides", "benchmarks", "search"):
            (folder / route).mkdir(parents=True)
            (folder / route / "index.html").write_text(name)
        (folder / "search/search_index.json").write_text("{}")
        (folder / "index.html").write_text(name)
        (folder / "benchmarks/index.html").write_text("<!-- W1 start -->Pending<!-- W1 end -->")
        (archive / f"{name}.json").write_text(
            json.dumps({"version": name, "revision": "a" * 40, "sha256": "1" * 64})
        )
    return archive


@pytest.mark.parametrize("release", ["0.1.0", "0.2.0"])
def test_w1_update_preserves_release_pages(tmp_path: Path, release: str) -> None:
    # Arrange
    archive = stage_pages(tmp_path)
    accepted = {"version": release, "wheel_sha256": "1" * 64, "revision": "a" * 40}

    # Act
    with patch("subprocess.check_output", return_value="Checked"):
        page = update_comparison(archive, accepted)
        original = page.read_bytes()
        update_comparison(archive, accepted)
    assemble(archive, tmp_path / "output")

    # Assert
    assert page.read_bytes() == original
    for name in ("dev", "0.1.0", "0.2.0", "latest"):
        base = tmp_path / "output" / name
        actual = "0.2.0" if name == "latest" else name
        assert ("Checked" in (base / "benchmarks/index.html").read_text()) == (actual == release)
        for route in ("api", "guides"):
            assert (base / route / "index.html").read_text() == actual


def test_reject_w1_for_another_wheel(tmp_path: Path) -> None:
    # Arrange
    archive = stage_pages(tmp_path)
    accepted = {"version": "0.2.0", "wheel_sha256": "2" * 64, "revision": "a" * 40}

    # Act
    with pytest.raises(ValueError, match="Unverified W1"):
        update_comparison(archive, accepted)

    # Assert
    assert "Pending" in (archive / "0.2.0/benchmarks/index.html").read_text()


def test_rebuild_approved_points_without_the_prototype() -> None:
    # Arrange
    accepted: dict[str, str] = {}
    for peer in ("openpyxl", "xlsxwriter"):
        series = f"w1-o20-repeat-main-{peer}"
        record = json.loads((ROOT / "benchmarks/results" / series / "manifest.json").read_bytes())
        accepted[peer] = series
        accepted[f"{peer}_sha256"] = record["raw_sha256"]
        accepted.update(
            version=record["ruxcel"],
            revision=record["commit"],
            sources_sha256=record["sources_sha256"],
            wheel_sha256=record["wheel_sha256"],
        )

    # Act
    html = render(accepted, "develop")
    points = json.loads(html.split('id="w1">')[1].split("</script>")[0])

    # Assert
    assert len(points) == 16
    assert {point["rows"] for point in points} == {10000, 100000}
    assert html.count("<tr>") == 33
    for field in ("version", "sources_sha256", "wheel_sha256", "openpyxl_sha256"):
        with pytest.raises(ValueError, match="W1 approval"):
            render({**accepted, field: "wrong"}, "main")
