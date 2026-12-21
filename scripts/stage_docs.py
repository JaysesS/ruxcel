"""Reconcile trusted main records with PyPI and prepare one local Pages tree."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import urlopen

from packaging.utils import parse_wheel_filename
from packaging.version import Version

from scripts.docs_versions import assemble


def verified_url(record: dict[str, str], response: bytes, revision: str) -> str | None:
    version = record["version"]
    filename = record["wheel"]
    name, number, _, _ = parse_wheel_filename(filename)
    if (
        name != "ruxcel"
        or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version)
        or str(number) != version
        or Path(filename).name != filename
        or not re.fullmatch("[0-9a-f]{40}", revision)
        or record["revision"] != revision
        or not re.fullmatch("[0-9a-f]{64}", record["sha256"])
    ):
        raise ValueError(f"Invalid release identity for {version} at {revision}")
    metadata = json.loads(response)
    info = metadata["info"]
    if info["name"] != "ruxcel" or info["version"] != version or info["yanked"]:
        raise ValueError(f"Wrong version or yanked release: {version}")
    for item in metadata["urls"]:
        if item["filename"] != filename:
            continue
        url: str = item["url"]
        location = urlsplit(url)
        if (
            item["yanked"]
            or item["packagetype"] != "bdist_wheel"
            or item["digests"]["sha256"] != record["sha256"]
            or location.scheme != "https"
            or location.netloc != "files.pythonhosted.org"
            or location.path.split("/")[-1] != filename
        ):
            raise ValueError(f"Unverified PyPI file: {filename}")
        return url
    return None


def download(record: dict[str, str], dest: Path, revision: str) -> Path | None:
    url = f"https://pypi.org/pypi/ruxcel/{record['version']}/json"
    try:
        with urlopen(url, timeout=30) as data:
            if data.geturl() != url:
                raise ValueError("Unexpected package index redirect")
            wheel_url = verified_url(record, data.read(), revision)
    except HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    if not wheel_url:
        return None
    with urlopen(wheel_url, timeout=60) as stream:
        binary = stream.read()
        if stream.geturl() != wheel_url or hashlib.sha256(binary).hexdigest() != record["sha256"]:
            raise ValueError("Downloaded wheel differs from release record")
    path = dest / record["wheel"]
    path.write_bytes(binary)
    return path


def snapshot(revision: str, folder: Path) -> None:
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("Expected a complete commit ID")
    with subprocess.Popen(["git", "archive", revision], stdout=subprocess.PIPE) as process:
        with tarfile.open(fileobj=process.stdout, mode="r|") as archive:
            archive.extractall(folder, filter="data")
        if process.wait():
            raise ValueError(f"Cannot export {revision}")


def build(source: Path, revision: str, wheel: Path, release: str = "") -> Path:
    version = tomllib.loads((source / "Cargo.toml").read_text())["package"]["version"]
    if release and version != release:
        raise ValueError("Package and release version differ")
    env = {
        **os.environ,
        "RUXCEL_DOCS_ARCHIVE": "1",
        "RUXCEL_DOCS_RELEASE": release,
        "RUXCEL_DOCS_REVISION": revision,
    }
    env.pop("VIRTUAL_ENV", None)
    env.pop("UV_PROJECT_ENVIRONMENT", None)
    python = source / ".venv/bin/python"

    def run(*cmd: str | Path) -> None:
        subprocess.run(cmd, check=True, cwd=source, env=env)

    run("uv", "sync", "--locked", "--group", "docs", "--no-install-project", "--python", "3.14")
    run(python, "scripts/check_release.py", "--source", ".", wheel)
    run("uv", "pip", "install", "--python", python, "--no-deps", wheel)
    run(python, "-I", "scripts/verify_installation.py", wheel)
    run("make", "docs")
    return source / "site"


def update_comparisons(archive: Path, approvals: list[dict[str, str]]) -> list[Path]:
    by_version = {a["version"]: a for a in approvals}
    if len(by_version) != len(approvals):
        raise ValueError("Duplicate W1 approvals")

    for version, accepted in by_version.items():
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
            raise ValueError(f"Invalid W1 version: {version}")
        receipt = json.loads((archive / f"{version}.json").read_bytes())
        if (
            receipt["version"] != version
            or receipt["sha256"] != accepted["wheel_sha256"]
            or receipt["revision"] != accepted["revision"]
        ):
            raise ValueError(f"Unverified W1 release: {version}")
        if "measurements_from" in accepted:
            source = accepted["measurements_from"]
            if (
                source not in by_version
                or "measurements_from" in by_version[source]
                or Version(source) >= Version(version)
                or set(accepted) != {"version", "revision", "wheel_sha256", "measurements_from"}
            ):
                raise ValueError(f"Invalid benchmark source for {version}: {source}")

    return [
        _write_comparison(archive, version, by_version[record.get("measurements_from", version)])
        for version, record in by_version.items()
    ]


def _write_comparison(archive: Path, version: str, measurements: dict[str, str]) -> Path:
    path = archive / version / "benchmarks/index.html"
    html = path.read_text(encoding="utf-8")
    start = "<!-- W1 start -->"
    end = "<!-- W1 end -->"
    if html.count(start) != 1 or html.count(end) != 1 or html.index(start) > html.index(end):
        raise ValueError("Missing Benchmarks markers")
    rendered = subprocess.check_output(
        [sys.executable, "scripts/site_w1.py", "--release"],
        input=json.dumps({**measurements, "docs_version": version}),
        text=True,
        env={**os.environ, "PYTHONPATH": "benchmarks"},
    )
    # The first archived template placed Method outside the replaceable W1 section.
    tail, removed = re.subn(
        r'^\s*<div class="prose"><h2>Method</h2>.*?</div>',
        "",
        html.split(end)[1],
        count=1,
        flags=re.DOTALL,
    )
    if removed or version != measurements["version"]:
        index = path.parents[1] / "search/search_index.json"
        search = json.loads(index.read_bytes())
        for entry in search["docs"]:
            if entry["location"] == "benchmarks/":
                entry["text"] = "XLSX export time, peak memory and file size."
                if version != measurements["version"]:
                    entry["text"] += f" Measured on Ruxcel {measurements['version']}."
        index.write_text(json.dumps(search, ensure_ascii=False, separators=(",", ":")))
    for asset in ("benchmarks.css", "benchmarks.js"):
        shutil.copy2(Path("docs/assets") / asset, path.parents[1] / "assets" / asset)
    path.write_text(html.split(start)[0] + start + "\n" + rendered + end + tail, encoding="utf-8")
    return path


def reconcile(archive: Path, output: Path, dev: str, records: list[dict[str, str]]) -> None:
    if len({r["version"] for r in records}) != len(records):
        raise ValueError("Duplicate release records")
    output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=output.parent.resolve()) as work:
        root = Path(work)
        staged = root / "archive"
        if archive.exists():
            shutil.copytree(archive, staged, symlinks=True)
        else:
            staged.mkdir()
        awaiting_wheel: set[str] = set()
        for record in records:
            version = record["version"]
            if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
                raise ValueError(f"Invalid version {version}")
            folder = staged / version
            receipt = staged / f"{version}.json"
            if folder.exists():
                if json.loads(receipt.read_bytes()) != record:
                    raise ValueError(f"Cannot overwrite approved release {version}")
                continue
            revision = record["revision"]
            if not re.fullmatch("[0-9a-f]{40}", revision):
                raise ValueError("Invalid revision")
            subprocess.run(["git", "merge-base", "--is-ancestor", revision, "HEAD"], check=True)
            source = root / version
            snapshot(revision, source)
            wheel = download(record, root, revision)
            if wheel is None:
                awaiting_wheel.add(version)
                print(f"{version}: awaiting production wheel")
                continue
            site = build(source, revision, wheel, version)
            shutil.copytree(site, folder)
            receipt.write_text(json.dumps(record, indent=2) + "\n")
        if not any((staged / r["version"]).is_dir() for r in records):
            print("No confirmed stable releases")
            return
        if {d.name for d in staged.iterdir() if d.is_dir()} - {r["version"] for r in records}:
            raise ValueError("Missing release records for archived versions")
        source = root / "dev"
        snapshot(dev, source)
        subprocess.run(["uv", "build", "--wheel", "--python", "3.14"], cwd=source, check=True)
        (wheel,) = (source / "dist").glob("*.whl")
        dev_site = build(source, dev, wheel)
        shutil.copytree(dev_site, staged / "dev")
        registry = Path(".github/docs-benchmarks.json")
        changes: list[Path] = []
        if registry.is_file():
            approvals: list[dict[str, str]] = json.loads(registry.read_bytes())
            changes = update_comparisons(
                staged, [a for a in approvals if a["version"] not in awaiting_wheel]
            )
        assemble(staged, output)
        archive.mkdir(parents=True, exist_ok=True)
        for item in staged.iterdir():
            if item.name != "dev" and not (archive / item.name).exists():
                if item.is_dir():
                    shutil.copytree(item, archive / item.name)
                else:
                    shutil.copy2(item, archive / item.name)
        for page in changes:
            for resource in (
                "benchmarks/index.html",
                "search/search_index.json",
                "assets/benchmarks.css",
                "assets/benchmarks.js",
            ):
                item = page.parents[1] / resource
                shutil.copy2(item, archive / item.relative_to(staged))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("dev")
    parser.add_argument("records", type=Path)
    args = parser.parse_args()
    reconcile(args.archive, args.output, args.dev, json.loads(args.records.read_bytes()))
