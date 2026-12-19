"""Linux process memory counters, including native allocations."""

from pathlib import Path


def _status(field: str) -> int:
    with Path("/proc/self/status").open(encoding="ascii") as status:
        for line in status:
            if line.startswith(field):
                return int(line.split()[1])
    raise RuntimeError(f"Missing {field} in process status")


def rss_kib() -> int:
    return _status("VmRSS:")


def peak_kib() -> int:
    return _status("VmHWM:")
