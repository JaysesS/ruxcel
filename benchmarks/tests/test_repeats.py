from pathlib import Path

import pytest
import run
from common import series
from common.series import Record


def test_repeated_inputs_pin_reference_and_preserve_candidate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(series, "RESULTS", tmp_path)
    series.directory("origin").mkdir()
    jobs: list[Record] = [{"input_sha256": k} for k in ("a", "b", "c")]
    origin: Record = {
        "series": "origin",
        "generator": 1,
        "threads_and_seed": {},
        "rss_limit_kib": 100,
        "timeout_s": 1,
        "machine": {"python": "test"},
        "wheel_sha256": "old",
        "sources_sha256": "initial",
        "commit": "before",
        "jobs": jobs,
    }
    series.record("origin", {"job": 1}, {"status": "ok"})
    series.save(origin)
    candidate = {
        **origin,
        "series": "candidate",
        "wheel_sha256": "new",
        "sources_sha256": "modified",
    }
    reference = {**candidate, "wheel_sha256": "old"}

    selected = run.repeat_jobs(candidate, jobs, "origin", [0, 2])
    again = run.repeat_jobs(reference, jobs, "origin", None)

    assert selected == [jobs[0], jobs[2]]
    assert again == jobs
    assert candidate["sources_sha256"] == "modified"
    assert reference["sources_sha256"] == "initial"
    assert reference["working_sources_sha256"] == "modified"
    for indices in ([0, 0], [3], [], [-1]):
        with pytest.raises(ValueError, match="Invalid job selection"):
            run.repeat_jobs(candidate, jobs, "origin", indices)
    with pytest.raises(ValueError, match="Input definitions"):
        run.repeat_jobs(candidate, jobs[::-1], "origin", None)
