"""Compare repeated and batched row insertion with an untouched worksheet.

Run from the repository root after installing the local package:
    .venv/bin/python benchmarks/insert_rows.py --rows 0,2000,8000 --count 24 --repeats 3
"""

import argparse
import hashlib
import json
import platform
import resource
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import ruxcel


def peak_mib() -> float:
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (1024 * 1024 if sys.platform == "darwin" else 1024)


def make_workbook(rows: int, rich: bool) -> ruxcel.Workbook:
    workbook = ruxcel.Workbook.new()
    target = workbook.add_worksheet("Target")
    untouched = workbook.add_worksheet("Untouched")
    target.write("A1", number=10, style=ruxcel.Style(number_format="0.0"))
    target.write("A2", number=20, style=ruxcel.Style(number_format="0.00"))
    target.write("A3", formula=ruxcel.Formula("=A2*2", cached_value=40))
    if rich:
        style = ruxcel.Style(number_format="0.00")
        for row in range(1, rows + 1):
            if row % 32 == 0:
                untouched.write(
                    f"A{row}",
                    formula=ruxcel.Formula(f"={row}", cached_value=float(row)),
                    style=style,
                )
            else:
                untouched.write(f"A{row}", number=row, style=style)
    elif rows:
        untouched.write_matrix("A1", [[row] for row in range(1, rows + 1)])
    workbook.commit()
    return workbook


def cell_snapshot(cell: ruxcel.Cell) -> tuple[str, str, str]:
    if cell.type is ruxcel.CellType.FORMULA:
        formula = cell.formula
        value = f"{formula.expression}|cached={formula.has_cached_value}:{formula.cached_value!r}"
    else:
        value = cell.value
    return cell.type.name, value, cell.style.number_format or ""


def result_digest(workbook: ruxcel.Workbook | ruxcel.ReadWorkbook, rows: int, count: int) -> str:
    target = workbook.worksheet("Target")
    untouched = workbook.worksheet("Untouched")
    digest = hashlib.sha256()
    for row in range(1, count + 4):
        digest.update(repr(cell_snapshot(target.cell(f"A{row}"))).encode())
        digest.update(b"\n")
    for row in range(1, rows + 1):
        digest.update(repr(cell_snapshot(untouched.cell(f"A{row}"))).encode())
        digest.update(b"\n")
    return digest.hexdigest()


def worker(rows: int, count: int, rich: bool, mode: str) -> dict[str, object]:
    workbook = make_workbook(rows, rich)
    target = workbook.worksheet("Target")
    peak_before = peak_mib()
    start = time.perf_counter()
    if mode == "single":
        for _ in range(count):
            target.insert_rows(2)
            workbook.commit()
    else:
        target.insert_rows(2, count=count)
        workbook.commit()
    seconds = time.perf_counter() - start
    peak_after = peak_mib()
    return {
        "rows": rows,
        "count": count,
        "rich": rich,
        "mode": mode,
        "seconds": seconds,
        "peak_mib": peak_after,
        "peak_growth_mib": max(0.0, peak_after - peak_before),
        "digest": result_digest(workbook, rows, count),
        "xlsx_digest": result_digest(
            ruxcel.Workbook.open_read_bytes(workbook.to_bytes()), rows, count
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", default="0,2000,8000")
    parser.add_argument("--count", type=int, default=24)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--row-count", type=int)
    parser.add_argument("--rich", action="store_true")
    parser.add_argument("--mode", choices=("single", "batch"))
    args = parser.parse_args()
    if args.worker:
        assert args.row_count is not None and args.mode is not None
        print(json.dumps(worker(args.row_count, args.count, args.rich, args.mode)))
        return
    if args.count < 1 or args.repeats < 1:
        parser.error("count and repeats must be positive")
    row_counts = [int(value) for value in args.rows.split(",")]
    if any(value < 0 for value in row_counts):
        parser.error("row counts must be non-negative")
    print(json.dumps({"python": platform.python_version(), "ruxcel": ruxcel.__version__, "repeats": args.repeats, "count": args.count}))
    for rows in row_counts:
        for rich in (False, True):
            samples: dict[str, list[dict[str, Any]]] = {"single": [], "batch": []}
            for repeat in range(args.repeats):
                modes = ("single", "batch") if repeat % 2 == 0 else ("batch", "single")
                for mode in modes:
                    command = [sys.executable, str(Path(__file__).resolve()), "--worker", "--row-count", str(rows), "--count", str(args.count), "--mode", mode]
                    if rich:
                        command.append("--rich")
                    sample = json.loads(subprocess.check_output(command, text=True))
                    samples[mode].append(sample)
            for digest_key in ("digest", "xlsx_digest"):
                digests = {sample[digest_key] for mode in samples for sample in samples[mode]}
                if len(digests) != 1:
                    raise AssertionError(
                        f"different {digest_key} for rows={rows}, rich={rich}: {digests}"
                    )
            summary: dict[str, Any] = {"rows": rows, "rich": rich, "equal": True}
            for mode, mode_samples in samples.items():
                summary[mode] = {
                    "seconds_median": statistics.median(sample["seconds"] for sample in mode_samples),
                    "peak_mib_median": statistics.median(sample["peak_mib"] for sample in mode_samples),
                    "peak_growth_mib_median": statistics.median(sample["peak_growth_mib"] for sample in mode_samples),
                    "seconds_samples": [sample["seconds"] for sample in mode_samples],
                }
            print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
