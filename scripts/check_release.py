"""Verify local maturin archives against a supplied Ruxcel source snapshot."""

import argparse
import csv
import re
import tarfile
import tomllib
from base64 import urlsafe_b64encode
from collections import Counter
from email.parser import BytesParser
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from packaging.metadata import Metadata
from packaging.requirements import Requirement
from packaging.tags import Tag
from packaging.utils import parse_wheel_filename


def _check_names(
    names: list[str], expected: set[str], *, changed: list[str] | None = None
) -> None:
    duplicates = sorted(name for name, count in Counter(names).items() if count > 1)
    missing = sorted(expected.difference(names))
    extra = sorted(set(names) - expected)
    if duplicates or missing or extra or changed:
        groups = Counter("/".join(name.split("/")[:2]) for name in extra)
        raise ValueError(
            f"duplicate={duplicates}, missing={missing}, changed={changed or []}, "
            f"unexpected ({len(extra)})={extra if len(extra) <= 10 else dict(groups)}"
        )


def _sdist(path: Path, source: Path, package: str) -> bytes:
    if path.name != f"{package}.tar.gz":
        raise ValueError(f"Expected {package}.tar.gz")
    files = {
        "Cargo.lock",
        "Cargo.toml",
        "pyproject.toml",
        "uv.lock",
        "README.md",
        "LICENSE",
        "py.typed",
        "ruxcel.pyi",
        "src/lib.rs",
        "tests/e2e/test_package.py",
        "PKG-INFO",
    }
    for crate in ("adapters", "application", "domain"):
        files.update((f"src/{crate}/Cargo.toml", f"src/{crate}/Cargo.lock"))
    for pattern in ("src/**/*.rs", "tests/**/*.py"):
        for item in source.glob(pattern):
            relative = item.relative_to(source)
            if "target" not in relative.parts:
                files.add(relative.as_posix())

    expected = {f"{package}/{name}" for name in files}
    changed = []
    info = b""
    with tarfile.open(path, "r:gz") as archive:
        for member in archive:
            if member.name not in expected:
                continue
            if not member.isfile():
                raise ValueError(f"Not a regular file: {member.name}")
            stream = archive.extractfile(member)
            if stream is None:
                raise ValueError(f"Cannot read {member.name}")
            name = member.name.removeprefix(f"{package}/")
            with stream:
                if name == "PKG-INFO":
                    info = stream.read()
                elif stream.read() != (source / name).read_bytes():
                    changed.append(name)
        _check_names(archive.getnames(), expected, changed=changed)
    return info


def _extension(tag: Tag) -> str:
    if tag.abi != tag.interpreter or tag.abi not in {"cp312", "cp313", "cp314"}:
        raise ValueError(f"Unexpected interpreter or ABI: {tag}")
    prefix = f"ruxcel/ruxcel.cpython-{tag.abi[2:]}"
    if re.fullmatch(r"(linux|manylinux[0-9_]+)_x86_64", tag.platform):
        return f"{prefix}-x86_64-linux-gnu.so"
    if re.fullmatch(r"macosx_\d+_\d+_arm64", tag.platform):
        return f"{prefix}-darwin.so"
    if tag.platform == "win_amd64":
        return f"ruxcel/ruxcel.{tag.abi}-win_amd64.pyd"
    raise ValueError(f"Unexpected wheel platform: {tag}")


