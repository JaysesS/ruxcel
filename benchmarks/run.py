"""Run reproducible Ruxcel series from the repository root, or rebuild a summary."""

import argparse
import itertools
import json
import subprocess
import sys
import zlib
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from common.data import WIDTH, matrix, matrix_hash
from common.series import (
    CACHE,
    Record,
    directory,
    launch,
    load,
    record,
    save,
    sha256,
    start,
)

PROFILES = ("numbers", "mixed")


def worker(job: Record) -> Record:
    if job["case"] == "O09":
        from internal.matrix_stages import run as profile_matrix

        return profile_matrix(job)
    if job["case"] == "I4":
        from internal.scalar import run as scalar

        return scalar(job, CACHE)
    if job["case"] == "I5":
        from internal.multisheet import run as multisheet

        return multisheet(job, CACHE)
    if job["case"] in ("I6", "I7"):
        from internal.structural import run as structural

        return structural(job)
    if job["case"] == "O14":
        from internal.write_memory import run as write_memory

        return write_memory(job, CACHE)
    if job["case"] == "O13":
        from internal.read_memory import run as read_memory

        return read_memory(job, CACHE)
    if job["case"] == "cache":
        from internal.preparation import run as time_cache

        return time_cache(job)
    if job["case"] == "W1":
        from common.pairs import worker as write

        return write(job)
    if job["case"] == "I2":
        from internal.streaming import run as scan

        return scan(
            job["profile"],
            CACHE / job["fixture"],
            job["source"],
            job["metadata"],
            job["batch_size"],
            job["early"],
        )
    from internal.materialization import run

    return run(job["profile"], job["mode"])


def baselines(cases: list[str], variant: str | None) -> list[Record]:
    jobs: list[Record] = []
    if "I4" in cases and variant in ("new", "edit"):
        from internal.scalar import jobs as scalar_jobs

        jobs.extend(scalar_jobs(CACHE, variant))
    if "I5" in cases and variant in ("control", "normal", "stress"):
        from internal.multisheet import jobs as multisheet_jobs

        jobs.extend(multisheet_jobs(CACHE, variant))
    for case in cases:
        if case in ("I6", "I7"):
            from internal.structural import jobs as structural_jobs

            jobs.extend(structural_jobs(case))
    if "O09" in cases:
        from internal.matrix_stages import jobs as matrix_jobs

        jobs.extend(matrix_jobs())
    if "O14" in cases:
        from internal.write_memory import jobs as write_jobs

        jobs.extend(write_jobs(CACHE))
    if "O13" in cases:
        from internal.read_memory import jobs as read_jobs

        jobs.extend(read_jobs(CACHE, split=variant == "split"))
    if "cache" in cases:
        from internal.preparation import jobs as cache_jobs

        jobs.extend(cache_jobs())
    for case, profile in itertools.product([c for c in cases if c in ("I1", "I2", "I3")], PROFILES):
        common: Record = {
            "pair": None,
            "participant": "ruxcel",
            "case": case,
            "profile": profile,
            "rows": 10_000 if case == "I2" else 1_000,
            "columns": WIDTH,
        }
        if case == "I2":
            from internal.streaming import prepare

            path = prepare(profile, CACHE)
            digest = sha256(path)
            for source, metadata, size, early in itertools.product(
                ("path", "bytes"), (False, True), (1, 1000), (True, False)
            ):
                jobs.append(
                    {
                        **common,
                        "mode": "first" if early else "full",
                        "source": source,
                        "metadata": metadata,
                        "batch_size": size,
                        "early": early,
                        "fixture": str(path.relative_to(CACHE)),
                        "input_sha256": digest,
                        "input_bytes": path.stat().st_size,
                    }
                )
        else:
            digest = matrix_hash(matrix(profile, common["rows"]))
            modes = ("commit", "inside", "outside") if case == "I1" else ("write",)
            jobs.extend({**common, "mode": mode, "input_sha256": digest} for mode in modes)
    return jobs


def metric(rows: list[Record], field: str, divisor: int) -> str:
    values = [row[field] / divisor for row in rows]
    return f"{median(values):.3f} [{min(values):.3f}–{max(values):.3f}]"


