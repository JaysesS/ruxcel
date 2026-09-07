import os
import shutil
import subprocess
from pathlib import Path


def run_typechecker(
    command: list[str],
    source: Path,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command + [str(source)],
        check=False,
        capture_output=True,
        cwd=source.parent,
        env={
            **os.environ,
            "PYTHONPATH": "",
        },
        text=True,
    )


def test_installed_package_has_a_checked_typing_contract(
    installed_python: Path,
    tmp_path: Path,
) -> None:
    sources = Path(__file__).with_name("typecheck")
    valid = tmp_path / "valid.py"
    invalid = tmp_path / "invalid.py"
    shutil.copy(sources / valid.name, valid)
    shutil.copy(sources / invalid.name, invalid)

    commands = (
        ["mypy", "--strict", "--python-executable", str(installed_python)],
        ["pyright", "--pythonpath", str(installed_python)],
    )
    for command in commands:
        valid_result = run_typechecker(command, valid)
        assert valid_result.returncode == 0, valid_result.stdout + valid_result.stderr

        invalid_result = run_typechecker(command, invalid)
        assert invalid_result.returncode != 0, invalid_result.stdout + invalid_result.stderr
