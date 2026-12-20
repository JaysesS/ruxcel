"""Focused O18 check with W1 workers, outside the official pair rankings."""

import argparse
import subprocess
import sys
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.cache import prepare
from common.pairs import python_for
from common.series import CACHE, Record, directory, launch, load, record, save, start
from run import repeat_jobs


def summary(series: str) -> None:
    meta, rows = load(series)
    lines = [
        f"# O18 · {series}",
        "",
        "[Среда и вход](manifest.json) · [Процессы](raw.jsonl)",
        "",
        "Mixed × 20, от создания книги до bytes. Пик с входом до проверки XML.",
        "Разовая проверка без прогрева."
        if not meta["warmups"]
        else "Медиана и диапазон пяти процессов после прогрева. В рейтинг W1 не входит.",
        "",
        "| Режим | Строк | мс | МиБ | XLSX, байт |",
        "|---|---:|---:|---:|---:|",
    ]
    for i, job in enumerate(meta["jobs"]):
        group = [r for r in rows if r["job"] == i]
        if len(group) != meta["warmups"] + meta["repetitions"] or any(
            r["status"] != "ok" or r["validation"] != "passed" for r in group
        ):
            lines.append(f"| {job['mode']} | {job['rows']} | Неполная проверка | — | — |")
            continue
        row = [job["participant"] + " " + job["mode"], str(job["rows"])]
        for field, scale in (("elapsed_ns", 1e6), ("peak_kib", 1024), ("size_bytes", 1)):
            values = [r[field] / scale for r in group if r["phase"] == "measure"]
            cell = f"{median(values):.3f}"
            if len(values) > 1:
                cell += f" [{min(values):.3f}–{max(values):.3f}]"
            row.append(cell)
        lines.append("| " + " | ".join(row) + " |")
    lines += [
        "",
        "```bash",
        meta["command"],
        f"python benchmarks/results/o18/mixed.py --summary {series}",
        "```",
    ]
    (directory(series) / "summary.md").write_text("\n".join(lines) + "\n")


def measure(args: argparse.Namespace) -> None:
    n = 100_000 if args.large else 10_000
    info = prepare(CACHE, "mixed", n)
    info.pop("cache_hit")
    modes = [("ruxcel", "chunks")]
    if args.competitors:
        modes = [("openpyxl", "write_only"), ("xlsxwriter", "constant_memory")]
    jobs: list[Record] = [
        dict(
            case="W1",
            pair="openpyxl" if p == "ruxcel" else p,
            participant=p,
            profile="mixed",
            rows=n,
            columns=20,
            control=False,
            mode=m,
            **info,
        )
        for p, m in modes
    ]
    meta = start(args.series, args.wheel)
    if args.reference:
        repeat_jobs(meta, jobs, args.reference, None)
    if args.large:
        meta.update(warmups=0, repetitions=1)
        if not args.reference:
            original, _ = load("o18-mixed-a")
            if meta["wheel_sha256"] != original["wheel_sha256"]:
                raise ValueError("Expected the baseline wheel")
            meta.update(
                working_sources_sha256=meta["sources_sha256"],
                sources_sha256=original["sources_sha256"],
                commit=original["commit"],
                wheel_reference="o18-mixed-a",
            )
    meta.update(jobs=jobs)
    save(meta)
    for i, job in enumerate(jobs):
        p = job["participant"]
        python = Path(sys.executable)
        if p != "ruxcel":
            python = python_for(p)
            meta[p] = subprocess.check_output(
                [python, "-c", f"import {p}; print({p}.__version__)"], text=True
            ).strip()
        digest = None
        for rep in range(meta["warmups"] + meta["repetitions"]):
            trial = dict(
                **job,
                job=i,
                repeat=rep,
                phase="warmup" if rep < meta["warmups"] else "measure",
                warmup_xml_sha256=digest,
            )
            result = launch(python, trial)
            record(args.series, trial, result)
            save(meta)
            print(p, rep, result, flush=True)
            if result["status"] != "ok":
                summary(args.series)
                raise ValueError("Invalid sample")
            digest = result["xml_sha256"]
    summary(args.series)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--series")
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--reference")
    parser.add_argument("--large", action="store_true")
    parser.add_argument("--competitors", action="store_true")
    parser.add_argument("--summary")
    args = parser.parse_args()
    if args.summary:
        summary(args.summary)
    else:
        measure(args)
