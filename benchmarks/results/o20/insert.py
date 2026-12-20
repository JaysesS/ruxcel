"""Check whether cold I6 latency persists on independent workbooks in one process."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from statistics import median
from time import perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.measure import peak_kib, rss_kib
from common.recheck import xml_digest
from common.series import CACHE, ENV, Record, directory, load, record, save, sha256, start

COUNT = 501


def worker() -> Record:
    from internal.insert_rows import make_workbook, result_digest

    import ruxcel as rx

    times: list[int] = []
    book = digest = result = None
    before = rss_kib()
    for _ in range(COUNT):
        book = make_workbook(0, False)
        digest = result_digest(book, 0, 0, False)
        target = book.worksheet("Target")
        begin = perf_counter_ns()
        target.insert_rows(2, count=24)
        book.commit()
        times.append(perf_counter_ns() - begin)
        result = result_digest(book, 0, 24, False)
    peak = peak_kib()
    assert book is not None
    assert digest is not None
    assert result is not None
    data = book.to_bytes()
    assert result_digest(rx.Workbook.open_read_bytes(data), 0, 24, False) == result
    module = sys.modules["ruxcel.ruxcel"].__file__
    assert module
    return {
        "status": "ok",
        "validation": "passed",
        "extension_sha256": sha256(Path(module)),
        "input_sha256": digest,
        "elapsed_ns": median(times[1:]),
        "cold_ns": times[0],
        "rss_kib": before,
        "peak_kib": peak,
        "size_bytes": len(data),
        "xml_sha256": xml_digest(data, digest),
    }


def summary(series: str) -> str:
    meta, rows = load(series)
    out = [
        f"# O20 · {series}",
        "",
        "[Среда](manifest.json) · [Процессы](raw.jsonl)",
        "",
        "I6 batch с пустым соседним листом. 501 независимая книга в процессе.",
        "Первый вызов и медиана следующих 500 вставок с commit в мкс.",
        "Контрольные суммы вне таймера, сериализация и открытие последней книги.",
        "Для сравнения берётся медиана пяти процессов после прогрева.",
        "",
        "| № | Первый | Следующие |",
        "|---|---:|---:|",
    ]
    out.extend(
        f"| {row['repeat']} | {row['cold_ns'] / 1000:.3f} | {row['elapsed_ns'] / 1000:.3f} |"
        for row in rows
    )
    out += [
        "",
        "```bash",
        meta["command"],
        f"python benchmarks/results/o20/insert.py --summary {series}",
        "```",
    ]
    return "\n".join(out) + "\n"


def measure(series: str, wheel: Path) -> None:
    from internal.insert_rows import make_workbook, result_digest

    meta = start(series, wheel)
    digest = result_digest(make_workbook(0, False), 0, 0, False)
    job = {"mode": "batch", "k": COUNT, "input_sha256": digest}
    meta.update(jobs=[job], rss_limit_kib=None)
    save(meta)
    for rep in range(meta["warmups"] + meta["repetitions"]):
        proc = subprocess.run(
            [sys.executable, __file__, "--worker"],
            capture_output=True,
            check=True,
            env={**os.environ, **ENV, "TMPDIR": str(CACHE)},
            text=True,
            timeout=meta["timeout_s"],
        )
        result = json.loads(proc.stdout)
        assert result["input_sha256"] == digest
        trial = dict(**job, job=0, repeat=rep, phase="warmup" if rep == 0 else "measure")
        record(series, trial, result)
        save(meta)
    (directory(series) / "summary.md").write_text(summary(series))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--series")
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--summary")
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(worker()))
    elif args.summary:
        print(summary(args.summary), end="")
    else:
        measure(args.series, args.wheel)
