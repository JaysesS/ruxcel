import json
from pathlib import Path
from unittest.mock import patch

import pytest
from common.series import ROOT

from scripts.docs_versions import assemble
from scripts.site_w1 import render
from scripts.stage_docs import update_comparisons


def stage_pages(tmp_path: Path) -> Path:
    archive = tmp_path / "archive"
    for name in ("dev", "0.1.0", "0.2.0"):
        folder = archive / name
        (folder / "assets").mkdir(parents=True)
        for route in ("api", "guides", "benchmarks", "search"):
            (folder / route).mkdir(parents=True)
            (folder / route / "index.html").write_text(name)
        (folder / "search/search_index.json").write_text(
            '{"docs":[{"location":"benchmarks/","text":"Old method"}]}'
        )
        (folder / "index.html").write_text(name)
        (folder / "benchmarks/index.html").write_text(
            '<!-- W1 start -->Pending<!-- W1 end -->\n<div class="prose">'
            "<h2>Method</h2><p>Old method</p></div>\n<footer>Ruxcel</footer>"
        )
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
        (page,) = update_comparisons(archive, [accepted])
        original = page.read_bytes()
        update_comparisons(archive, [accepted])
    assemble(archive, tmp_path / "output")

    # Assert
    assert page.read_bytes() == original
    for name in ("dev", "0.1.0", "0.2.0", "latest"):
        base = tmp_path / "output" / name
        actual = "0.2.0" if name == "latest" else name
        comparison = (base / "benchmarks/index.html").read_text()
        assert ("Checked" in comparison) == (actual == release)
        assert ("<h2>Method</h2>" in comparison) == (actual != release)
        assert ("Old method" in (base / "search/search_index.json").read_text()) == (
            actual != release
        )
        assert "<footer>Ruxcel</footer>" in comparison
        if actual == release:
            for asset in ("benchmarks.css", "benchmarks.js"):
                assert (base / "assets" / asset).read_bytes() == (
                    ROOT / "docs/assets" / asset
                ).read_bytes()
        for route in ("api", "guides"):
            assert (base / route / "index.html").read_text() == actual


def test_reject_w1_for_another_wheel(tmp_path: Path) -> None:
    # Arrange
    archive = stage_pages(tmp_path)
    accepted = {"version": "0.2.0", "wheel_sha256": "2" * 64, "revision": "a" * 40}

    # Act
    with pytest.raises(ValueError, match="Unverified W1"):
        update_comparisons(archive, [accepted])

    # Assert
    assert "Pending" in (archive / "0.2.0/benchmarks/index.html").read_text()


def test_latest_displays_the_measured_version_and_keeps_its_own_api(tmp_path: Path) -> None:
    # Arrange
    archive = stage_pages(tmp_path)
    source = json.loads((ROOT / "benchmarks/results/site.json").read_bytes())
    receipt = {
        "version": source["version"],
        "revision": source["revision"],
        "sha256": source["wheel_sha256"],
    }
    (archive / "0.1.0.json").write_text(json.dumps(receipt))
    target = {
        "version": "0.2.0",
        "revision": "a" * 40,
        "wheel_sha256": "1" * 64,
        "measurements_from": "0.1.0",
    }
    output = tmp_path / "output"

    # Act
    update_comparisons(archive, [target, source])
    assemble(archive, output)

    # Assert
    original = (output / "0.1.0/benchmarks/index.html").read_text()
    assert "Measured on" not in original
    for version in ("0.2.0", "latest"):
        page = (output / version / "benchmarks/index.html").read_text()
        assert "Measured on Ruxcel 0.1.0" in page
        points = page.split('id="w1">')[1].split("</script>")[0]
        assert len(json.loads(points)) == 16
        assert points in original
        assert source["wheel_sha256"] in page
        assert (
            "Measured on Ruxcel 0.1.0"
            in (output / version / "search/search_index.json").read_text()
        )
        assert (output / version / "api/index.html").read_text() == "0.2.0"
    assert "Pending" in (output / "dev/benchmarks/index.html").read_text()


@pytest.mark.parametrize(
    ("source", "target"),
    [
        ({"wheel_sha256": "2" * 64}, {}),
        ({}, {"revision": "b" * 40}),
        ({}, {"measurements_from": "0.1.1"}),
        ({}, {"measurements_from": "0.2.0"}),
        ({"measurements_from": "0.2.0"}, {}),
        ({}, {"sources_sha256": "2" * 64}),
    ],
)
def test_reject_invalid_measurement_reference(
    tmp_path: Path, source: dict[str, str], target: dict[str, str]
) -> None:
    # Arrange
    archive = stage_pages(tmp_path)
    receipt = {"revision": "a" * 40, "wheel_sha256": "1" * 64}
    approvals = [
        {**receipt, "version": "0.1.0", **source},
        {**receipt, "version": "0.2.0", "measurements_from": "0.1.0", **target},
    ]

    # Act / Assert
    with pytest.raises(ValueError, match=r"Unverified W1 release|Invalid benchmark source"):
        update_comparisons(archive, approvals)


def test_pre_release_measurements_keep_their_build_identity() -> None:
    # Arrange
    measured = json.loads((ROOT / "benchmarks/results/site.json").read_bytes())
    approved = {
        **measured,
        "revision": "a" * 40,
        "wheel_sha256": "1" * 64,
        "measured_revision": measured["revision"],
        "measured_wheel_sha256": measured["wheel_sha256"],
    }

    # Act
    with patch("scripts.site_w1.revision_source_hash", return_value=measured["sources_sha256"]):
        html = render(approved, "main")

    # Assert
    assert "Pre-release build" in html
    assert "bench-intro" not in html
    assert "W1" not in html
    assert measured["revision"][:12] in html
    assert measured["wheel_sha256"] in html
    assert approved["wheel_sha256"] not in html
    with (
        patch("scripts.site_w1.revision_source_hash", return_value=measured["sources_sha256"]),
        pytest.raises(ValueError, match="W1 approval"),
    ):
        render({**approved, "measured_wheel_sha256": "2" * 64}, "main")


@pytest.mark.parametrize("hashes", [("wrong", "same"), ("same", "wrong")])
def test_reject_different_benchmark_sources(hashes: tuple[str, str]) -> None:
    # Arrange
    approved = {
        "revision": "a" * 40,
        "wheel_sha256": "1" * 64,
        "measured_revision": "b" * 40,
        "measured_wheel_sha256": "2" * 64,
        "sources_sha256": "same",
    }

    # Act / Assert
    with (
        patch("scripts.site_w1.revision_source_hash", side_effect=hashes),
        pytest.raises(ValueError, match="W1 sources differ"),
    ):
        render(approved, "main")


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
