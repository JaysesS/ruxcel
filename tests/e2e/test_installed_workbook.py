import os
import subprocess
import sys
from pathlib import Path


def test_installed_workbook(installed_python: Path) -> None:
    site_packages = subprocess.run(
        [
            str(installed_python),
            "-c",
            "import sysconfig; print(sysconfig.get_paths()['purelib'])",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/e2e/installed/workbook.py"],
        cwd=Path(__file__).parents[2],
        env={**os.environ, "PYTHONPATH": site_packages},
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stdout + result.stderr
