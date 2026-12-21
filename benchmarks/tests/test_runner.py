import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
import run
from common import pairs, series
from common.series import Record

_MODES = {"ruxcel": "matrix", "openpyxl": "write_only"}


@pytest.mark.parametrize(
    ("program", "timeout", "limit", "status", "reason"),
    [
        ("import time; time.sleep(2)", 0.01, 100_000, "timeout", "Exceeded"),
        ("import time; time.sleep(2)", 5, 1, "oom", "Observed"),
        ("raise SystemExit(17)", 5, 100_000, "error", "exit 17"),
    ],
)
def test_process_limits_and_unknown_exit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    program: str,
    timeout: float,
    limit: int,
    status: str,
    reason: str,
) -> None:
    # Arrange
    scripts = tmp_path / "benchmarks"
    scripts.mkdir()
    (scripts / "run.py").write_text(program)
    monkeypatch.setattr(series, "ROOT", tmp_path)
    monkeypatch.setattr(series, "CACHE", tmp_path)

    # Act
    result = series.launch(Path(sys.executable), {}, timeout=timeout, limit_kib=limit)

    # Assert
    assert result["status"] == status
    assert result["process_ns"] > 0
    assert reason in result["reason"]


def _measurements() -> list[Record]:
    # Opposite outliers in the two warmups make their exclusion observable.
    times = {
        "ruxcel": [1000, 7, 9, 10, 30, 31],
        "openpyxl": [1, 21, 22, 25, 48, 100],
    }
    return [
        {
            "job": 0,
            "profile": "numbers",
            "rows": 16,
            "pair": "openpyxl",
            "participant": participant,
            "input_sha256": "same-input",
            "phase": "warmup" if repeat == 0 else "measure",
            "repeat": repeat,
            "mode": _MODES[participant],
            "elapsed_ns": times[participant][repeat] * 1_000_000,
            "size_bytes": 1000,
            "peak_kib": 1024,
            "status": "ok",
            "validation": "passed",
        }
        for repeat in range(6)
        for participant in pairs.alternating("ruxcel", "openpyxl", repeat)
    ]


def test_ratio_uses_alternating_order_and_competitor_median_over_ruxcel() -> None:
    # Arrange
    rows = _measurements()

    # Act
    ratio = pairs.ratio(rows, "openpyxl", _MODES)

    # Assert
    expected_order = ["ruxcel", "openpyxl", "openpyxl", "ruxcel"] * 3
    assert [row["participant"] for row in rows] == expected_order
    assert ratio == 2.5
    assert pairs.result_cells(rows, "openpyxl", _MODES)[-1] == "2.500×"


@pytest.mark.parametrize(
    "change",
    [
        {"status": "timeout"},
        {"validation": "failed"},
        {"mode": "normal"},
        {"input_sha256": "different-input"},
        {"repeat": 3},
        {"phase": "pilot"},
    ],
)
def test_one_invalid_measurement_excludes_comparison(change: Record) -> None:
    # Arrange
    rows = _measurements()
    rows[-2].update(change)

    # Act
    ratio = pairs.ratio(rows, "openpyxl", _MODES)

    # Assert
    assert ratio is None
    assert pairs.result_cells(rows, "openpyxl", _MODES)[-1] == "—"


def test_reordered_or_missing_result_excludes_comparison() -> None:
    # Arrange
    rows = _measurements()
    swapped = [*rows[:-2], rows[-1], rows[-2]]

    # Act
    wrong_order = pairs.ratio(swapped, "openpyxl", _MODES)
    incomplete = pairs.ratio(rows[:-1], "openpyxl", _MODES)

    # Assert
    assert wrong_order is None
    assert incomplete is None


@pytest.mark.parametrize(("valid", "expected"), [(True, "normal"), (False, "write_only")])
def test_only_successful_pilots_select_mode(valid: bool, expected: str) -> None:
    # Arrange
    rows = _measurements()
    normal = {
        **rows[1],
        "phase": "pilot",
        "mode": "normal",
        "elapsed_ns": 10_000_000,
        "status": "ok" if valid else "incorrect",
        "validation": "passed" if valid else "failed",
    }
    streaming = {**rows[1], "phase": "pilot", "elapsed_ns": 20_000_000}

    # Act
    selected = pairs.choose([*rows, normal, streaming], "openpyxl")

    # Assert
    assert selected == expected


