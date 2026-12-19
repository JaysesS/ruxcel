"""I6 and I7. Reuse the standalone fixtures and checks with the series controller."""

import hashlib
from itertools import product

from common.series import Record

from internal import insert_rows, template_blocks


def jobs(case: str) -> list[Record]:
    result = []
    common: Record = {"case": case, "pair": None, "participant": "ruxcel", "columns": 1}
    if case == "I6":
        for n, rich, mode in product(
            (0, 2000, 8000), (False, True), ("single", "batch")
        ):
            key = f"I6/v1/Target:A1:A3/24/Untouched:{n}/rich:{rich}"
            result.append(
                {
                    **common,
                    "rows": n,
                    "count": 24,
                    "rich": rich,
                    "profile": "rich" if rich else "plain",
                    "mode": mode,
                    "label": f"{n} cells",
                    "input_sha256": hashlib.sha256(key.encode()).hexdigest(),
                }
            )
    else:
        for n, blocks in product((0, 2000, 8000, 50000), (1, 8, 32)):
            key = f"I7/v1/{template_blocks.SLOTS}/{blocks}/{template_blocks.ITEMS!r}/Untouched:{n}"
            result.append(
                {
                    **common,
                    "rows": n,
                    "blocks": blocks,
                    "profile": f"{blocks} blocks",
                    "mode": "render",
                    "label": f"{n} cells",
                    "input_sha256": hashlib.sha256(key.encode()).hexdigest(),
                }
            )
    return result


def run(job: Record) -> Record:
    if job["case"] == "I6":
        result: Record = insert_rows.worker(
            job["rows"], job["count"], job["rich"], job["mode"]
        )
    else:
        result = template_blocks.worker(job["rows"], job["blocks"])
    return {
        **result,
        "elapsed_ns": round(result["seconds"] * 1e9),
        "peak_kib": round(result["peak_mib"] * 1024),
        "size_bytes": result["xlsx_bytes"],
    }
