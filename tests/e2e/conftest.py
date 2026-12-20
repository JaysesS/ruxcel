import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def distributions(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    dist_dir = tmp_path_factory.mktemp("dist")
    project_root = Path(__file__).parents[2]
    environment = {"PATH": os.environ["PATH"]}

    subprocess.run(
        ["uv", "build", "--out-dir", str(dist_dir)],
        cwd=project_root,
        check=True,
        env=environment,
    )

    return {
        "wheel": next(dist_dir.glob("*.whl")),
        "sdist": next(dist_dir.glob("*.tar.gz")),
    }


@pytest.fixture(scope="session", params=("sdist", "wheel"))
def installed_python(
    distributions: dict[str, Path],
    request: pytest.FixtureRequest,
    tmp_path_factory: pytest.TempPathFactory,
) -> Path:
    environment = {"PATH": os.environ["PATH"]}
    virtualenv = tmp_path_factory.mktemp(request.param)
    python = virtualenv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

    subprocess.run(
        ["uv", "venv", "--python", sys.executable, str(virtualenv)],
        check=True,
        env=environment,
    )
    distribution = distributions[request.param].as_uri()
    subprocess.run(
        [
            "uv",
            "pip",
            "install",
            "--python",
            str(python),
            f"ruxcel[pandas,polars] @ {distribution}",
            "pytest",
            "numpy",
            "tzdata",
            "pandas-stubs",
            "pyarrow-stubs",
        ],
        check=True,
        env=environment,
    )

    return python
