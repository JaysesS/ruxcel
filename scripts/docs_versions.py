"""Assemble an offline Pages tree from separately verified, retained site directories."""

import argparse
import json
import re
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from packaging.version import Version


def page_map(folder: Path) -> dict[str, list[str]]:
    return {
        page.relative_to(folder).as_posix().removesuffix("index.html"): re.findall(
            r'\bid="([^"]+)"', page.read_text(encoding="utf-8")
        )
        for page in folder.rglob("index.html")
    }


def assemble(archive: Path, output: Path) -> None:
    """Rebuild from the complete archive. A failed build never replaces a live site."""
    folders = {d.name: d for d in archive.iterdir() if d.is_dir()}
    releases = [name for name in folders if name != "dev"]
    for name in releases:
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", name) or str(Version(name)) != name:
            raise ValueError(f"Expected a stable version, received {name}")
    if not releases:
        raise ValueError("A verified stable release is required for latest")
    releases.sort(key=Version, reverse=True)
    latest = releases[0]
    folders = {
        "latest": folders[latest],
        **{name: folders[name] for name in releases},
        "dev": archive / "dev",
    }
    routes: dict[str, dict[str, list[str]]] = {}
    for name, folder in folders.items():
        routes[name] = page_map(folder)
        if "" not in routes[name] or not (folder / "search/search_index.json").is_file():
            raise ValueError(f"Incomplete website: {folder}")
        for item in folder.rglob("*"):
            if item.is_symlink() or item.name in {
                "agent_docs",
                "prototypes",
                "gallery",
                "raw.jsonl",
            }:
                raise ValueError(f"Unexpected website resource: {item}")
    if output.exists():
        raise FileExistsError(f"Use a new staging directory: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "pages"
        for name, folder in folders.items():
            dest = stage / name
            shutil.copytree(folder, dest)
            data = json.dumps({"current": name, "latest": latest, "routes": routes})
            (dest / "versions.json").write_text(data + "\n", encoding="utf-8")
            for page in dest.rglob("index.html"):
                html = page.read_text(encoding="utf-8")
                page.write_text(
                    html.replace('<html lang="en" ', '<html lang="en" data-versions="true" ', 1),
                    encoding="utf-8",
                )
        (stage / "index.html").write_text(
            '<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url=latest/">'
            '<title>Ruxcel</title><a href="latest/">Latest documentation</a>\n',
            encoding="utf-8",
        )
        stage.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    assemble(args.archive, args.output)
