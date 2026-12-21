"""Public API diagnostics. S1 series independent of official pair workers."""

import argparse
import gc
import io
import json
import os
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns as now
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common.data import matrix, matrix_hash
from common.measure import peak_kib, rss_kib
from common.recheck import xml_digest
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

AXES = [
    "numbers",
    "repeated",
    "unique",
    "mixed",
    "float",
    "date",
    "datetime",
    "aware",
    "zoned",
    "no_dates",
    "width",
    "sheets",
    "length",
    "cardinality",
    "blocks",
    "inserts",
    "commits",
    "overlapping",
    "sparse",
    "styles",
    "formulas",
    "template",
    "insert",
    "formula",
    "link",
    "merge",
    "table",
    "style",
    "clear",
    "access",
    "read",
    "edit",
    "scan",
    "save",
    "stream",
    "repeat",
]


def data(kind: str, k: int) -> list[list[object]]:
    n = 128 * k
    if kind == "width":
        return [list(range(8 * k)) for _ in range(512)]
    if kind in ("length", "cardinality"):
        width = 8 * k if kind == "length" else 16
        distinct = 512 * k if kind == "cardinality" else 4096
        return [
            [str(i % distinct).zfill(width) for i in range(r, r + 16)] for r in range(0, 16384, 16)
        ]
    if kind in (
        "sheets",
        "blocks",
        "inserts",
        "commits",
        "overlapping",
        "sparse",
        "styles",
        "formulas",
    ):
        n = 1024
    if kind in ("numbers", "repeated", "unique"):
        return matrix(kind, n)
    if kind in ("date", "datetime", "aware", "zoned", "float"):
        x = {
            "date": date(2020, 1, 1),
            "datetime": datetime(2020, 1, 1, 12, tzinfo=UTC).replace(tzinfo=None),
            "aware": datetime(2020, 1, 1, 12, tzinfo=UTC),
            "zoned": datetime(2020, 1, 1, 12, tzinfo=UTC).replace(tzinfo=None),
            "float": 1.25,
        }[kind]
        return [[x] * 20 for _ in range(n)]
    rows = matrix("mixed", n)
    if kind == "no_dates":
        for row in rows:
            row[14:18] = [1, 2, 3, 4]
    return rows


def partitions(rows: int, count: int) -> Iterator[tuple[int, int]]:
    if not 1 <= count <= rows:
        raise ValueError(f"partition count must be between 1 and {rows}")
    for i in range(count):
        yield i * rows // count, (i + 1) * rows // count


