import pytest
from common import pairs
from common.series import Record


def test_combined_summary_requires_correct_pilot_selection_and_matching_inputs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def data(pair: str) -> tuple[Record, list[Record]]:
        pilot = pair.endswith("-pilot")
        pair = pair.removesuffix("-pilot")
        job: Record = {
            "profile": "numbers",
            "pair": pair,
            "rows": 16,
            "job": 0,
            "input_sha256": "input",
            "cache_sha256": "cache",
            "modes": {},
        }
        selected: Record = {
            **job,
            "modes": {p: pairs.MODES[p][0] for p in (pair, "ruxcel")},
        }
        meta: Record = {
            "pair": pair,
            "pilot": pilot,
            "stage": "pilot" if pilot else "main",
            "pilots": pair + "-pilot",
            "versions": {pair: "version"},
            "machine": {"python": "test"},
            "generator": 1,
            "sources_sha256": "source",
            "writer_sha256": "writer",
            "wheel_sha256": "wheel",
            "ruxcel": "test",
            "threads_and_seed": {},
            "inputs": [job if pilot else selected],
            "selected": [selected],
        }
        if pilot:
            return meta, [
                {
                    "job": 0,
                    "phase": "pilot",
                    "participant": p,
                    "mode": mode,
                    "elapsed_ns": n + 1,
                    "status": "ok",
                    "validation": "passed",
                }
                for p in ("ruxcel", pair)
                for n, mode in enumerate(pairs.MODES[p])
            ]
        return meta, [
            {
                **job,
                "participant": p,
                "mode": selected["modes"][p],
                "phase": "warmup" if not i else "measure",
                "repeat": i,
                "elapsed_ns": 1 if p == "ruxcel" else 2,
                "size_bytes": 10,
                "peak_kib": 10,
                "validation": "passed",
                "status": "ok",
            }
            for i in range(6)
            for p in pairs.alternating("ruxcel", pair, i)
        ]

    ids = ("openpyxl", "xlsxwriter")
    results = {name: data(name) for p in ids for name in (p, p + "-pilot")}
    monkeypatch.setattr(pairs, "PROFILES", ("numbers",))
    monkeypatch.setattr(pairs, "SIZES", (16,))
    monkeypatch.setattr(pairs, "load", results.__getitem__)

    assert pairs.report(*ids).count("2.000×") == 2
    results["openpyxl"][1][-1]["validation"] = "failed"
    assert pairs.report(*ids).count("2.000×") == 1
    results["xlsxwriter"][0]["selected"][0]["modes"]["ruxcel"] = "chunks"
    with pytest.raises(ValueError, match="pilot selection"):
        pairs.report(*ids)
    results["xlsxwriter"][0]["wheel_sha256"] = "changed"
    results["xlsxwriter-pilot"][0]["wheel_sha256"] = "changed"
    with pytest.raises(ValueError, match="different inputs"):
        pairs.report(*ids)
