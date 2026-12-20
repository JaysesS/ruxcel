"""Separate retention in the caller's CRC checks from repeated scalar export."""

import argparse
import gc
import json
import os
import subprocess
import sys
import time
import tracemalloc
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.data import matrix, matrix_hash
from common.measure import peak_kib, rss_kib
from common.recheck import xml_digest
from common.series import CACHE, ENV, Record, directory, load, record, save, sha256, start
from common.validate import validate_sheet


def worker(check: bool, group: int) -> Record:
    import ruxcel as rx

    rows: list[list[Any]] = matrix("mixed", 128)
    digest = matrix_hash(rows)
    before = rss_kib()
    wb = rx.Workbook.new()
    wb.add_worksheet("Data").write_matrix("A1", rows)
    wb.commit()

    def cycle() -> None:
        data = wb.to_bytes()
        if check:
            with ZipFile(BytesIO(data)) as archive:
                assert archive.testzip() is None

    for _ in range(64):
        cycle()
    gc.collect()
    tracemalloc.start()
    points: list[tuple[int, int]] = []
    cpu = time.process_time_ns()
    wall = time.perf_counter_ns()
    for _ in range(8):
        for _ in range(group):
            cycle()
        gc.collect()
        points.append((tracemalloc.get_traced_memory()[0], rss_kib()))
    elapsed, cpu, peak = time.perf_counter_ns() - wall, time.process_time_ns() - cpu, peak_kib()
    snapshot = tracemalloc.take_snapshot()
    tracemalloc.stop()
    top = [
        (Path(s.traceback[0].filename).name, s.traceback[0].lineno, s.size, s.count)
        for s in snapshot.statistics("lineno")[:8]
    ]
    raw = wb.to_bytes()
    xml = xml_digest(raw, digest)
    validate_sheet(rx.Workbook.open_read_bytes(raw).worksheet("Data"), rows)
    module = sys.modules["ruxcel.ruxcel"].__file__
    assert module
    return {
        "status": "ok",
        "validation": "passed",
        "extension_sha256": sha256(Path(module)),
        "input_sha256": digest,
        "elapsed_ns": elapsed,
        "cpu_ns": cpu,
        "size_bytes": len(raw),
        "rss_kib": before,
        "peak_kib": peak,
        "xml_sha256": xml,
        "retained": points,
        "top": top,
    }


def summary(series: str) -> str:
    meta, rows = load(series)
    out = [
        "# O20 · " + series,
        "",
        "[Процессы](raw.jsonl) · [Манифест](manifest.json)",
        "",
        f"Смешанная матрица 128 × 20, 64 прогрева, затем восемь групп по {meta.get('group', 64)} выдачи.",
        "Пары живых байтов Python и RSS в КиБ после GC. У crc ZIP проверяется",
        "на каждой итерации. В обоих процессах проверяем итоговый архив и все ячейки.",
        "",
        "| Режим | Точки после прогрева |",
        "|---|---|",
    ]
    out.extend(f"| {row['mode']} | {row['retained']} |" for row in rows)
    out += [
        "",
        "```bash",
        meta["command"],
        f"python benchmarks/results/o20/steady.py --summary {series}",
        "```",
    ]
    return "\n".join(out) + "\n"


def measure(args: argparse.Namespace) -> None:
    meta = start(args.series, args.wheel)
    digest = matrix_hash(matrix("mixed", 128))
    jobs = [{"mode": name, "input_sha256": digest} for name in ("bytes", "crc")]
    meta.update(group=args.group, jobs=jobs, warmups=0, repetitions=1, rss_limit_kib=None)
    save(meta)
    for i, job in enumerate(jobs):
        proc = subprocess.run(
            [sys.executable, __file__, "--worker", job["mode"], "--group", str(args.group)],
            capture_output=True,
            check=True,
            env={**os.environ, **ENV, "TMPDIR": str(CACHE)},
            text=True,
            timeout=meta["timeout_s"],
        )
        result = json.loads(proc.stdout)
        assert result["input_sha256"] == digest
        record(args.series, dict(**job, job=i, repeat=0, phase="measure"), result)
        save(meta)
    (directory(args.series) / "summary.md").write_text(summary(args.series))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--group", type=int, choices=[64, 1024, 4096], default=64)
    parser.add_argument("--series")
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--worker")
    parser.add_argument("--summary")
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(worker(args.worker == "crc", args.group)))
    elif args.summary:
        print(summary(args.summary), end="")
    else:
        measure(args)