def worker(kind: str, k: int, path: Path) -> Record:
    import ruxcel as rx

    # Different modes retain different objects until the post-export snapshot.
    opened = via_path = view = cell = report = template = target = stream = None
    measured: tuple[int, int] | None = None
    empty = rss_kib()
    rows = data(kind, k)
    n = len(rows)
    digest = matrix_hash(rows)
    points: Record = {}
    before = rss_kib()
    cpu = time.process_time_ns()
    wall = now()
    book: Any = (
        rx.Workbook.new(defaults=rx.WorkbookDefaults(timezone="Europe/Paris"))
        if kind == "zoned"
        else rx.Workbook.new()
    )
    created = now()
    sheet: Any = book.add_worksheet("Data")
    added = now()
    if kind in ("sheets", "commits"):
        for i, (start_row, end_row) in enumerate(partitions(n, k)):
            target = book.add_worksheet(f"S{i}") if i and kind == "sheets" else sheet
            target.write_matrix(
                "A1" if kind == "sheets" else f"A{1 + start_row}", rows[start_row:end_row]
            )
            book.commit()
    else:
        sheet.write_matrix("A1", rows)
    written = now()
    points["pending_kib"] = rss_kib()
    commit_start = now()
    book.commit()
    committed = now()
    points.update(
        new_ns=created - wall,
        sheet_ns=added - created,
        write_ns=written - added,
        commit_ns=committed - commit_start,
        committed_kib=rss_kib(),
    )
    t = now()
    first = sheet.cell("A1").value
    points.update(first_ns=now() - t, first_kib=rss_kib())
    t = now()
    expected = first
    if kind == "access":
        cell = sheet.cell("A1")
        getters: list[tuple[str, Callable[[], Any]]] = [
            ("handle", lambda: sheet.cell("A1")),
            ("cached", lambda: cell.number),
            ("typed", lambda: sheet.cell("A1").number),
            ("value", lambda: cell.value),
            ("type", lambda: cell.type),
            ("style", lambda: cell.style),
        ]
        for label, fn in getters:
            begin = now()
            for _ in range(10000):
                fn()
            points[label + "_ns"] = now() - begin
    elif kind in ("insert", "inserts"):
        for _ in range(k if kind == "inserts" else 1):
            sheet.insert_rows(n // 2)
            book.commit()
    elif kind in ("template", "blocks"):
        report = book.add_worksheet("Report")
        for i in range(4 * k if kind == "blocks" else 1):
            report.write_matrix(
                f"A{1 + 3 * i}", [["{{#items}}"], ["{{ item.name }}"], ["{{/items}}"]]
            )
        begin = now()
        template = rx.Template.compile(book)
        middle = now()
        book = template.render({"items": [{"name": "Ada"}, {"name": "Lin"}]})
        points.update(compile_ns=middle - begin, render_ns=now() - middle)
        assert book.worksheet("Report").cell("A2").value == "Lin"
    elif kind == "clear":
        sheet.range("B2:C64").clear()
    elif kind == "overlapping":
        for _ in range(k):
            sheet.write_matrix("A10", rows[:128])
    elif kind == "merge":
        sheet.merge("V2:W2")
    elif kind == "link":
        sheet.write("V2", link="https://example.com")
    elif kind == "table":
        sheet.write_row("V1", ["Name", "Value"])
        sheet.add_table("V1:W4", rx.TableSpec(header_first_row=True))
    elif kind in ("style", "styles"):
        for i in range(32 * k if kind == "styles" else 1):
            sheet.cell(f"A{i + 1}").set_style(rx.Style(number_format=f'0"{i}"'))
    elif kind in ("formula", "formulas"):
        for i in range(32 * k if kind == "formulas" else 1):
            sheet.write(f"V{i + 1}", formula="=A1+1")
    elif kind == "sparse":
        for i in range(k * 64):
            sheet.write(f"B{1 + i}", number=i)
            if not i:
                points["one_edit_kib"] = rss_kib()
    book.commit()
    points.update(change_ns=now() - t, changed_kib=rss_kib())
    t = now()
    if kind == "save":
        book.save(path)
        output = b""
    elif kind == "stream":
        stream = io.BytesIO()
        stream.write(book.to_bytes())
        output = stream.getvalue()
    else:
        output = book.to_bytes()
    end = now()
    points.update(export_ns=end - t, output_kib=rss_kib())
    if kind == "save":
        measured = time.process_time_ns(), peak_kib()
        points.update(write_total_ns=end - wall)
        output = path.read_bytes()
    if kind in ("read", "edit", "scan"):
        path.write_bytes(output)
        book = sheet = None
        gc.collect()
        before = rss_kib()
        cpu = time.process_time_ns()
        wall = now()
        if kind == "scan":
            with rx.scan_batches(
                output, sheet="Data", config=rx.BatchConfig(end_column="T", batch_size=64)
            ) as batches:
                batch = next(batches)
                assert batch.rows[0][0].value == first
                points["batch_ns"] = now() - wall
                assert len(batch.rows) + sum(len(b.rows) for b in batches) == n
            end = now()
        elif kind == "read":
            opened = rx.Workbook.open_read_bytes(output)
            end = now()
            measured = time.process_time_ns(), peak_kib()
            view = opened.worksheet("Data")
            begin = now()
            for i in range(1, n + 1):
                _ = view.cell(f"A{i}").number
            points["column_ns"] = now() - begin
            begin = now()
            via_path = rx.Workbook.open_read(path)
            points["path_ns"] = now() - begin
            assert view.cell("A1").number == via_path.worksheet("Data").cell("A1").number
        else:
            book = rx.Workbook.open_edit_bytes(output)
            middle = now()
            sheet = book.worksheet("Data")
            sheet.write("A1", number=23)
            changed = now()
            output = book.to_bytes()
            end = now()
            points.update(open_ns=middle - wall, edit_ns=changed - middle, patch_ns=end - changed)
            expected = "23"
    elif kind == "repeat":
        samples: list[int] = []
        for i in range(12):
            other = rx.Workbook.open_edit_bytes(output)
            other.worksheet("Data").write("B2", number=i)
            other.save(path)
            reader = rx.Workbook.open_read(path)
            assert reader.worksheet("Data").cell("B2").number == i
            copy = rx.Template.compile(book).render({})
            copy.worksheet("Data").cell("C3").clear()
            result = copy.to_bytes()
            del reader, other, copy, result
            gc.collect()
            samples.append(rss_kib())
        points["cycles_kib"] = samples
        end = now()
    cpu_end = time.process_time_ns()
    peak = peak_kib()
    if measured is not None:
        cpu_end, peak = measured
    size = len(output)
    if kind == "read":
        del opened, via_path, view
    if kind == "access":
        del cell
    if kind in ("template", "blocks"):
        del report, template
    if kind in ("sheets", "commits"):
        del target
    if kind == "stream":
        del stream
    if kind not in ("read", "scan"):
        del book, sheet
    gc.collect()
    points["without_book_kib"] = rss_kib()
    xml = xml_digest(output, digest)
    assert rx.Workbook.open_read_bytes(output).worksheet("Data").cell("A1").value == expected
    assert matrix_hash(rows) == digest
    del output
    gc.collect()
    points["released_after_check_kib"] = rss_kib()
    module = sys.modules["ruxcel.ruxcel"].__file__
    assert module
    return dict(
        status="ok",
        validation="passed",
        extension_sha256=sha256(Path(module)),
        input_sha256=digest,
        elapsed_ns=end - wall,
        cpu_ns=cpu_end - cpu,
        size_bytes=size,
        empty_kib=empty,
        rss_kib=before,
        peak_kib=peak,
        xml_sha256=xml,
        **points,
    )


def summary(series: str) -> str:
    meta, rows = load(series)
    out = [
        f"# O20 · {series}",
        "",
        "[Environment](manifest.json) · [Processes](raw.jsonl)",
        "",
        "Diagnostics in ms and MiB. Read times only open_read_bytes, edit ends at serialization to bytes, and scan consumes the entire stream.",
        "Other scenarios run from workbook creation to the final result. VmHWM includes setup.",
        "Raw data includes stage timings. The manifest records execution order and repetition count.",
        "",
        "| Mode | k | Time | CPU | Initial RSS | Peak RSS | Write | Change | Export | XLSX, bytes |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for i, job in enumerate(meta["jobs"]):
        group = [
            r for r in rows if r["job"] == i and r["phase"] == "measure" and r["status"] == "ok"
        ]
        if len(group) != meta["repetitions"]:
            out.append(f"| {job['mode']} | {job['k']} | incomplete series |")
            continue
        values: list[str] = []
        for key in (
            "elapsed_ns",
            "cpu_ns",
            "rss_kib",
            "peak_kib",
            "write_ns",
            "change_ns",
            "export_ns",
            "size_bytes",
        ):
            factor = 1e6 if key.endswith("_ns") else 1024 if key.endswith("_kib") else 1
            values.append(f"{median(r[key] for r in group) / factor:.3f}")
        out.append("| " + " | ".join([job["mode"], str(job["k"]), *values]) + " |")
    out += [
        "",
        "```bash",
        meta["command"],
        f"python benchmarks/results/o20/probe.py --summary {series}",
        "```",
    ]
    return "\n".join(out) + "\n"


def measure(args: argparse.Namespace) -> None:
    meta = start(args.series, args.wheel)
    jobs = [
        {"mode": kind, "k": k, "input_sha256": matrix_hash(data(kind, k))}
        for kind in args.modes
        for k in args.sizes
    ]
    meta.update(
        jobs=jobs,
        warmups=int(args.paired),
        repetitions=5 if args.paired else 1,
        rss_limit_kib=None,
        profile="O20 public API v1",
    )
    if args.instrumented:
        meta.update(working_sources_sha256=meta["sources_sha256"], sources_sha256=args.instrumented)
    save(meta)
    for i, job in enumerate(jobs):
        for rep in range(meta["warmups"] + meta["repetitions"]):
            trial = dict(
                **job, job=i, repeat=rep, phase="warmup" if rep < meta["warmups"] else "measure"
            )
            proc = subprocess.run(
                [sys.executable, __file__, "--worker", job["mode"], str(job["k"])],
                capture_output=True,
                check=False,
                env={**os.environ, **ENV, "TMPDIR": str(CACHE)},
                text=True,
                timeout=meta["timeout_s"],
            )
            result: Record = (
                json.loads(proc.stdout)
                if not proc.returncode
                else {"status": "error", "reason": proc.stderr[-500:]}
            )
            if args.instrumented:
                result["trace"] = proc.stderr.splitlines()
            record(args.series, trial, result)
            save(meta)
            if result["status"] != "ok" or result["input_sha256"] != job["input_sha256"]:
                raise ValueError(result)
    (directory(args.series) / "summary.md").write_text(summary(args.series))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--series")
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--modes", nargs="+", choices=AXES, default=AXES)
    parser.add_argument("--sizes", nargs="+", type=int, default=[1, 2, 4, 8])
    parser.add_argument("--worker", nargs=2)
    parser.add_argument("--summary")
    parser.add_argument("--paired", action="store_true")
    parser.add_argument("--instrumented")
    args = parser.parse_args()
    if args.worker:
        with TemporaryDirectory(dir=CACHE) as folder:
            print(
                json.dumps(
                    worker(args.worker[0], int(args.worker[1]), Path(folder) / "output.xlsx")
                )
            )
    elif args.summary:
        print(summary(args.summary), end="")
    else:
        measure(args)
