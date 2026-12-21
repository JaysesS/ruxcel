"""O19 fixed modes, using unmodified W1 workers and validation."""

import argparse
import subprocess
import sys
import zlib
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.data import PROFILES, WIDTH
from common.pairs import complete, python_for
from common.series import Record, directory, launch, load, record, save, start
from run import repeat_jobs


def summary(series: str) -> str:
    meta, rows = load(series)
    lines = [
        f"# O19 · {series}",
        "",
        "[Parameters](manifest.json) · [Processes](raw.jsonl)",
        "",
        "Fixed modes outside the W1 ranking. Timing runs from workbook creation to XLSX bytes.",
        "Median [min–max] of five processes after warmup. Memory in MiB before validation.",
        "Growth is VmHWM minus VmRSS with the input ready in each process.",
        "",
        "| Profile | Rows | Mode | ms | Initial RSS | Peak RSS | Growth | XLSX, bytes |",
        "|---|---:|---|---:|---:|---:|---:|---:|",
    ]
    for i, job in enumerate(meta["jobs"]):
        group = [r for r in rows if r["job"] == i]
        row = [job["profile"], str(job["rows"]), job["mode"]]
        if complete(group, job["mode"]):
            for field, scale in (
                ("elapsed_ns", 1e6),
                ("rss_kib", 1024),
                ("peak_kib", 1024),
                ("extra_kib", 1024),
                ("size_bytes", 1),
            ):
                values = [r[field] / scale for r in group[1:]]
                row.append(f"{median(values):.3f} [{min(values):.3f}–{max(values):.3f}]")
        else:
            row.extend(["Incomplete series", "—", "—", "—", "—"])
        lines.append("| " + " | ".join(row) + " |")
    lines += [
        "",
        "```bash",
        meta["command"],
        f"python benchmarks/results/o19/fixed.py --summary {series}",
        "```",
    ]
    return "\n".join(lines) + "\n"


def measure(args: argparse.Namespace) -> None:
    meta = start(args.series, args.wheel)
    modes = [("ruxcel", mode) for mode in args.modes]
    if args.competitors:
        modes = [("openpyxl", "write_only"), ("xlsxwriter", "constant_memory")]
    versions: dict[str, str] = {}
    for name, _ in modes:
        if name != "ruxcel":
            versions[name] = subprocess.check_output(
                [
                    python_for(name),
                    "-c",
                    f"import platform,{name}; print(platform.python_version(),{name}.__version__)",
                ],
                text=True,
            ).strip()
            assert versions[name].split()[0] == meta["machine"]["python"]
    jobs: list[Record] = []
    for profile in args.profiles:
        spec: Record = {
            "case": "W1",
            "profile": profile,
            "rows": args.rows,
            "columns": WIDTH,
            "control": False,
        }
        prep = launch(Path(sys.executable), dict(**spec, mode="prepare"))
        if prep["status"] != "ok":
            raise ValueError(prep)
        spec.update(
            {k: prep[k] for k in ("input_sha256", "fixture", "cache_sha256", "input_bytes")}
        )
        for name, mode in modes:
            jobs.append(
                dict(
                    **spec,
                    pair="openpyxl" if name == "ruxcel" else name,
                    mode=mode,
                    participant=name,
                )
            )
    if args.reference:
        origin, _ = load(args.reference)
        baseline = origin["jobs"]
        indices = [baseline.index(job) for job in jobs]
        repeat_jobs(meta, baseline, args.reference, indices)
    meta.update(
        jobs=jobs,
        versions=versions,
        zlib=zlib.ZLIB_RUNTIME_VERSION,
        cache="W1 v1, OS cache not flushed",
        temp="target/benchmark-cache",
    )
    save(meta)
    try:
        for i, job in enumerate(jobs):
            name = job["participant"]
            python = Path(sys.executable) if name == "ruxcel" else python_for(name)
            digest = None
            for rep in range(6):
                trial = dict(
                    **job,
                    job=i,
                    phase="measure" if rep else "warmup",
                    repeat=rep,
                    warmup_xml_sha256=digest,
                )
                result = launch(python, trial)
                if result["status"] == "ok":
                    result["extra_kib"] = result["peak_kib"] - result["rss_kib"]
                    if not rep:
                        digest = result["xml_sha256"]
                record(args.series, trial, result)
                save(meta)
                print(args.series, job["profile"], job["mode"], rep, result, flush=True)
                if result["status"] != "ok" or result["validation"] != "passed":
                    raise ValueError(result)
    finally:
        if "raw_sha256" in meta:
            (directory(args.series) / "summary.md").write_text(summary(args.series))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--series")
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--reference")
    parser.add_argument("--rows", type=int, choices=[10000, 100000], default=10000)
    parser.add_argument(
        "--modes", nargs="+", default=["matrix", "chunks"], choices=["matrix", "chunks"]
    )
    parser.add_argument("--profiles", nargs="+", default=PROFILES, choices=PROFILES)
    parser.add_argument("--competitors", action="store_true")
    parser.add_argument("--summary")
    args = parser.parse_args()
    if args.summary:
        print(summary(args.summary), end="")
    else:
        measure(args)
