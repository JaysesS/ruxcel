"""One process per explicit-commit diagnostic, separate from W1."""

import argparse
import json
import os
import random
import subprocess
import sys
from pathlib import Path
from statistics import median
from time import perf_counter_ns as now
from typing import Any, cast

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.cache import prepare, read_verified
from common.data import PROFILES, matrix_hash
from common.measure import peak_kib, rss_kib
from common.series import (
    CACHE,
    ENV,
    Record,
    directory,
    load,
    record,
    save,
    sha256,
    start,
)
from run import repeat_jobs


def worker(job: Record) -> Record:
    import ruxcel

    n = job["rows"]
    empty = rss_kib()
    rows, info = read_verified(CACHE, job["profile"], n)
    assert all(job[k] == v for k, v in info.items())
    before = rss_kib()
    start_ns = now()
    book = ruxcel.Workbook.new()
    sheet = book.add_worksheet("Data")
    write = commit = 0
    pending = None
    step = 1000 if job["mode"] == "chunks" else n
    for i in range(0, n, step):
        t = now()
        sheet.write_matrix(f"A{i + 1}", cast(Any, rows if step == n else rows[i : i + step]))
        write += now() - t
        if i + step >= n:
            pending = rss_kib()
        t = now()
        book.commit()
        commit += now() - t
    assert pending is not None
    committed = rss_kib()
    metrics: Record = {}
    updates: dict[int, str] = {}
    if job["mode"] == "edit":
        rng = random.Random(19)
        order = [rng.randrange(i, min(i + 256, n)) for i in range(0, n, 256)]
        rng.shuffle(order)
        t = now()
        for i in order:
            assert sheet.cell(f"I{i + 1}").value == str(rows[i][8])
        metrics.update(random_ns=now() - t, blocks=len(order), read_kib=rss_kib())
        t = now()
        for i in range(n):
            assert sheet.cell(f"I{i + 1}").value == str(rows[i][8])
        metrics.update(sequential_ns=now() - t)
        t = now()
        for i in order:
            updates[i] = f"edit-{i}"
            sheet.write(f"I{i + 1}", text=updates[i])
        book.commit()
        metrics.update(scattered_ns=now() - t, scattered_kib=rss_kib())
        t = now()
        for j in range(1000):
            i = 250 + j % 16
            updates[i] = f"again-{j}"
            sheet.write(f"I{i + 1}", text=updates[i])
        book.commit()
        metrics.update(rewrite_ns=now() - t)
    ready = rss_kib()
    t = now()
    output = book.to_bytes()
    end = now()
    peak = peak_kib()
    after = rss_kib()
    assert matrix_hash(rows) == job["input_sha256"]
    for i, value in updates.items():
        rows[i][8] = value
    from common.recheck import verify

    digest, method = verify(
        output, rows, matrix_hash(rows), job.get("warmup_xml_sha256"), reopen=True
    )
    extension = sys.modules["ruxcel.ruxcel"].__file__
    assert extension is not None
    return dict(
        status="ok",
        validation="passed",
        extension_sha256=sha256(Path(extension)),
        elapsed_ns=end - start_ns,
        write_ns=write,
        commit_ns=commit,
        export_ns=end - t,
        empty_kib=empty,
        rss_kib=before,
        pending_kib=pending,
        committed_kib=committed,
        ready_kib=ready,
        after_kib=after,
        peak_kib=peak,
        size_bytes=len(output),
        xml_sha256=digest,
        check_method=method,
        **metrics,
    )


