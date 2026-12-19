"""One Linux process per sample. Keep measurements and their provenance together."""

import hashlib
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryFile
from typing import Any
from zipfile import ZipFile

from common.data import VERSION

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "benchmarks" / "results"
CACHE = ROOT / "target" / "benchmark-cache"
TIMEOUT = 600
LIMIT_KIB = 16 * 1024**2
ENV = {"PYTHONHASHSEED": "0", "RAYON_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
Record = dict[str, Any]


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def source_digest(*paths: str) -> str:
    files = subprocess.check_output(
        ["git", "ls-files", "-co", "--exclude-standard", "--", *paths],
        cwd=ROOT,
        text=True,
    )
    lines = (
        f"{sha256(ROOT / name)}  {name}\n"
        for name in sorted(files.splitlines())
        if (ROOT / name).is_file()
    )
    return hashlib.sha256("".join(lines).encode()).hexdigest()


def verify_wheel(wheel: Path) -> str:
    import ruxcel

    site = Path(ruxcel.__file__).parent.parent
    with ZipFile(wheel) as archive:
        files = [name for name in archive.namelist() if name.startswith("ruxcel/")]
        if not any(name.endswith(".so") for name in files):
            raise ValueError("Expected a Linux Ruxcel wheel")
        for name in files:
            if archive.read(name) != (site / name).read_bytes():
                raise ValueError(f"Installed file differs from wheel: {name}")
    return sha256(wheel)


def machine() -> Record:
    cpu = Path("/proc/cpuinfo").read_text()
    memory = Path("/proc/meminfo").read_text().splitlines()[0]
    return {
        "os": platform.freedesktop_os_release().get("PRETTY_NAME"),
        "kernel": platform.release(),
        "arch": platform.machine(),
        "cpu": next(
            (
                s.split(":")[-1].strip()
                for s in cpu.splitlines()
                if s.startswith("model name")
            ),
            None,
        ),
        "cpus": len(os.sched_getaffinity(0)),
        "ram_kib": int(memory.split()[1]),
        "available_kib": int(
            next(
                s
                for s in Path("/proc/meminfo").read_text().splitlines()
                if s.startswith("MemAvailable:")
            ).split()[1]
        ),
        "free_disk_bytes": shutil.disk_usage(ROOT).free,
        "python": platform.python_version(),
        "rust": subprocess.check_output(["rustc", "-V"], text=True).strip(),
    }


def _disk_usage(folder: Path) -> int:
    allocated = 0
    for path in folder.iterdir():
        try:
            allocated += path.stat().st_blocks * 512
        except FileNotFoundError:
            continue  # atomic rename during the scan
    return allocated


def launch(
    python: Path, job: Record, *, timeout: float = TIMEOUT, limit_kib: int = LIMIT_KIB
) -> Record:
    """Watch the child's RSS through validation, report only its pre-validation peak."""
    command = [str(python), "benchmarks/run.py", "--worker", json.dumps(job)]
    started = time.monotonic()
    worker_env = {**os.environ, **ENV, "TMPDIR": str(CACHE), "PYTHONNOUSERSITE": "1"}
    worker_env.pop("PYTHONPATH", None)
    worker_env.pop("PYTHONOPTIMIZE", None)
    folder = CACHE / job["output_dir"] if "output_dir" in job else None
    disk_peak = 0
    if folder:
        worker_env["TMPDIR"] = str(folder)

    def failure(status: str, reason: str) -> Record:
        result: Record = {
            "status": status,
            "reason": reason,
            "process_ns": round((time.monotonic() - started) * 1e9),
        }
        if folder:
            result["disk_peak_bytes"] = max(disk_peak, _disk_usage(folder))
        return result

    with (
        TemporaryFile(dir=CACHE) as log,
        subprocess.Popen(
            command, cwd=ROOT, env=worker_env, stdout=log, stderr=log
        ) as child,
    ):
        status = Path(f"/proc/{child.pid}/status")
        try:
            while child.poll() is None:
                if time.monotonic() - started > timeout:
                    child.kill()
                    return failure("timeout", f"Exceeded {timeout}s")
                try:
                    with status.open() as stream:
                        hwm = next(
                            (
                                int(s.split()[1])
                                for s in stream
                                if s.startswith("VmHWM:")
                            ),
                            0,
                        )
                except (ProcessLookupError, FileNotFoundError):
                    hwm = 0
                if hwm > limit_kib:
                    child.kill()
                    return failure("oom", f"Observed {hwm} KiB > {limit_kib} KiB")
                if folder:
                    disk_peak = max(disk_peak, _disk_usage(folder))
                time.sleep(0.01 if folder else 0.02)
        except BaseException:
            if child.poll() is None:
                child.kill()
            raise
        if time.monotonic() - started > timeout:
            return failure("timeout", f"Exceeded {timeout}s")
        log.seek(0)
        output = log.read().decode(errors="replace").strip().replace(str(ROOT), ".")
        if child.returncode != 0:
            return failure("error", f"exit {child.returncode}: {output[-400:]}")
        if not output:
            return failure("error", "No worker result")
        try:
            result: Record = json.loads(output.splitlines()[-1])
        except json.JSONDecodeError:
            return failure("error", f"Invalid worker response: {output[-400:]}")
        if folder:
            result["disk_peak_bytes"] = max(disk_peak, _disk_usage(folder))
        result["process_ns"] = round((time.monotonic() - started) * 1e9)
        if (result.get("peak_kib") or 0) > limit_kib:
            result.update(status="oom", reason="Exceeded RSS budget")
        return result


def directory(series: str) -> Path:
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", series):
        raise ValueError("Invalid series identifier")
    return RESULTS / series


def start(series: str, wheel: Path) -> Record:
    from importlib.metadata import version

    digest = verify_wheel(wheel)
    CACHE.mkdir(parents=True, exist_ok=True)
    metadata = {
        "series": series,
        "started_utc": datetime.now(UTC).isoformat(),
        "commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        "sources_sha256": source_digest(
            "Cargo.toml",
            "Cargo.lock",
            "pyproject.toml",
            "ruxcel.pyi",
            "py.typed",
            "src",
        ),
        "runner_sha256": source_digest("benchmarks/*.py"),
        "wheel": wheel.name,
        "wheel_sha256": digest,
        "ruxcel": version("ruxcel"),
        "machine": machine(),
        "generator": VERSION,
        "threads_and_seed": ENV,
        "timeout_s": TIMEOUT,
        "rss_limit_kib": LIMIT_KIB,
        "command": shlex.join(["python", *sys.argv]).replace(str(ROOT) + "/", ""),
        "compression": "Ruxcel default Deflate",
        "warmups": 1,
        "repetitions": 5,
        "order": "raw.jsonl order, one process at a time",
    }
    directory(series).mkdir(parents=True, exist_ok=False)
    save(metadata)
    return metadata


def save(manifest: Record) -> None:
    folder = directory(manifest["series"])
    raw = folder / "raw.jsonl"
    if raw.exists():
        manifest["raw_sha256"] = sha256(raw)
    temp = folder / "manifest.tmp"
    temp.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    temp.replace(folder / "manifest.json")


def record(series: str, job: Record, result: Record) -> None:
    row = {
        "series": series,
        "reason": None,
        "elapsed_ns": None,
        "rss_kib": None,
        "peak_kib": None,
        "size_bytes": None,
        "validation": "not completed",
        **job,
        **result,
    }
    with (directory(series) / "raw.jsonl").open("a") as stream:
        print(json.dumps(row, ensure_ascii=False, separators=(",", ":")), file=stream)


def load(series: str) -> tuple[Record, list[Record]]:
    folder = directory(series)
    meta = json.loads((folder / "manifest.json").read_text())
    path = folder / "raw.jsonl"
    if meta["series"] != series or meta.get("raw_sha256") != sha256(path):
        raise ValueError(f"Series {series} has missing or inconsistent data")
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    if not rows or any(row["series"] != series for row in rows):
        raise ValueError("Unexpected series in raw.jsonl")
    return meta, rows
