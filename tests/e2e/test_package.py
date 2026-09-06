import os
import subprocess
import sys
from pathlib import Path


def test_wheel_import_exposes_distribution_version(tmp_path: Path) -> None:
    # Arrange
    project_root = Path(__file__).parents[2]
    dist_dir = tmp_path / "dist"
    virtualenv = tmp_path / "venv"
    environment = {"PATH": os.environ["PATH"]}
    subprocess.run(
        ["uv", "build", "--wheel", "--out-dir", str(dist_dir)],
        cwd=project_root,
        check=True,
        env=environment,
    )
    subprocess.run(
        ["uv", "venv", "--python", sys.executable, str(virtualenv)],
        check=True,
        env=environment,
    )
    python = virtualenv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    wheel = next(dist_dir.glob("*.whl"))
    subprocess.run(
        ["uv", "pip", "install", "--python", str(python), str(wheel)],
        check=True,
        env=environment,
    )

    # Act
    imported = subprocess.run(
        [
            str(python),
            "-I",
            "-c",
            (
                "import ruxcel; from importlib.metadata import version; "
                "assert ruxcel.__version__ == version('ruxcel')"
            ),
        ],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        env=environment,
        text=True,
    )

    # Assert
    assert imported.returncode == 0, imported.stderr
