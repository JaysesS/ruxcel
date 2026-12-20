import os
import shutil
import subprocess
import sys
from pathlib import Path


def test_first_build_includes_overloads(tmp_path: Path) -> None:
    # Arrange
    root = Path(__file__).resolve().parents[1]
    for folder in ("docs", "scripts/theme", "examples"):
        shutil.copytree(root / folder, tmp_path / folder)
    for filename in (
        "mkdocs.yml",
        "Cargo.toml",
        "README.md",
        "ruxcel.pyi",
        "scripts/mkdocs_hooks.py",
        "scripts/check_docs_site.py",
    ):
        shutil.copyfile(root / filename, tmp_path / filename)
    env = {**os.environ, "RUXCEL_DOCS_REVISION": "test", "NO_MKDOCS_2_WARNING": "1"}

    # Act
    subprocess.run(
        [sys.executable, "-I", "-m", "mkdocs", "build", "--strict"],
        cwd=tmp_path,
        env=env,
        check=True,
    )

    # Assert
    subprocess.run(
        [sys.executable, "-I", "scripts/check_docs_site.py"], cwd=tmp_path, env=env, check=True
    )
