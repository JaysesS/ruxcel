"""Additional O20 diagnostics, run by probe.py in isolated processes."""

import argparse
import gc
import json
import os
import subprocess
import sys
import time
import tracemalloc
import zlib
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns as now
from typing import Any
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.data import matrix, matrix_hash
from common.measure import peak_kib, rss_kib
from common.recheck import xml_digest
from common.series import CACHE, ENV, Record, directory, load, record, save, sha256, start
from common.validate import validate_sheet

DELIVERY = ["bytes", "view", "copy", "consumer", "sink", "path", "again"]
WRITES = ["individual", "columns", "rows", "matrix"]
EXTRA = DELIVERY + WRITES + ["serial", "threads", "package", "lifetime"]


def observe(kind: str, k: int, path: Path) -> Record:
    import ruxcel as rx

    view = checksum = first = results = payload = unchanged = one = None
    empty = rss_kib()
    rows: list[list[Any]] = matrix("numbers" if kind in WRITES else "mixed", k * 128)
    digest = matrix_hash(rows)
    before = rss_kib()
    points: Record = {}
    start_cpu = time.process_time_ns()
    wall = now()

    def create() -> bytes:
        book = rx.Workbook.new()
        book.add_worksheet("Data").write_matrix("A1", rows)
        return book.to_bytes()

    if kind in ("serial", "threads"):
        if kind == "threads":
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = [job.result() for job in [pool.submit(create), pool.submit(create)]]
        else:
            results = [create(), create()]
        output = results[0]
    elif kind == "package":
        original = rx.Workbook.new()
        for name in ("Data", "Other"):
            original.add_worksheet(name).write_matrix("A1", rows)
        payload = original.to_bytes()
        del original
        gc.collect()
        before = rss_kib()
        start_cpu = time.process_time_ns()
        wall = now()
        book = rx.Workbook.open_edit_bytes(payload)
        opened = now()
        unchanged = book.to_bytes()
        saved = now()
        sheet = book.worksheet("Other")
        sheet.write("A1", number=111)
        changed = now()
        one = book.to_bytes()
        exported = now()
        for i in range(1, k * 64 + 1):
            sheet.write(f"B{2 * i}", number=i)
        many = now()
        output = book.to_bytes()
        points.update(
            open_ns=opened - wall,
            unchanged_ns=saved - opened,
            one_ns=changed - saved,
            first_save_ns=exported - changed,
            many_ns=many - exported,
            second_save_ns=now() - many,
        )
    elif kind == "lifetime":
        # Separate Python tracing from timings of the other processes.
        tracemalloc.start()
        cycles: list[tuple[int, int, int]] = []
        for i in range(16):
            raw = create()
            opened_book = rx.Workbook.open_edit_bytes(raw)
            opened_book.worksheet("Data").write("A1", number=i)
            opened_book.save(path)
            check = rx.Workbook.open_read(path)
            assert check.worksheet("Data").cell("A1").number == i
            del check, opened_book, raw
            gc.collect()
            cycles.append((rss_kib(), *tracemalloc.get_traced_memory()))
        points.update(cycles=cycles)
        tracemalloc.stop()
        output = create()
    else:
        new = rx.Workbook.new()
        points["new_kib"] = rss_kib()
        table = new.add_worksheet("Data")
        written = now()
        if kind == "individual":
            for i, row in enumerate(rows, 1):
                for col, value in zip("ABCDEFGHIJKLMNOPQRST", row, strict=True):
                    table.write(f"{col}{i}", number=value)
        elif kind == "columns":
            for col, column in zip("ABCDEFGHIJKLMNOPQRST", zip(*rows, strict=True), strict=True):
                table.write_column(f"{col}1", column)
        elif kind == "rows":
            for i, row in enumerate(rows, 1):
                table.write_row(f"A{i}", row)
        else:
            table.write_matrix("A1", rows)
        points.update(write_ns=now() - written, pending_kib=rss_kib())
        new.commit()
        points["committed_kib"] = rss_kib()
        t = now()
        if kind == "path":
            new.save(path)
            output = b""
        else:
            output = new.to_bytes()
        delivered = now()
        if kind == "view":
            view = memoryview(output)
        elif kind == "copy":
            output = bytes(memoryview(output))
        elif kind == "consumer":
            checksum = zlib.crc32(output)
        elif kind == "sink":
            sink = BytesIO()
            sink.write(output)
            output = sink.getvalue()
        elif kind == "again":
            first = output
            output = new.to_bytes()
        done = now()
        points.update(export_ns=delivered - t, handoff_ns=done - delivered)
    elapsed, cpu, peak = now() - wall, time.process_time_ns() - start_cpu, peak_kib()
    if kind == "path":
        output = path.read_bytes()
    if kind == "view":
        assert view is not None
        assert view.obj is output
        assert view.readonly
    if kind == "consumer":
        assert checksum == zlib.crc32(output)
    xml = xml_digest(output, digest)
    if kind == "again":
        assert first is not None
        assert xml == xml_digest(first, digest)
    if kind in ("serial", "threads"):
        assert results is not None
        assert xml == xml_digest(results[1], digest)
    if kind == "package":
        assert payload is not None
        assert unchanged is not None
        assert one is not None
        for previous in [payload, unchanged, one]:
            xml_digest(previous, digest)
        assert rx.Workbook.open_read_bytes(one).worksheet("Other").cell("A1").number == 111
        other = rx.Workbook.open_read_bytes(output).worksheet("Other")
        assert all(other.cell(f"B{2 * i}").number == i for i in range(1, k * 64 + 1))
        with ZipFile(BytesIO(payload)) as a, ZipFile(BytesIO(output)) as b:
            points["same_parts"] = [
                s for s in a.namelist() if s in b.namelist() and a.read(s) == b.read(s)
            ]
    validate_sheet(rx.Workbook.open_read_bytes(output).worksheet("Data"), rows)
    # How much additional Python memory does BytesIO.getvalue() actually use?
    if kind == "bytes":
        tracemalloc.start()
        buf = BytesIO()
        for offset in range(0, len(output), 8192):
            buf.write(output[offset : offset + 8192])
        used, _ = tracemalloc.get_traced_memory()
        tracemalloc.reset_peak()
        result = buf.getvalue()
        current, high = tracemalloc.get_traced_memory()
        assert result == output
        points.update(
            buffer_alloc=used,
            getvalue_live=current - used,
            getvalue_extra=high - used,
            same_object=buf.getvalue() is result,
        )
        tracemalloc.stop()
    assert matrix_hash(rows) == digest
    module = sys.modules["ruxcel.ruxcel"].__file__
    assert module
    return dict(
        status="ok",
        validation="passed",
        extension_sha256=sha256(Path(module)),
        input_sha256=digest,
        elapsed_ns=elapsed,
        cpu_ns=cpu,
        size_bytes=len(output),
        empty_kib=empty,
        rss_kib=before,
        peak_kib=peak,
        xml_sha256=xml,
        write_ns=points.pop("write_ns", 0),
        change_ns=points.get("handoff_ns", 0),
        export_ns=points.pop("export_ns", 0),
        **points,
    )