def summary(series: str) -> str:
    meta, rows = load(series)
    fields = [
        "write_ns",
        "commit_ns",
        "export_ns",
        "elapsed_ns",
        "empty_kib",
        "rss_kib",
        "pending_kib",
        "committed_kib",
        "ready_kib",
        "after_kib",
        "peak_kib",
        "size_bytes",
    ]
    if meta["warmups"]:
        fields += [
            "random_ns",
            "sequential_ns",
            "scattered_ns",
            "rewrite_ns",
            "read_kib",
            "scattered_kib",
        ]
    lines = [
        f"# O19 · {series}",
        "",
        "[Environment](manifest.json) · [Processes](raw.jsonl)",
        "",
        "Explicit commit diagnostics. Time in ms, RSS in MiB and size in bytes.",
        "Median [min–max] of five processes after warmup."
        if meta["warmups"]
        else "One process per input without warmup.",
        "",
        "| Profile | Rows | Mode | "
        + " | ".join(f.replace("_ns", " (ms)").replace("_kib", " (MiB)") for f in fields)
        + " |",
        "|---|---:|---|" + "---:|" * len(fields),
    ]
    for i, job in enumerate(meta["jobs"]):
        group = [r for r in rows if r["job"] == i and r["phase"] == "measure"]
        row = [job["profile"], str(job["rows"]), job["mode"]]
        for field in fields:
            scale = 1e6 if field.endswith("_ns") else 1024 if field.endswith("_kib") else 1
            values = [r[field] / scale for r in group if r["status"] == "ok"]
            cell = "—"
            if len(values) == meta["repetitions"]:
                cell = f"{median(values):.4f}"
                if len(values) > 1:
                    cell += f" [{min(values):.4f}–{max(values):.4f}]"
            row.append(cell)
        lines.append("| " + " | ".join(row) + " |")
    lines += [
        "",
        "```bash",
        meta["command"],
        f"python benchmarks/results/o19/phases.py --summary {series}",
        "```",
    ]
    if any(r["status"] != "ok" for r in rows):
        lines += ["", "The series stopped on error. See raw.jsonl for the cause."]
    return "\n".join(lines) + "\n"


def measure(args: argparse.Namespace) -> None:
    meta = start(args.series, args.wheel)
    meta.update(rss_limit_kib=None)
    if args.instrumented:
        meta.update(
            working_sources_sha256=meta["sources_sha256"],
            sources_sha256=args.instrumented,
            instrumented=True,
        )
    if not args.edit:
        meta.update(warmups=0, repetitions=1)
    jobs: list[Record] = []
    for profile in PROFILES:
        for n in [10000] if args.edit else [10000, 100000]:
            info = prepare(CACHE, profile, n)
            info.pop("cache_hit")
            modes = ("edit",) if args.edit else ("matrix", "chunks")
            jobs.extend(
                dict(profile=profile, rows=n, columns=20, mode=mode, **info) for mode in modes
            )
    if args.reference:
        repeat_jobs(meta, jobs, args.reference, None)
    meta.update(jobs=jobs)
    save(meta)
    for i, job in enumerate(jobs):
        digest = None
        for rep in range(meta["warmups"] + meta["repetitions"]):
            trial = dict(
                **job,
                job=i,
                repeat=rep,
                warmup_xml_sha256=digest,
                phase="warmup" if rep < meta["warmups"] else "measure",
            )
            proc = subprocess.run(
                [sys.executable, __file__, "--worker", json.dumps(trial)],
                env={**os.environ, **ENV, "TMPDIR": str(CACHE)},
                capture_output=True,
                text=True,
                check=False,
                timeout=meta["timeout_s"],
            )
            result: Record = (
                json.loads(proc.stdout)
                if not proc.returncode
                else {"status": "error", "reason": proc.stderr[-500:]}
            )
            if args.instrumented:
                trace = proc.stderr.splitlines()
                # For chunks keep first and last triplet, then all serialization marks.
                result["trace"] = [s for j, s in enumerate(trace) if j < 3 or j >= len(trace) - 32]
            record(args.series, trial, result)
            save(meta)
            print(i, rep, result["status"], flush=True)
            if result["status"] != "ok":
                raise ValueError(result)
            digest = result["xml_sha256"]
    (directory(args.series) / "summary.md").write_text(summary(args.series))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--series")
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--reference")
    parser.add_argument("--edit", action="store_true")
    parser.add_argument("--instrumented")
    parser.add_argument("--summary")
    parser.add_argument("--worker")
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(worker(json.loads(args.worker))))
    elif args.summary:
        print(summary(args.summary), end="")
    else:
        measure(args)
