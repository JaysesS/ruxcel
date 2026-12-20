# Developing Ruxcel

Run commands from the repository root. CI uses CPython 3.14, Rust 1.88.0,
Node 24 (Pyright) and uv 0.8.14. Python 3.12 is the minimum. The extension
runs in the Python process without an external service.

## Setup and checks

```sh
rustup component add rustfmt clippy
uv sync --locked --group docs
uv run --no-sync pre-commit install
uv run --no-sync pre-commit validate-config
uv run --no-sync pre-commit run --all-files --show-diff-on-failure
make lint
make test
make test-infra
make docs
make docs-browser  # Requires Chrome and Node 24
uv run --no-sync mkdocs serve
```

[The Makefile](../Makefile) runs Rust unit tests for the root extension, domain,
application and adapters, then the Python package tests against isolated wheel
and sdist installs. The commit hook checks Ruff, formatting, strict mypy and
the affected Rust crates. To check a single crate, use
`make lint-rust MANIFEST=src/adapters/Cargo.toml`.

The push hook and `make lint` check all four manifests and lockfiles, strict
Pyright and `make lint-api`. The latter reinstalls Ruxcel, compares the
installed stub with [ruxcel.pyi](../ruxcel.pyi), runs mypy.stubtest outside
the checkout stub directory, checks defaults and checks both type analyzers
against valid and invalid calls. The allowlist only covers the inner maturin
module. Public exports are checked through the package.

After Rust changes, run `uv sync --locked --group docs --reinstall-package ruxcel`.
The docs build checks docstrings, runs the [examples](../examples/) with the
installed extension in temporary directories and builds the site in strict mode.
See [pyproject.toml](../pyproject.toml) for dependency groups and extras.

## Local installation and release builds

```sh
uv build
uv venv target/install
uv pip install --python target/install/bin/python dist/ruxcel-*.whl
target/install/bin/python -I -c "import ruxcel; print(ruxcel.__version__)"
```

Use a fresh output directory with one compatible wheel for this example.
On Windows use `Scripts/python.exe`. Build from a clean Git snapshot.
Build separate wheels for CPython 3.12, 3.13 and 3.14 on each platform.

| Host | Platform tag |
| --- | --- |
| Linux x86_64 | manylinux_*_x86_64 |
| Windows x86_64 | win_amd64 |
| macOS arm64 | macosx_*_arm64 |

For example, on Linux with CPython 3.14 run

```sh
uv tool run --from 'maturin>=1.9.4,<2' maturin build --locked --release \
  --interpreter python3.14 --compatibility pypi --auditwheel check --out dist/linux
uv run --no-sync python scripts/check_release.py --source . dist/linux/*.whl dist/*.tar.gz
```

Use the target interpreter and platform for each build. Omit Linux-specific
compatibility flags on Windows and macOS. A native `--compatibility linux`
wheel is for local testing. The build tag is independent of the version.
To add a build number on a separate copy, use
`uv tool run --from wheel wheel tags --build 20261220 path/to/package.whl`.
This updates WHEEL metadata. Keep one chosen wheel per target and one
sdist, then pass the complete set to `scripts/check_release.py --source . --release`.
The [MIT license](../LICENSE) and typing files must match the source snapshot.

## Test a native distribution

Use a clean checkout of the candidate. Run this Python snippet on the native
host with each target interpreter (3.12, 3.13 and 3.14). Pass a matching wheel
and the same source archive as arguments. Run from the repository root.
Install uv, the Rust toolchain and native build tools first. The check creates
a new virtual environment per input and prints the loaded extension path
and SHA-256. Keep the output with the artifact hashes and platform details.

```python
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path.cwd()
print(platform.platform(), platform.machine(), sys.version)
artifacts = [Path(name).resolve(strict=True) for name in sys.argv[1:]]
assert len(artifacts) == 2 and {p.suffix for p in artifacts} == {".whl", ".gz"}
tests = sorted((root / "tests/e2e/installed").glob("*.py"))
assert tests
for file in artifacts:
    with tempfile.TemporaryDirectory() as work:
        env = Path(work) / "venv"
        python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        subprocess.run(["uv", "venv", "--python", sys.executable, env], check=True)
        subprocess.run([
            "uv", "pip", "install", "--python", python,
            f"ruxcel[arrow,pandas,polars] @ {file.as_uri()}", "pytest", "numpy", "tzdata",
        ], check=True)
        subprocess.run(["uv", "pip", "check", "--python", python], check=True)
        for command in (
            [root / "scripts/verify_installation.py", file],
            ["-m", "pytest", "-q", *tests],
            [root / "scripts/run_docs_examples.py"],
        ):
            subprocess.run([python, "-I", *command], cwd=work, check=True)
```

## Editor

Select the .venv interpreter, Ruff, Pylance and rust-analyzer. Enable
`editor.formatOnSave` with `charliermarsh.ruff` and `rust-lang.rust-analyzer`,
and set `ruff.lint.run` to `onType`. Add Cargo.toml and the manifests under
src/domain, src/application and src/adapters to `rust-analyzer.linkedProjects`.
Set `rust-analyzer.check.command` to `clippy`, `check.allTargets` to true and
`check.extraArgs` to `["--locked", "--", "-D", "warnings"]` under rust-analyzer.
Exclude target, .venv, site, dist and _docs_stubs from background analysis.
Keep local editor settings out of Git.
