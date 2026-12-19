"""Measure generating or reloading a checked W1 input, without a writer."""

from time import perf_counter_ns

from common.cache import generate, prepare, read_verified
from common.data import PROFILES, WIDTH, matrix_hash
from common.measure import peak_kib, rss_kib
from common.series import CACHE, Record


def jobs() -> list[Record]:
    result = []
    for profile in PROFILES:
        rows = 10_000
        info = prepare(CACHE, profile, rows)
        for mode in ("generate", "reload"):
            result.append(
                {
                    "case": "cache",
                    "pair": None,
                    "profile": profile,
                    "mode": mode,
                    "rows": rows,
                    "columns": WIDTH,
                    "participant": "generator",
                    **info,
                }
            )
    return result


def run(job: Record) -> Record:
    profile, n = job["profile"], job["rows"]
    before = rss_kib()
    started = perf_counter_ns()
    if job["mode"] == "generate":
        rows = generate(profile, n)
        digest = matrix_hash(rows)
    else:
        rows, info = read_verified(CACHE, profile, n)
        digest = str(info["input_sha256"])
    elapsed = perf_counter_ns() - started
    return {
        "elapsed_ns": elapsed,
        "peak_kib": peak_kib(),
        "rss_kib": before,
        "ready_kib": rss_kib(),
        "input_sha256": digest,
    }
