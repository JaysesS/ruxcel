"""Measure Template.render while varying repeating blocks and untouched cells.

Run on Linux from the repository root after installing the local package:
    .venv/bin/python benchmarks/internal/template_blocks.py --cells 0,2000,8000,50000 --blocks 1,8,32 --repeats 3
"""

import argparse
import json
import platform
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import ruxcel

SLOTS = 32
ITEMS = (
    {"name": "Ada", "amount": 1},
    {"name": "Lin", "amount": 2},
    {"name": "Mia", "amount": 3},
)


def peak_mib() -> float:
    with Path("/proc/self/status").open() as stream:
        return (
            next(int(line.split()[1]) for line in stream if line.startswith("VmHWM:"))
            / 1024
        )


def reset_peak_mib() -> None:
    if sys.platform != "linux":
        raise RuntimeError("peak render memory measurement requires Linux")
    with open("/proc/self/clear_refs", "w") as peak_reset:
        peak_reset.write("5")


def make_source(cells: int, blocks: int) -> ruxcel.Workbook:
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    untouched = workbook.add_worksheet("Untouched")
    style = ruxcel.Style(font=ruxcel.Font(bold=True))
    for slot in range(SLOTS):
        row = slot * 3 + 1
        if slot < blocks:
            report.write(f"A{row}", text="{{#items}}")
            report.write(f"A{row + 1}", text="{{ item.name }}", style=style)
            report.write(f"B{row + 1}", text="{{ item.amount }}")
            report.write(f"A{row + 2}", text="{{/items}}")
        else:
            report.write(f"A{row}", text=f"Static {slot} start")
            report.write(f"A{row + 1}", text=f"Static {slot}", style=style)
            report.write(f"B{row + 1}", number=slot)
            report.write(f"A{row + 2}", text=f"Static {slot} end")
    if cells:
        untouched.write_matrix("A1", [[row] for row in range(1, cells + 1)])
    workbook.commit()
    return workbook


def check_result(
    workbook: ruxcel.Workbook | ruxcel.ReadWorkbook,
    cells: int,
    blocks: int,
    *,
    source: bool = False,
) -> None:
    report = workbook.worksheet("Report")
    untouched = workbook.worksheet("Untouched")
    for slot in range(SLOTS):
        row = slot * 3 + 1
        if source and slot < blocks:
            assert report.cell(f"A{row}").value == "{{#items}}"
            assert report.cell(f"A{row + 1}").value == "{{ item.name }}"
            assert report.cell(f"B{row + 1}").value == "{{ item.amount }}"
            assert report.cell(f"A{row + 2}").value == "{{/items}}"
            font = report.cell(f"A{row + 1}").style.font
            assert font is not None and font.bold
        elif slot < blocks:
            for index, item in enumerate(ITEMS):
                assert report.cell(f"A{row + index}").value == item["name"]
                assert report.cell(f"B{row + index}").number == item["amount"]
                font = report.cell(f"A{row + index}").style.font
                assert font is not None and font.bold
        else:
            assert report.cell(f"A{row}").value == f"Static {slot} start"
            assert report.cell(f"A{row + 1}").value == f"Static {slot}"
            assert report.cell(f"B{row + 1}").number == slot
            assert report.cell(f"A{row + 2}").value == f"Static {slot} end"
            font = report.cell(f"A{row + 1}").style.font
            assert font is not None and font.bold
    for row in range(1, cells + 1):
        assert untouched.cell(f"A{row}").number == row


def worker(cells: int, blocks: int) -> dict[str, object]:
    source = make_source(cells, blocks)
    template = ruxcel.Template.compile(source)
    reset_peak_mib()
    with Path("/proc/self/status").open() as stream:
        rss = next(int(line.split()[1]) for line in stream if line.startswith("VmRSS:"))
    peak_before = peak_mib()
    start = time.perf_counter()
    rendered = template.render({"items": ITEMS})
    seconds = time.perf_counter() - start
    peak_after = peak_mib()
    check_result(rendered, cells, blocks)
    xlsx = rendered.to_bytes()
    check_result(ruxcel.Workbook.open_read_bytes(xlsx), cells, blocks)
    check_result(source, cells, blocks, source=True)
    return {
        "cells": cells,
        "blocks": blocks,
        "seconds": seconds,
        "rss_kib": rss,
        "peak_mib": peak_after,
        "peak_source": "VmHWM",
        "peak_growth_mib": max(0.0, peak_after - peak_before),
        "xlsx_bytes": len(xlsx),
        "equal": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells", default="0,2000,8000,50000")
    parser.add_argument("--blocks", default="1,8,32")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--cell-count", type=int)
    parser.add_argument("--block-count", type=int)
    args = parser.parse_args()
    if args.worker:
        assert args.cell_count is not None and args.block_count is not None
        print(json.dumps(worker(args.cell_count, args.block_count)))
        return
    cells_list = [int(value) for value in args.cells.split(",")]
    blocks_list = [int(value) for value in args.blocks.split(",")]
    if args.repeats < 1 or any(cells < 0 for cells in cells_list):
        parser.error("repeats must be positive and cell counts non-negative")
    if any(blocks < 1 or blocks > SLOTS for blocks in blocks_list):
        parser.error(f"block counts must be between 1 and {SLOTS}")
    print(
        json.dumps(
            {
                "python": platform.python_version(),
                "ruxcel": ruxcel.__version__,
                "slots": SLOTS,
                "repeats": args.repeats,
            }
        )
    )
    for cells in cells_list:
        for blocks in blocks_list:
            samples: list[dict[str, Any]] = []
            for _ in range(args.repeats):
                command = [
                    sys.executable,
                    str(Path(__file__).resolve()),
                    "--worker",
                    "--cell-count",
                    str(cells),
                    "--block-count",
                    str(blocks),
                ]
                samples.append(json.loads(subprocess.check_output(command, text=True)))
            summary = {
                "cells": cells,
                "blocks": blocks,
                "seconds_median": statistics.median(
                    sample["seconds"] for sample in samples
                ),
                "peak_mib_median": statistics.median(
                    sample["peak_mib"] for sample in samples
                ),
                "peak_growth_mib_median": statistics.median(
                    sample["peak_growth_mib"] for sample in samples
                ),
                "xlsx_bytes_median": statistics.median(
                    sample["xlsx_bytes"] for sample in samples
                ),
                "seconds_samples": [sample["seconds"] for sample in samples],
                "equal": all(sample["equal"] for sample in samples),
            }
            print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