def test_no_successful_pilot_or_incomplete_coverage() -> None:
    # Arrange
    pilots = [
        {"phase": "pilot", "participant": "ruxcel", "mode": mode, "status": "error"}
        for mode in ("matrix", "chunks")
    ]

    # Act
    selected = pairs.choose(pilots, "ruxcel")

    # Assert
    assert selected is None
    with pytest.raises(ValueError, match="Pilot"):
        pairs.choose(pilots[:1], "ruxcel")


def test_summary_from_id_and_corrupt_raw(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    monkeypatch.setattr(series, "RESULTS", tmp_path)
    folder = series.directory("control")
    folder.mkdir()
    meta: Record = {
        "series": "control",
        "pair": "openpyxl",
        "stage": "main",
        "pilots": "pilot",
        "versions": {"openpyxl": "test"},
        "ruxcel": "test",
        "machine": {"python": "test"},
        "command": "python benchmarks/run.py",
        "inputs": [
            {
                "job": 0,
                "profile": "numbers",
                "rows": 16,
                "modes": _MODES,
                "input_sha256": "same-input",
                "pair": "openpyxl",
            }
        ],
    }
    meta["selected"] = [
        *meta["inputs"],
        {**meta["inputs"][0], "job": 1, "rows": 100000},
    ]
    for row in _measurements():
        series.record("control", row, {})
    series.save(meta)

    # Act
    run.summary("control")
    report = (folder / "summary.md").read_text()
    raw = folder / "raw.jsonl"
    digest = series.sha256(raw)
    raw.write_bytes(raw.read_bytes().replace(b"same-input", b"other-data", 1))

    # Assert
    assert "Series stopped before writing" in report
    assert "2.500×" in report
    assert "python benchmarks/run.py --summary control" in report
    assert meta["raw_sha256"] == digest
    with pytest.raises(ValueError, match="inconsistent"):
        run.summary("control")
    assert (folder / "summary.md").read_text() == report


def test_existing_id_is_not_overwritten(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    monkeypatch.setattr(series, "RESULTS", tmp_path)
    monkeypatch.setattr(series, "CACHE", tmp_path)
    monkeypatch.setattr(series, "verify_wheel", series.sha256)
    monkeypatch.setattr(series, "machine", dict)
    monkeypatch.setattr(series, "source_digest", Mock(return_value="unchanged"))
    folder = series.directory("existing")
    folder.mkdir()
    manifest = folder / "manifest.json"
    manifest.write_text('{"series":"existing"}')

    # Act
    with pytest.raises(FileExistsError):
        series.start("existing", manifest)

    # Assert
    assert manifest.read_text() == '{"series":"existing"}'


@pytest.mark.parametrize("pair", ["openpyxl", "xlsxwriter"])
def test_mode_selection_and_repeated_xml_reference_stay_local_to_pair_and_input(
    pair: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    def trial(_python: Path, job: Record) -> Record:
        name = f"{job['rows']}-{job['profile']}"
        if job["phase"] == "prepare":
            return {
                "status": "ok",
                "input_sha256": name,
                "cache_sha256": name,
                "input_bytes": 10,
                "fixture": name,
                "validation": "passed",
            }
        participant = job["participant"]
        reference = f"{name}-{participant}"
        if job["phase"] == "measure":
            assert job["warmup_xml_sha256"] == reference
        else:
            assert "warmup_xml_sha256" not in job
        elapsed = (10 if job["mode"] == pairs.MODES[participant][-1] else 20) * 1000000
        return {
            "elapsed_ns": elapsed,
            "peak_kib": 10,
            "rss_kib": 8,
            "xml_sha256": reference,
            "size_bytes": 20,
            "status": "ok",
            "validation": "passed",
        }

    def preflight(name: str, _wheel: Path) -> Record:
        series.directory(name).mkdir()
        return {
            "series": name,
            "ruxcel": "test",
            "wheel_sha256": "same",
            "command": "example",
            "machine": {"python": "test"},
            "generator": 1,
            "sources_sha256": "same",
        }

    monkeypatch.setattr(pairs, "python_for", Mock(return_value=Path(sys.prefix) / "bin/python"))
    monkeypatch.setattr(pairs, "SIZES", (16, 18))
    monkeypatch.setattr(pairs, "version", Mock(return_value="test"))
    monkeypatch.setattr(pairs, "source_digest", Mock(return_value="same"))
    monkeypatch.setattr(series, "RESULTS", tmp_path)
    monkeypatch.setattr(pairs, "start", preflight)
    monkeypatch.setattr(pairs, "launch", trial)

    # Act
    pairs.run("pilot", pair, tmp_path, "pilot", None)
    pairs.run("main", pair, tmp_path, "main", "pilot")
    meta, rows = series.load("main")

    # Assert
    assert len(meta["selected"]) == 8
    for job in meta["inputs"]:
        assert job["modes"] == {p: pairs.MODES[p][-1] for p in (pair, "ruxcel")}
        group = [r for r in rows if r["job"] == job["job"] and r["phase"] != "prepare"]
        assert pairs.ratio(group, pair, job["modes"]) == 1
    assert sum(r["phase"] == "measure" for r in rows) == 80
    assert sum(r["phase"] == "warmup" for r in rows) == 16

    # A manifest cannot relabel a valid measurement as another input.
    meta["selected"][0]["profile"] = "other"
    meta["inputs"][0]["profile"] = "other"
    series.save(meta)
    with pytest.raises(ValueError, match="does not match"):
        run.summary("main")


@pytest.mark.parametrize(("exit_code", "expected"), [(1, 2), (3, 1)])
def test_stop_both_pairs_only_for_an_incorrect_ruxcel_result(
    monkeypatch: pytest.MonkeyPatch, exit_code: int, expected: int
) -> None:
    # Arrange
    attempted: list[str] = []

    def launch(flags: list[str]) -> int:
        attempted.append(flags[flags.index("--pair") + 1])
        return exit_code

    monkeypatch.setattr(pairs, "python_for", Mock(return_value=Path(sys.executable)))
    monkeypatch.setattr(subprocess, "call", launch)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "run.py",
            "--case",
            "W1",
            "--check",
            "--all-pairs",
            "--wheel",
            "x.whl",
            "--series",
            "example",
        ],
    )

    # Act
    with pytest.raises(SystemExit) as failure:
        run.main()

    # Assert
    assert failure.value.code
    assert attempted == ["openpyxl", "xlsxwriter"][:expected]


def test_incorrect_ruxcel_control_keeps_evidence_and_returns_stop_code(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Arrange
    def trial(_python: Path, job: Record) -> Record:
        if job["phase"] == "prepare":
            return {
                "status": "ok",
                "input_sha256": "input",
                "cache_sha256": "cache",
                "input_bytes": 1,
                "fixture": "example",
                "validation": "passed",
            }
        assert job["participant"] == "ruxcel"
        return {"status": "incorrect", "reason": "Data!Q1", "validation": "failed"}

    def preflight(name: str, _wheel: Path) -> Record:
        series.directory(name).mkdir()
        return {
            "series": name,
            "command": "example",
            "sources_sha256": "same",
            "ruxcel": "test",
            "machine": {"python": "test"},
        }

    monkeypatch.setattr(pairs, "python_for", Mock(return_value=Path(sys.prefix) / "bin/python"))
    monkeypatch.setattr(pairs, "version", Mock(return_value="test"))
    monkeypatch.setattr(series, "RESULTS", tmp_path)
    monkeypatch.setattr(pairs, "start", preflight)
    monkeypatch.setattr(pairs, "launch", trial)

    # Act
    with pytest.raises(SystemExit) as failure:
        pairs.run("bad", "openpyxl", tmp_path, "check", None)
    _, rows = series.load("bad")

    # Assert
    assert failure.value.code == pairs.INCORRECT_RUXCEL
    assert len(rows) == 2
    assert rows[-1]["status"] == "incorrect"
    assert rows[-1]["reason"] == "Data!Q1"
