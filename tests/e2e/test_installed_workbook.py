import subprocess
from pathlib import Path


def test_installed_workbook(installed_python: Path, tmp_path: Path) -> None:
    # Arrange
    modules = sorted(Path(__file__).with_name("installed").glob("*.py"))
    assert modules

    # Act
    result = subprocess.run(
        [str(installed_python), "-I", "-m", "pytest", *map(str, modules)],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
    )

    # Assert
    assert result.returncode == 0, result.stdout + result.stderr
