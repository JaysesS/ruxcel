"""Measure output retention and replay worksheet Deflate outside the main benchmark."""

import argparse
import gc
import json
import os
import subprocess
import sys
import time
import tracemalloc
import zlib
from collections.abc import Callable
from io import BytesIO
from pathlib import Path
from statistics import median
from time import perf_counter_ns as now
from typing import Any
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.data import PROFILES, matrix, matrix_hash
from common.measure import peak_kib, rss_kib
from common.recheck import xml_digest
from common.series import CACHE, ENV, Record, directory, load, record, save, sha256, start
from common.validate import validate_sheet


def retention(export: Callable[[], bytes]) -> Record:
    # Keep the sample points fixed. A growing list of observations would
    # itself appear as retained Python memory after every iteration.
    samples: list[tuple[int, int]] = []
    tracemalloc.start()
    for _ in range(4):
        for _ in range(16):
            raw = export()
            with ZipFile(BytesIO(raw)) as archive:
                assert archive.testzip() is None
            del raw, archive
        gc.collect()
        samples.append((tracemalloc.get_traced_memory()[0], rss_kib()))
    _, high = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {"python_peak": high, "python_rss": samples}


def compress(xml: bytes, level: int) -> bytes:
    codec = zlib.compressobj(level, wbits=-15)
    return codec.compress(xml) + codec.flush()


def replay(data: bytes) -> Record:
    with ZipFile(BytesIO(data)) as archive:
        sheet = archive.getinfo("xl/worksheets/sheet1.xml")
        xml = archive.read(sheet)
    variants: list[Record] = []
    for level in (1, 4, 6, 9):
        times: list[int] = []
        coded = None
        for _ in range(3):
            start_ns = now()
            coded = compress(xml, level)
            times.append(now() - start_ns)
            assert zlib.decompress(coded, wbits=-15) == xml
        assert coded is not None
        variants.append({"level": level, "size": len(coded), "times_ns": times})
    return {"xml_bytes": len(xml), "original": sheet.compress_size, "variants": variants}


def worker(job: Record) -> Record:
    import ruxcel as rx

    rows: list[list[Any]] = matrix(job["profile"], job["rows"])
    before = rss_kib()
    wb = rx.Workbook.new()
    wb.add_worksheet("Data").write_matrix("A1", rows)
    wb.commit()
    data = wb.to_bytes()
    cpu = time.process_time_ns()
    wall = now()
    if job["mode"] == "retention":
        del data
        points = retention(wb.to_bytes)
        data = wb.to_bytes()
    else:
        points = replay(data)
    elapsed, cpu, peak = now() - wall, time.process_time_ns() - cpu, peak_kib()
    assert matrix_hash(rows) == job["input_sha256"]
    xml = xml_digest(data, job["input_sha256"])
    validate_sheet(rx.Workbook.open_read_bytes(data).worksheet("Data"), rows)
    module = sys.modules["ruxcel.ruxcel"].__file__
    assert module
    return dict(
        status="ok",
        validation="passed",
        extension_sha256=sha256(Path(module)),
        elapsed_ns=elapsed,
        cpu_ns=cpu,
        size_bytes=len(data),
        rss_kib=before,
        peak_kib=peak,
        xml_sha256=xml,
        **points,
    )


def summary(series: str) -> str:
    meta, rows = load(series)
    out = [
        "# O20 · " + series,
        "",
        "[Процессы](raw.jsonl) · [Манифест](manifest.json)",
        "",
        "Сжатая часть sheet1.xml, байты. Для zlib медиана трёх вызовов в мс.",
        "Диагностика одного XML без упаковки ZIP, не сравнение готовых XLSX.",
        "",
        "| Вход | Строк | XML | Исходный | zlib 1 | zlib 4 | zlib 6 | zlib 9 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        if row["mode"] == "replay":
            sizes = [f"{v['size']} / {median(v['times_ns']) / 1e6:.2f}" for v in row["variants"]]
            out.append(
                f"| {row['profile']} | {row['rows']} | {row['xml_bytes']} | {row['original']} | "
                + " | ".join(sizes)
                + " |"
            )
    for row in rows:
        if row["mode"] == "retention":
            out += [
                "",
                "После 16, 32, 48 и 64 выдач в одной книге, с проверкой CRC и GC.",
                "Пары живых байтов tracemalloc и RSS в КиБ.",
                "",
                str(row["python_rss"]),
            ]
    out += [
        "",
        "```bash",
        meta["command"],
        f"python benchmarks/results/o20/bounds.py --summary {series}",
        "```",
    ]
    return "\n".join(out) + "\n"


def measure(args: argparse.Namespace) -> None:
    meta = start(args.series, args.wheel)
    jobs = [
        {"mode": "replay", "profile": p, "rows": n, "input_sha256": matrix_hash(matrix(p, n))}
        for p in PROFILES
        for n in (1024, 10240)
    ]
    jobs.append(
        {
            "mode": "retention",
            "profile": "mixed",
            "rows": 1024,
            "input_sha256": matrix_hash(matrix("mixed", 1024)),
        }
    )
    meta.update(
        jobs=jobs, warmups=0, repetitions=1, rss_limit_kib=None, zlib=zlib.ZLIB_RUNTIME_VERSION
    )
    save(meta)
    for i, job in enumerate(jobs):
        proc = subprocess.run(
            [sys.executable, __file__, "--worker", json.dumps(job)],
            capture_output=True,
            check=True,
            env={**os.environ, **ENV, "TMPDIR": str(CACHE)},
            text=True,
            timeout=meta["timeout_s"],
        )
        record(args.series, dict(**job, job=i, repeat=0, phase="measure"), json.loads(proc.stdout))
        save(meta)
    (directory(args.series) / "summary.md").write_text(summary(args.series))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--series")
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--worker")
    parser.add_argument("--summary")
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(worker(json.loads(args.worker))))
    elif args.summary:
        print(summary(args.summary), end="")
    else:
        measure(args)
