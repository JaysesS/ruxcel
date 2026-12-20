"""Run with the isolated target interpreter after installing a wheel or sdist."""

import argparse
import hashlib
import importlib
import json
import sys
import tomllib
from importlib.metadata import version
from pathlib import Path
from zipfile import ZipFile

import ruxcel


def verify(archive: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    expected = tomllib.loads((root / "Cargo.toml").read_text(encoding="utf-8"))["package"][
        "version"
    ]
    if sys.prefix == sys.base_prefix or not sys.flags.isolated:
        raise ValueError("Use python -I from a dedicated virtual environment")
    if version("ruxcel") != expected or ruxcel.__version__ != expected:
        raise ValueError(f"Expected ruxcel {expected}")
    extension = importlib.import_module("ruxcel.ruxcel")
    if not extension.__file__:
        raise ValueError("Missing native extension")
    path = Path(extension.__file__).resolve()
    for module in (path, Path(ruxcel.__file__).resolve()):
        if not module.is_relative_to(Path(sys.prefix).resolve()):
            raise ValueError(f"Unexpected installation path: {module}")
    binary = path.read_bytes()
    if archive.suffix == ".whl":
        with ZipFile(archive) as wheel:
            if wheel.read(f"ruxcel/{path.name}") != binary:
                raise ValueError("Loaded extension differs from wheel")
    print(
        json.dumps(
            {
                "python": sys.version.split()[0],
                "package": expected,
                "artifact": archive.name,
                "artifact_sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
                "module": str(path),
                "module_sha256": hashlib.sha256(binary).hexdigest(),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    verify(parser.parse_args().archive)