def summary(series: str) -> None:
    meta, rows = load(series)
    if "pair" in meta:
        from common.pairs import summary as pair_summary

        pair_summary(meta, rows)
        return
    lines = [
        f"# Ruxcel {meta['ruxcel']} · {series}",
        "",
        (
            f"Sources `{meta['sources_sha256'][:12]}`, Linux {meta['machine']['arch']}, "
            f"CPython {meta['machine']['python']}. [Environment](manifest.json) · [Processes](raw.jsonl)."
        ),
        "",
        (
            "Each scenario uses one warmup followed by five measurements in separate processes. "
            "Values show the median [min–max]. RSS includes setup and native allocations before validation. "
            "Statistics exclude incomplete series. Desktop Excel acceptance was deferred."
        ),
        "",
        (
            "I1 and I3 use a prepared 1,000 × 20 matrix. I1 measures commit and the first read "
            "at A1 inside the block or U1 outside it. I3 measures workbook creation, writing and serialization to bytes."
        ),
        "",
        (
            "I2 reads a 10,000 × 20 worksheet with gaps and links. Timing starts before scan_batches. "
            "The first mode stops at rows[0]. The full mode consumes an independent stream to the end. "
            "Verifying SHA-256 before reading can warm the OS file cache."
        ),
        "",
        (
            "| Scenario | Profile | Mode | Input | Metadata | Batch size | Passed | Time, ms | "
            "First row, ms | Initial RSS, MiB | Peak RSS, MiB | XLSX, bytes |"
        ),
        "|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    if meta.get("cases") == ["O13"]:
        lines[6:10] = [
            (
                "The Data sheet contains the P3 input. Pad has one cell and XML padding to vary the ZIP size. "
                "The input lists the row count, Pad compression, padding in MiB and source. "
                "Computing SHA-256 before the check can warm the OS file cache."
            ),
            "",
            (
                "Open time ends when the workbook or scanner is returned. First-row latency includes retrieving typed values. "
                "A full scan includes row-by-row SHA-256. The first mode stops at the first row. "
                "The reject mode checks the expected compression ratio failure. RSS after release includes input bytes "
                "when the caller holds them."
            ),
            "",
        ]
        if any("-split-" in job["label"] for job in meta["jobs"]):
            lines[6] = (
                "Archive memory check. Data contains P3 numbers. Each of 12 adjacent sheets has one number "
                "and 1 MiB of uncompressed XML spaces. Each Pad sheet is checked after timing. "
                "Computing SHA-256 before the run can warm the OS file cache."
            )
    if meta.get("cases") == ["cache"]:
        lines[6:10] = [
            (
                "Preparing a 10,000 × 20 matrix without writing XLSX. Generate includes row generation and hashing. "
                "Reload includes decoding the local JSONL and verifying both hashes. The OS file cache was left intact."
            ),
            "",
        ]
    extra: dict[str, tuple[str, int]] = {}
    if "I4" in meta.get("cases", []):
        lines[6:10] = [
            (
                "I4. Text in A1:A1000. Workbook creation or opening and input setup finish before timing. "
                "Total time includes writing and serialization to bytes. Write time ends just before to_bytes."
            ),
            "",
        ]
        extra["write_ns"] = ("Write, ms", 10**6)
    if "I5" in meta.get("cases", []):
        lines[6:10] = [
            (
                "I5. The benchmark times opening and saving a workbook with three sheets, Data1–Data3, to a new file. "
                "For save_edit, only Data2!A3 changes before timing. Hashing the source with SHA-256 warms the file cache. "
                "All decompressed parts were checked against the reference. Warmup saves were also reopened."
            ),
            "",
        ]
    structural = any(c in meta.get("cases", []) for c in ("I6", "I7"))
    reliable_peak = not structural or all(
        r.get("peak_source") == "VmHWM" for r in rows if r["status"] == "ok"
    )
    if structural:
        lines[6:10] = [
            (
                "I6. Compare 24 individual inserts, each followed by commit, with one count=24 insert and commit. "
                "Peak memory includes setup. Checksums were verified before and after the XLSX round trip."
            ),
            "",
            (
                "I7. Timing covers Template.render. Peak memory resets after compilation. Checks cover 32 slots, "
                "style, the untouched sheet, the source template and reopening the XLSX."
            ),
            "",
        ]
        if not reliable_peak:
            lines[6:6] = [
                (
                    "This summary omits peak RSS. The raw data records ru_maxrss, "
                    "which may include memory from the parent process before exec."
                ),
                "",
            ]
    if "O09" in meta.get("cases", []):
        lines[6:10] = [
            (
                "W1 diagnostics on a 2,000 × 20 matrix. Total time includes workbook and worksheet creation. "
                "Writing includes write_matrix and chunk preparation. Each run calls commit explicitly before "
                "to_bytes or after each 1,000 rows in chunks mode. This input has no cross-library comparison."
            ),
            "",
        ]
        extra.update(
            {
                "write_ns": ("Write, ms", 10**6),
                "commit_ns": ("Commit, ms", 10**6),
                "output_ns": ("Output, ms", 10**6),
            }
        )
        if meta.get("diagnostic_only"):
            lines[6:6] = [
                (
                    "Diagnostic build with Rust Instant timers. "
                    "The breakdown helps identify stages to investigate. "
                    "Elapsed time for this build is not comparable to W1. "
                    "Build populates rust_xlsxwriter. ZIP includes save_to_writer and closing the archive. "
                    "Finalization covers XML changes and repacking. Timestamps went to stderr."
                ),
                "",
            ]
            extra.update(
                {
                    "copy_ns": ("Copy, ms", 10**6),
                    "validate_ns": ("Validation, ms", 10**6),
                    "build_ns": ("Build, ms", 10**6),
                    "package_ns": ("ZIP, ms", 10**6),
                    "errors_ns": ("Errors, ms", 10**6),
                    "finalize_ns": ("Finalization, ms", 10**6),
                }
            )
    if "O14" in meta.get("cases", []):
        lines[6:10] = [
            (
                "O14. Total time includes creation or opening, edits, commit and output. "
                "Path and bytes identify the output method. Disk usage is the peak allocated space in the output directory "
                "sampled every 10 ms and after exit. Shorter spikes may exceed the reported peak. "
                "All validation takes place outside the timed interval."
            ),
            "",
        ]
        extra.update(
            {
                "build_ns": ("Create, ms", 10**6),
                "open_ns": ("Open, ms", 10**6),
                "edit_ns": ("Edit, ms", 10**6),
                "commit_ns": ("Commit, ms", 10**6),
                "output_ns": ("Output, ms", 10**6),
                "rss_ready_kib": ("Before output, MiB", 1024),
                "rss_output_kib": ("After output, MiB", 1024),
                "disk_peak_bytes": ("Disk, MiB", 1024**2),
            }
        )

    if "O13" in meta.get("cases", []):
        extra.update(
            {
                "open_ns": ("Open, ms", 10**6),
                "rss_open_kib": ("After open, MiB", 1024),
                "rss_first_kib": ("First row, MiB", 1024),
                "rss_released_kib": ("After close, MiB", 1024),
                "rss_final_kib": ("After releasing input, MiB", 1024),
            }
        )
    for name, _ in extra.values():
        lines[-2] += f" {name} |"
        lines[-1] += "---:|"
    for index, job in enumerate(meta["jobs"]):
        group = [r for r in rows if r["job"] == index]
        valid = [r for r in group if r["status"] == "ok" and r["phase"] == "measure"]
        good = len(valid) == 5 and len(group) == 6 and all(r["status"] == "ok" for r in group)
        label = [
            job["case"],
            job["profile"],
            job["mode"],
            job.get("label", job.get("source", "—")),
            str(job.get("metadata", "—")),
            str(job.get("batch_size", "—")),
            f"{len(valid)}/5",
        ]
        measures = [
            metric(valid, key, scale)
            if good and valid[0].get(key) is not None and (key != "peak_kib" or reliable_peak)
            else "—"
            for key, scale in (
                ("elapsed_ns", 10**6),
                ("first_ns", 10**6),
                ("rss_kib", 1024),
                ("peak_kib", 1024),
            )
        ]
        size = metric(valid, "size_bytes", 1) if good and valid[0]["size_bytes"] else "—"
        measures.append(size)
        for key, (_, scale) in extra.items():
            measures.append(
                metric(valid, key, scale) if good and valid[0].get(key) is not None else "—"
            )
        lines.append("| " + " | ".join([*label, *measures]) + " |")
    lines.extend(
        f"\n- Process {row['order']} · {row['status']} · {row['reason']}"
        for row in rows
        if row["status"] != "ok"
    )
    lines.extend(
        [
            "",
            "## Reproduction",
            "",
            (
                "Run from the repository root in an environment with the verified release wheel. "
                "Use a fresh series ID for new measurements."
            ),
            "",
            "```bash",
            meta["command"],
            f"python benchmarks/run.py --summary {series}",
            "```",
            "",
        ]
    )
    (directory(series) / "summary.md").write_text("\n".join(lines))


def run_internal(job: Record, repetition: int) -> Record:
    python = Path(sys.executable)
    if job["case"] in ("I5", "O14"):
        with TemporaryDirectory(dir=CACHE) as output:
            result = launch(
                python,
                {**job, "output_dir": Path(output).name, "reopen": repetition == 0},
            )
    else:
        result = launch(python, job)
    if (
        result["status"] == "ok"
        and job["case"] == "I6"
        and result["digest"] != result["xlsx_digest"]
    ):
        result.update(status="incorrect", reason="I6 XLSX digest mismatch", validation="failed")
    return result


def repeat_jobs(
    meta: Record, jobs: list[Record], origin: str, selection: list[int] | None
) -> list[Record]:
    """Reuse a recorded design. The two wheels still run in fresh processes."""
    baseline, _ = load(origin)
    for field in ("generator", "threads_and_seed", "rss_limit_kib", "timeout_s"):
        if baseline[field] != meta[field]:
            raise ValueError(f"Different benchmark settings: {field}")
    if baseline["machine"]["python"] != meta["machine"]["python"]:
        raise ValueError("Python does not match the baseline")
    if baseline.get("jobs") != jobs:
        raise ValueError("Input definitions differ from the baseline")
    if selection is None:
        selection = list(range(len(jobs)))
    if (
        not selection
        or len(set(selection)) != len(selection)
        or any(i < 0 or i >= len(jobs) for i in selection)
    ):
        raise ValueError("Invalid job selection")
    meta.update(reference=origin, reference_jobs=selection)
    if baseline["wheel_sha256"] == meta["wheel_sha256"]:
        # The old wheel can be sampled again while the tree holds the candidate.
        meta["working_sources_sha256"] = meta["sources_sha256"]
        meta["sources_sha256"] = baseline["sources_sha256"]
        meta["commit"] = baseline["commit"]
    return [jobs[i] for i in selection]


def run_baselines(
    series: str,
    cases: list[str],
    wheel: Path,
    variant: str | None = None,
    origin: str | None = None,
    selection: list[int] | None = None,
) -> None:
    meta = start(series, wheel)
    jobs = baselines(cases, variant)
    if origin:
        jobs = repeat_jobs(meta, jobs, origin, selection)
    meta.update(
        jobs=jobs,
        cases=cases,
        cache="SHA-256 before every path or bytes scan, OS cache not flushed",
        i2_input={
            "compression": f"zipfile.ZIP_DEFLATED default zlib {zlib.ZLIB_RUNTIME_VERSION}",
            "gaps": [2, 1000, 1001, 9999],
            "link": "T1 https://example.com Details",
            "zip_date": "1980-01-01",
            "core_time": "2000-01-01T00:00:00Z",
        },
    )
    if "I2" not in cases:
        del meta["i2_input"]
    save(meta)
    failed = False
    fingerprints: dict[str, str] = {}
    try:
        for index, job in enumerate(jobs):
            print(
                index + 1,
                "/",
                len(jobs),
                job["case"],
                job["profile"],
                job["mode"],
                flush=True,
            )
            for repetition in range(6):
                entry = {
                    **job,
                    "job": index,
                    "order": index * 6 + repetition + 1,
                    "phase": "warmup" if repetition == 0 else "measure",
                    "repeat": repetition,
                }
                if "fixture" in job and sha256(CACHE / job["fixture"]) != job.get(
                    "cache_sha256", job["input_sha256"]
                ):
                    raise ValueError(f"Input changed during measurement: {job['fixture']}")
                result = run_internal(job, repetition)
                if job["case"] in ("I4", "I6") and result["status"] == "ok":
                    fingerprint = result["digest" if job["case"] == "I6" else "styles_sha256"]
                    if fingerprints.setdefault(job["input_sha256"], fingerprint) != fingerprint:
                        result.update(
                            status="incorrect",
                            reason="Different results across modes",
                            validation="failed",
                        )
                record(series, entry, result)
                if repetition == 5:
                    save(meta)
                if result["status"] != "ok":
                    print(result, flush=True)
                    failed = True
                    if result["status"] == "incorrect":
                        raise ValueError("Check correctness before measuring this case again")
                    break
    finally:
        save(meta)
        if "raw_sha256" in meta:
            summary(series)
    if failed:
        raise SystemExit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--case",
        nargs="+",
        choices=(
            "I1",
            "I2",
            "I3",
            "I4",
            "I5",
            "I6",
            "I7",
            "W1",
            "cache",
            "O09",
            "O13",
            "O14",
        ),
    )
    pairs = parser.add_mutually_exclusive_group()
    pairs.add_argument("--pair", choices=("openpyxl", "xlsxwriter"))
    pairs.add_argument("--all-pairs", action="store_true")
    stage = parser.add_mutually_exclusive_group()
    stage.add_argument("--check", action="store_true")
    stage.add_argument("--pilot", action="store_true")
    stage.add_argument("--from-pilot")
    parser.add_argument(
        "--variant", choices=("new", "edit", "control", "normal", "stress", "split")
    )
    parser.add_argument("--series")
    parser.add_argument("--wheel", type=Path)
    parser.add_argument("--summary")
    parser.add_argument(
        "--report",
        nargs=2,
        metavar=("OPENPYXL", "XLSXWRITER"),
        help="Rebuild the combined W1 Markdown on stdout",
    )
    parser.add_argument("--reference", help="Prior internal series ID with the same inputs")
    parser.add_argument("--jobs", nargs="+", type=int, help="Zero-based job indices in that series")
    parser.add_argument("--worker", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.jobs and not args.reference:
        parser.error("--jobs needs --reference")
    if args.reference and (not args.case or "W1" in args.case or args.summary or args.worker):
        parser.error("--reference is only for internal samples")
    if args.worker:
        job = json.loads(args.worker)
        try:
            result = worker(job)
            # Inspect the loaded extension only after timing and peak RSS sampling.
            extension = sys.modules.get("ruxcel.ruxcel")
            if extension is not None and extension.__file__:
                result["extension_sha256"] = sha256(Path(extension.__file__))
            if (
                "input_sha256" in job
                and result.get("input_sha256", job["input_sha256"]) != job["input_sha256"]
            ):
                raise ValueError("Worker input digest mismatch")
            print(json.dumps({"status": "ok", "validation": "passed", **result}))
        except (AssertionError, ValueError) as error:
            print(
                json.dumps(
                    {
                        "status": "incorrect",
                        "reason": repr(error),
                        "validation": "failed",
                    }
                )
            )
        except MemoryError:
            print(json.dumps({"status": "oom", "reason": "MemoryError"}))
    elif args.report:
        from common.pairs import report

        print(report(*args.report))
    elif args.summary:
        summary(args.summary)
    elif args.case == ["W1"] and args.series and args.wheel and args.all_pairs:
        from common.pairs import INCORRECT_RUXCEL, python_for

        failures: list[str] = []
        for pair in ("openpyxl", "xlsxwriter"):
            if not python_for(pair).is_file():
                parser.error(f"Missing environment for {pair}")
        for pair in ("openpyxl", "xlsxwriter"):
            flags = [
                str(python_for(pair)),
                sys.argv[0],
                "--case",
                "W1",
                "--pair",
                pair,
                "--wheel",
                str(args.wheel),
                "--series",
                f"{args.series}-{pair}",
            ]
            if args.from_pilot:
                flags.extend(["--from-pilot", f"{args.from_pilot}-{pair}"])
            elif args.check or args.pilot:
                flags.append("--check" if args.check else "--pilot")
            else:
                parser.error("Choose --check, --pilot or --from-pilot ID")
            status = subprocess.call(flags)
            if status == INCORRECT_RUXCEL:
                raise SystemExit(f"Incorrect Ruxcel result in {pair}, stopping W1")
            if status:
                failures.append(pair)
        if failures:
            raise SystemExit(f"Failed pairs: {failures}")
    elif args.case == ["W1"] and args.series and args.wheel and args.pair:
        from common.pairs import python_for, run

        if not (args.check or args.pilot or args.from_pilot):
            parser.error("W1 requires --check, --pilot or --from-pilot ID")
        python = python_for(args.pair)
        if Path(sys.prefix) != python.parent.parent:
            raise SystemExit(subprocess.call([str(python), *sys.argv]))
        run(
            args.series,
            args.pair,
            args.wheel,
            "check" if args.check else "pilot" if args.pilot else "main",
            args.from_pilot,
        )
    elif args.case and (
        "W1" in args.case or args.pair or args.pilot or args.check or args.from_pilot
    ):
        parser.error("Use --case W1 --pair NAME --series ID --wheel PATH")
    elif args.series and args.wheel and args.case:
        if set(args.case) <= {"I1", "I2", "I3"} or set(args.case) <= {"I6", "I7"}:
            allowed: tuple[str | None, ...] = (None,)
        elif args.case == ["I4"]:
            allowed = ("new", "edit")
        elif args.case == ["I5"]:
            allowed = ("control", "normal", "stress")
        elif args.case == ["O13"]:
            allowed = (None, "split")
        elif len(args.case) == 1:
            allowed = (None,)
        else:
            parser.error("Use separate series for distinct workloads")
        if args.variant not in allowed:
            parser.error(f"Expected --variant from {allowed}")
        run_baselines(args.series, args.case, args.wheel, args.variant, args.reference, args.jobs)
    else:
        parser.error("Provide --summary ID or --series ID --wheel PATH --case I1 I2 I3")


if __name__ == "__main__":
    main()