def summary(series: str) -> str:
    meta, rows = load(series)
    out = [
        "# O20 · " + series,
        "",
        "[Процессы](raw.jsonl) · [Манифест](manifest.json)",
        "",
        "Одна диагностическая точка на процесс, мс и МиБ. Прирост от готового входа.",
        "Для package начало перед открытием, остальные от создания. Время передачи уже входит в полное.",
        "У lifetime включён tracemalloc. Для serial и threads результатом являются две книги.",
        "",
        "| Вход | k | Wall | CPU | Пик | Прирост | Ввод | Вывод | Передача |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    if meta["warmups"]:
        from statistics import median

        out[3] = (
            "Медианы пяти процессов после одного прогрева, мс и МиБ. Прирост от готового входа."
        )
        groups = [
            [row for row in rows if row["phase"] == "measure" and row["job"] == i]
            for i in range(len(meta["jobs"]))
        ]
        rows = [
            dict(
                g[0],
                **{key: median(r[key] for r in g) for key in g[0] if key.endswith(("_ns", "_kib"))},
            )
            for g in groups
        ]
    for row in rows:
        fields = [
            row["elapsed_ns"] / 1e6,
            row["cpu_ns"] / 1e6,
            row["peak_kib"] / 1024,
            (row["peak_kib"] - row["rss_kib"]) / 1024,
            row["write_ns"] / 1e6,
            row["export_ns"] / 1e6,
            row["change_ns"] / 1e6,
        ]
        out.append(
            f"| {row['mode']} | {row['k']} | " + " | ".join(f"{n:.3f}" for n in fields) + " |"
        )
    out += [
        "",
        "Ноль обозначает этап без отдельного таймера.",
        "",
        "```bash",
        meta["command"],
        f"python benchmarks/results/o20/scenarios.py --summary {series}",
        "```",
    ]
    return "\n".join(out) + "\n"


def measure(args: argparse.Namespace) -> None:
    meta = start(args.series, args.wheel)
    jobs = [
        {
            "mode": name,
            "k": k,
            "input_sha256": matrix_hash(matrix("numbers" if name in WRITES else "mixed", k * 128)),
        }
        for name in args.modes
        for k in args.sizes
    ]
    meta.update(
        jobs=jobs,
        warmups=int(args.paired),
        repetitions=5 if args.paired else 1,
        rss_limit_kib=None,
        profile="O20 diagnostics v1",
    )
    save(meta)
    for i, job in enumerate(jobs):
        for rep in range(meta["warmups"] + meta["repetitions"]):
            proc = subprocess.run(
                [sys.executable, __file__, "--worker", str(job["mode"]), str(job["k"])],
                capture_output=True,
                check=True,
                env={**os.environ, **ENV, "TMPDIR": str(CACHE)},
                text=True,
                timeout=meta["timeout_s"],
            )
            result = json.loads(proc.stdout)
            assert result["input_sha256"] == job["input_sha256"]
            record(
                args.series,
                dict(
                    **job, job=i, repeat=rep, phase="warmup" if rep < meta["warmups"] else "measure"
                ),
                result,
            )
            save(meta)
    (directory(args.series) / "summary.md").write_text(summary(args.series))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--paired", action="store_true")
    parser.add_argument("--series")
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--modes", nargs="+", choices=EXTRA, default=EXTRA)
    parser.add_argument("--sizes", nargs="+", type=int, default=[1, 8])
    parser.add_argument("--worker", nargs=2)
    parser.add_argument("--summary")
    args = parser.parse_args()
    if args.worker:
        with TemporaryDirectory(dir=CACHE) as folder:
            print(
                json.dumps(
                    observe(args.worker[0], int(args.worker[1]), Path(folder) / "output.xlsx")
                )
            )
    elif args.summary:
        print(summary(args.summary), end="")
    else:
        measure(args)
