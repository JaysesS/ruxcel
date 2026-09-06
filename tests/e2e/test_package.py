import os
import subprocess
import sys
from pathlib import Path


def test_build_creates_distributions_and_they_import(tmp_path: Path) -> None:
    # Arrange
    project_root = Path(__file__).parents[2]
    dist_dir = tmp_path / "dist"
    environment = {"PATH": os.environ["PATH"]}

    # Act
    subprocess.run(
        ["uv", "build", "--out-dir", str(dist_dir)],
        cwd=project_root,
        check=True,
        env=environment,
    )
    distributions = (
        ("wheel", next(dist_dir.glob("*.whl"))),
        ("sdist", next(dist_dir.glob("*.tar.gz"))),
    )
    imported_distributions = []
    for distribution, artifact in distributions:
        virtualenv = tmp_path / distribution
        subprocess.run(
            ["uv", "venv", "--python", sys.executable, str(virtualenv)],
            check=True,
            env=environment,
        )
        python = virtualenv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        subprocess.run(
            ["uv", "pip", "install", "--python", str(python), str(artifact)],
            check=True,
            env=environment,
        )

        imported_distributions.append(
            (
                artifact,
                subprocess.run(
                    [
                        str(python),
                        "-I",
                        "-c",
                        (
                            "import ruxcel; from importlib.metadata import version; "
                            "assert ruxcel.__version__ == version('ruxcel'); "
                            "assert type(ruxcel.Workbook.new()) is ruxcel.Workbook"
                        ),
                    ],
                    cwd=tmp_path,
                    check=False,
                    capture_output=True,
                    env=environment,
                    text=True,
                ),
            )
        )

    # Assert
    for artifact, imported in imported_distributions:
        assert artifact.is_file()
        assert imported.returncode == 0, imported.stderr
