"""Render W1 from a reviewed pair of series. Aggregate only the official repeats."""

import hashlib
import io
import json
import re
import subprocess
import sys
import tarfile
import tomllib
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from common.pairs import combinations, ratio, report
from common.series import ROOT, Record, load
from jinja2 import Environment, FileSystemLoader, StrictUndefined

PEERS = ("openpyxl", "xlsxwriter")
BUILD_FILES = ("Cargo.toml", "Cargo.lock", "pyproject.toml", "ruxcel.pyi", "py.typed")


def source_hash(source: Path) -> str:
    files: list[str] = [*BUILD_FILES]
    for directory, folders, names in (source / "src").walk():
        if "target" in folders:
            folders.remove("target")
        files.extend(
            (directory / name).relative_to(source).as_posix()
            for name in names
            if name.endswith(".rs") or name in {"Cargo.lock", "Cargo.toml"}
        )
    lines = "".join(
        f"{hashlib.sha256((source / name).read_bytes()).hexdigest()}  {name}\n"
        for name in sorted(files)
    )
    return hashlib.sha256(lines.encode()).hexdigest()


def revision_source_hash(revision: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Expected a complete benchmark commit ID")
    data = subprocess.check_output(["git", "archive", revision, *BUILD_FILES, "src"], cwd=ROOT)
    with TemporaryDirectory() as folder, tarfile.open(fileobj=io.BytesIO(data)) as archive:
        archive.extractall(folder, filter="data")
        return source_hash(Path(folder))


def measurement(samples: list[Record], name: str) -> Record:
    rows = [s for s in samples if s["participant"] == name and s["phase"] == "measure"]
    times = [s["elapsed_ns"] / 1e9 for s in rows]
    return {
        "name": "Ruxcel"
        if name == "ruxcel"
        else "XlsxWriter"
        if name == "xlsxwriter"
        else "openpyxl",
        "mode": rows[0]["mode"],
        "lo": min(times),
        "hi": max(times),
        "numbers": [
            median(times),
            median(s["peak_kib"] for s in rows) / 1024,
            median(s["size_bytes"] for s in rows) / 1048576,
        ],
    }


def render(accepted: dict[str, str], branch: str) -> str:
    measured_wheel = accepted["wheel_sha256"]
    if "measured_revision" in accepted or "measured_wheel_sha256" in accepted:
        if not accepted.get("measured_revision") or not accepted.get("measured_wheel_sha256"):
            raise ValueError("Incomplete W1 benchmark build")
        for revision in (accepted["revision"], accepted["measured_revision"]):
            if revision_source_hash(revision) != accepted["sources_sha256"]:
                raise ValueError("W1 sources differ from the approved build")
        measured_wheel = accepted["measured_wheel_sha256"]
    report(accepted["openpyxl"], accepted["xlsxwriter"])
    points: list[Record] = []
    versions: dict[str, str] = {}
    machine: Record = {}
    for peer in PEERS:
        meta, raw = load(accepted[peer])
        if (
            meta["ruxcel"] != accepted["version"]
            or meta["sources_sha256"] != accepted["sources_sha256"]
            or meta["wheel_sha256"] != measured_wheel
            or meta["raw_sha256"] != accepted[f"{peer}_sha256"]
        ):
            raise ValueError(f"W1 approval does not match {peer}")
        if machine and any(
            machine[k] != meta["machine"][k]
            for k in ("os", "kernel", "cpu", "arch", "python", "ram_kib")
        ):
            raise ValueError("Incompatible W1 hosts")
        machine = meta["machine"]
        versions[peer] = meta["versions"][peer]
        for case, samples in combinations(meta, raw):
            valid = ratio(samples, peer, case["modes"]) is not None
            points.append(
                {
                    "peer": peer,
                    "profile": case["profile"],
                    "rows": case["rows"],
                    "series": [measurement(samples, name) for name in ("ruxcel", peer)]
                    if valid
                    else [],
                    "reason": ""
                    if valid
                    else "Unavailable. The pair lacks five validated repeats in the required order.",
                }
            )
    expected = {
        (p, kind, n)
        for p in PEERS
        for kind in ("numbers", "repeated", "unique", "mixed")
        for n in (10000, 100000)
    }
    if {(p["peer"], p["profile"], p["rows"]) for p in points} != expected or len(points) != len(
        expected
    ):
        raise ValueError("Unexpected W1 profile or size")
    template = Environment(
        loader=FileSystemLoader(ROOT / "scripts/theme"), autoescape=True, undefined=StrictUndefined
    ).get_template("w1.html")
    return template.render(
        points=points,
        versions=versions,
        accepted=accepted,
        machine=machine,
        branch=branch,
        measured_wheel=measured_wheel,
    )


def preview() -> str:
    path = ROOT / "benchmarks/results/site.json"
    if not path.exists():
        return ""
    accepted: dict[str, str] = json.loads(path.read_bytes())
    version = tomllib.loads((ROOT / "Cargo.toml").read_text())["package"]["version"]
    if version != accepted["version"] or source_hash(ROOT) != accepted["sources_sha256"]:
        return ""
    return render(accepted, "develop")


def standalone(content: str) -> str:
    """Reuse the site chart in an offline, self-contained report."""
    if not content:
        raise ValueError("The reviewed W1 data do not match these sources")
    assets = ROOT / "docs/assets"
    css = (assets / "common.css").read_text(encoding="utf-8")
    site = (assets / "site.css").read_text(encoding="utf-8")
    css += site[site.index("body.dark {") :] + (assets / "benchmarks.css").read_text(
        encoding="utf-8"
    )
    docs = (assets / "docs.js").read_text(encoding="utf-8")
    helpers = (
        docs[: docs.index("function highlight")]
        + docs[docs.index("function selectButton") : docs.index("// Match literals")]
    )
    charts = (assets / "benchmarks.js").read_text(encoding="utf-8")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ruxcel · XLSX export benchmarks</title><style>{css}</style></head>
<body class="dark"><main class="bench-page">{content}
<p class="bench-note">Timing starts with workbook creation and ends with XLSX bytes in memory.
Preparing the input and validating the output are outside the timer. Results apply only to these profiles and modes.
Streaming writers can use less memory on larger worksheets.</p></main>
<script>{helpers}
document.querySelectorAll('[data-icon]').forEach(el => el.innerHTML = icon(el.dataset.icon));
{charts}</script></body></html>"""


if __name__ == "__main__":
    if sys.argv[1:] == ["--release"]:
        print(render(json.loads(sys.stdin.read()), "main"))
    elif sys.argv[1:] == ["--standalone"]:
        print("\n".join(line.rstrip() for line in standalone(preview()).splitlines()))
    elif len(sys.argv) == 1:
        print(preview())
    else:
        raise SystemExit("Expected --standalone, --release or no arguments")