def _wheel(path: Path, source: Path, package: str) -> bytes:
    name, version, build, tags = parse_wheel_filename(path.name)
    if f"{name}-{version}" != package:
        raise ValueError(f"Expected a wheel for {package}")
    dist = f"{package}.dist-info"
    record = f"{dist}/RECORD"
    copies = {
        f"{dist}/licenses/LICENSE": "LICENSE",
        "ruxcel/__init__.pyi": "ruxcel.pyi",
        "ruxcel/py.typed": "py.typed",
    }
    (extension,) = {_extension(tag) for tag in tags}
    expected = {
        *copies,
        extension,
        "ruxcel/__init__.py",
        record,
        f"{dist}/METADATA",
        f"{dist}/WHEEL",
        f"{dist}/sboms/ruxcel.cyclonedx.json",
    }
    with ZipFile(path) as archive:
        _check_names(archive.namelist(), expected)
        headers = BytesParser().parsebytes(archive.read(f"{dist}/WHEEL"))
        if (
            headers.get("Wheel-Version") != "1.0"
            or headers.get("Root-Is-Purelib") != "false"
            or headers.get_all("Build", [])
            != ([path.name.split("-")[2]] if build else [])
            or sorted(headers.get_all("Tag", [])) != sorted(map(str, tags))
        ):
            raise ValueError("WHEEL headers disagree with the native wheel filename")

        rows = list(csv.reader(archive.read(record).decode().splitlines()))
        _check_names([filename for filename, _, _ in rows], expected)
        for filename, digest, size in rows:
            if filename == record:
                if digest or size:
                    raise ValueError("RECORD must omit its own digest and size")
                continue
            data = archive.read(filename)
            checksum = urlsafe_b64encode(sha256(data).digest()).rstrip(b"=").decode()
            if digest != f"sha256={checksum}" or size != str(len(data)):
                raise ValueError(f"RECORD differs: {filename}")
            if filename in copies and data != (source / copies[filename]).read_bytes():
                raise ValueError(f"Source differs: {filename}")
        return archive.read(f"{dist}/METADATA")


def _metadata(info: bytes, source: Path, package: str) -> None:
    meta = Metadata.from_email(info, validate=True)
    project = tomllib.loads((source / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]
    extras = project["optional-dependencies"]
    requirements = {
        Requirement(f'{requirement}; extra == "{extra}"')
        for extra, dependencies in extras.items()
        for requirement in dependencies
    }
    if (
        meta.metadata_version != "2.4"
        or f"{meta.name}-{meta.version}" != package
        or meta.name != project["name"]
        or meta.summary != project["description"]
        or set(meta.classifiers or []) != set(project["classifiers"])
        or str(meta.requires_python) != project["requires-python"]
        or meta.license_expression != "MIT"
        or meta.license_files != ["LICENSE"]
        or set(meta.provides_extra or []) != set(extras)
        or set(meta.requires_dist or []) != requirements
    ):
        raise ValueError("Package metadata differs from release configuration")
    readme = (source / "README.md").read_text(encoding="utf-8")
    if (meta.description_content_type or "").split(";")[0] != "text/markdown" or (
        meta.description or ""
    ).rstrip("\n") != readme.rstrip("\n"):
        raise ValueError("Description differs from README.md or is not Markdown")


def _check_targets(paths: list[Path]) -> None:
    expected = {
        (interpreter, platform)
        for interpreter in ("cp312", "cp313", "cp314")
        for platform in ("manylinux", "macosx", "win")
    }
    wheels = [path for path in paths if path.suffix == ".whl"]
    actual = []
    for path in wheels:
        _, _, _, tags = parse_wheel_filename(path.name)
        # A wheel can carry several manylinux compatibility tags.
        (target,) = {
            (
                tag.interpreter,
                "manylinux"
                if tag.platform.startswith("manylinux")
                else tag.platform.split("_")[0],
            )
            for tag in tags
        }
        actual.append(target)
    if (
        len(paths) - len(wheels) != 1
        or len(wheels) != len(expected)
        or set(actual) != expected
    ):
        raise ValueError(
            f"Expected one sdist and nine release wheels, missing={sorted(expected - set(actual))}, "
            f"received={sorted(actual)}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source", type=Path, required=True, help="Source snapshot directory"
    )
    parser.add_argument(
        "--release",
        action="store_true",
        help="Require the complete 0.1.0 release matrix",
    )
    parser.add_argument("archives", type=Path, nargs="+")
    args = parser.parse_args()
    cargo = tomllib.loads((args.source / "Cargo.toml").read_text(encoding="utf-8"))
    package = f"ruxcel-{cargo['package']['version']}"
    reference = None
    for path in args.archives:
        check = _wheel if path.suffix == ".whl" else _sdist
        info = check(path, args.source, package)
        if reference is None:
            _metadata(info, args.source, package)
        elif info != reference:
            raise ValueError(f"{path.name}: inconsistent metadata between archives")
        reference = info
        print(f"OK {path.name}")
    if args.release:
        _check_targets(args.archives)


if __name__ == "__main__":
    main()
