"""One-off O18 controls. Run in separate interpreters with installed release wheels."""

import argparse
import json
import os
import random
import subprocess
import sys
import zlib
from io import BytesIO
from pathlib import Path
from statistics import median
from time import perf_counter_ns as now
from typing import Any
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.data import matrix, matrix_hash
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


# The zlib probe is separate from the public timing. Use the same scalar
# widths as O17, with independent chunks, no files and no decoded block cache.
def inflate_cost(rows: list[list[Any]], order: list[int]) -> Record:
    from datetime import date, datetime
    from struct import pack

    def encode(v: Any) -> bytes:
        if v is None:
            return b"-"
        if isinstance(v, bool):
            return b"T" if v else b"F"
        if isinstance(v, str):
            text = v.encode()
            return b"s" + pack("<I", len(text)) + text
        if isinstance(v, date):
            day = pack("<iBB", v.year, v.month, v.day)
            if isinstance(v, datetime):
                return b"t" + day + pack("<BBBI", v.hour, v.minute, v.second, v.microsecond)
            return b"d" + day
        return b"n" + pack("<d", v)

    raw = [
        b"".join(encode(v) for row in rows[i : i + 256] for v in row)
        for i in range(0, len(rows), 256)
    ]
    packed = [zlib.compress(data, 1, wbits=-15) for data in raw]
    assert all(zlib.decompress(b, -15) == a for a, b in zip(raw, packed, strict=True))
    start_ns = now()
    for i in order:
        zlib.decompress(packed[i // 256], -15)
    return {
        "inflate_ns": now() - start_ns,
        "plain_bytes": sum(map(len, raw)),
        "deflated_bytes": sum(map(len, packed)),
    }


def inputs(case: str) -> list[list[Any]]:
    if case == "sparse":
        return [[i, i * 251 + 1] for i in range(2000)]
    if case == "long":
        rng = random.Random(18)
        alphabet = "".join(map(chr, range(32, 127)))
        return [["".join(rng.choices(alphabet, k=3072))] for _ in range(1200)]
    if case == "late":
        return [[f"unique-{i}"] for i in range(10000)] + [["late"]] * 5000
    return matrix("mixed", 10_000 if case == "edit" else 2000)


def worker(job: Record) -> Record:
    import ruxcel

    case = job["mode"]
    rows = inputs(case)
    assert matrix_hash(rows) == job["input_sha256"]
    rng = random.Random(18)
    order = [rng.randrange(i, min(i + 256, len(rows))) for i in range(0, len(rows), 256)]
    rng.shuffle(order)
    before = rss_kib()
    t = now()
    book = ruxcel.Workbook.new()
    sheet = book.add_worksheet("Data")
    if case == "sparse":
        for v, r in rows:
            sheet.write(f"Q{r}", text=str(v))
    else:
        sheet.write_matrix("A1", rows)
    book.commit()
    committed = rss_kib()
    extra = {}
    if case == "edit":
        a = now()
        for i in order:
            assert sheet.cell(f"I{i + 1}").value == rows[i][8]
        b = now()
        for i in order:
            sheet.write(f"I{i + 1}", text=f"edit-{i}")
        book.commit()
        extra = {"blocks": len(order), "reads_ns": b - a, "edits_ns": now() - b}
    elif case == "insert":
        sheet.insert_rows(2)
    elif case == "template":
        book = ruxcel.Template.compile(book).render({})
    changed = rss_kib()
    data = book.to_bytes()
    elapsed = now() - t
    peak = peak_kib()
    assert matrix_hash(rows) == job["input_sha256"]
    from common.recheck import xml_digest

    xml = xml_digest(data, job["input_sha256"])
    with ZipFile(BytesIO(data)) as archive:
        assert archive.testzip() is None
    read = ruxcel.Workbook.open_read_bytes(data).worksheet("Data")
    if case == "sparse":
        for v, r in rows:
            assert read.cell(f"Q{r}").value == str(v)
    elif case in ("long", "late"):
        for i, row in enumerate(rows):
            assert read.cell(f"A{i + 1}").value == row[0]
    else:
        from common.validate import validate_sheet

        if case == "edit":
            extra.update(inflate_cost(rows, order))
            for i in order:
                rows[i][8] = f"edit-{i}"
        if case == "insert":
            rows.insert(1, [None] * 20)
        validate_sheet(read, rows)
    extension = sys.modules["ruxcel.ruxcel"].__file__
    assert extension is not None
    return dict(
        status="ok",
        validation="passed",
        elapsed_ns=elapsed,
        xml_sha256=xml,
        size_bytes=len(data),
        peak_kib=peak,
        rss_kib=before,
        committed_kib=committed,
        changed_kib=changed,
        extension_sha256=sha256(Path(extension)),
        **extra,
    )


def summary(series: str) -> None:
    meta, rows = load(series)
    lines = [
        f"# O18 · {series}",
        "",
        "[Среда](manifest.json) · [Процессы](raw.jsonl)",
        "",
        "Разовые проверки без прогрева. Время от создания книги до bytes с контрольными чтениями. RSS в МиБ до проверки ZIP/XML и открытия.",
        "",
        "| Сценарий | мс | Вход | Commit | После операции | Пик | XLSX, байт |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    if meta["warmups"]:
        lines[4] = "Путь до bytes. Один прогрев и пять процессов, медиана и диапазон. RSS в МиБ."
    for i, job in enumerate(meta["jobs"]):
        group = [r for r in rows if r["job"] == i]
        if len(group) != meta["warmups"] + meta["repetitions"] or any(
            r["status"] != "ok" for r in group
        ):
            lines.append(f"| {job['mode']} | Ошибка | — | — | — | — | — |")
            continue
        row = [job["mode"]]
        for field in (
            "elapsed_ns",
            "rss_kib",
            "committed_kib",
            "changed_kib",
            "peak_kib",
            "size_bytes",
        ):
            scale = 1e6 if field == "elapsed_ns" else 1 if field == "size_bytes" else 1024
            values = [r[field] / scale for r in group if r["phase"] == "measure"]
            cell = f"{median(values):.3f}" if scale != 1 else str(int(median(values)))
            if len(values) > 1:
                cell += f" [{min(values):.3f}–{max(values):.3f}]"
            row.append(cell)
        lines.append("| " + " | ".join(row) + " |")
    for r in rows:
        if "inflate_ns" in r:
            lines += [
                "",
                f"Случайный порядок, {r['blocks']} блоков. Чтения {r['reads_ns'] / 1e6:.3f} мс, правки с commit {r['edits_ns'] / 1e6:.3f} мс.",
                f"Отдельная модель O17, raw Deflate 1, {r['plain_bytes']} → {r['deflated_bytes']} байт. Только распаковка по одному разу на блок {r['inflate_ns'] / 1e6:.3f} мс. Время модели исключено из полного пути.",
            ]
    lines += [
        "",
        "```bash",
        meta["command"],
        f"python benchmarks/results/o18/probe.py --summary {series}",
        "```",
    ]
    (directory(series) / "summary.md").write_text("\n".join(lines) + "\n")


def measure(args: argparse.Namespace) -> None:
    jobs: list[Record] = []
    for case in ("edit", "long", "late", "sparse", "insert", "template"):
        rows = inputs(case)
        jobs.append(
            {
                "mode": case,
                "rows": len(rows),
                "columns": len(rows[0]),
                "input_sha256": matrix_hash(rows),
            }
        )
    if args.neighbors:
        original, _ = load("o18-probe-base")
        assert original["jobs"] == jobs
        jobs = [job for job in jobs if job["mode"] in ("long", "sparse")]
    meta = start(args.series, args.wheel)
    meta["rss_limit_kib"] = None
    if args.reference:
        repeat_jobs(meta, jobs, args.reference, None)
    else:
        base, _ = load("o18-a")
        assert meta["wheel_sha256"] == base["wheel_sha256"]
        meta.update(
            working_sources_sha256=meta["sources_sha256"],
            sources_sha256=base["sources_sha256"],
            commit=base["commit"],
            wheel_reference="o18-a",
        )
    meta.update(jobs=jobs, zlib=zlib.ZLIB_RUNTIME_VERSION)
    if not args.neighbors:
        meta.update(warmups=0, repetitions=1)
    save(meta)
    for i, job in enumerate(jobs):
        for rep in range(meta["warmups"] + meta["repetitions"]):
            phase = "warmup" if rep < meta["warmups"] else "measure"
            proc = subprocess.run(
                [sys.executable, __file__, "--worker", json.dumps(job)],
                env={**os.environ, **ENV, "TMPDIR": str(CACHE)},
                timeout=meta["timeout_s"],
                capture_output=True,
                text=True,
                check=False,
            )
            result = (
                json.loads(proc.stdout)
                if not proc.returncode
                else {
                    "status": "error",
                    "reason": proc.stderr[-500:],
                }
            )
            record(args.series, dict(**job, job=i, phase=phase, repeat=rep), result)
            save(meta)
            print(job["mode"], result, flush=True)
    summary(args.series)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--series")
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--reference")
    parser.add_argument("--summary")
    parser.add_argument("--neighbors", action="store_true")
    parser.add_argument("--worker")
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(worker(json.loads(args.worker))))
    elif args.summary:
        summary(args.summary)
    else:
        measure(args)
