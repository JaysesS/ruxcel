import ast
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


def _error_locations(checker: str, output: str) -> set[tuple[str, int]]:
    if checker == "mypy":
        diagnostics = (json.loads(line) for line in output.splitlines())
        return {
            (Path(item["file"]).name, item["line"])
            for item in diagnostics
            if item["severity"] == "error"
        }

    return {
        (Path(item["file"]).name, item["range"]["start"]["line"] + 1)
        for item in json.loads(output)["generalDiagnostics"]
        if item["severity"] == "error"
    }


@pytest.mark.parametrize("checker", ["mypy", "pyright"])
def test_installed_package_has_a_checked_typing_contract(
    installed_python: Path,
    tmp_path: Path,
    checker: str,
) -> None:
    _check_typing(installed_python, tmp_path, checker)


@pytest.mark.parametrize("checker", ["mypy", "pyright"])
def test_local_typing(tmp_path: Path, checker: str) -> None:
    _check_typing(Path(sys.executable), tmp_path, checker)


def _check_typing(installed_python: Path, tmp_path: Path, checker: str) -> None:
    # Arrange
    sources = Path(__file__).with_name("typecheck")
    valid = tmp_path / "valid.py"
    invalid = tmp_path / "invalid.py"
    shutil.copy(sources / valid.name, valid)
    shutil.copy(sources / invalid.name, invalid)
    # Each standalone call in invalid.py must produce its own diagnostic.
    expected = {
        (invalid.name, node.lineno)
        for node in ast.parse(invalid.read_text(encoding="utf-8")).body
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
    }
    if checker == "mypy":
        options = ["--strict", "--output=json", "--python-executable", str(installed_python)]
    else:
        (tmp_path / "pyrightconfig.json").write_text(
            json.dumps({"typeCheckingMode": "strict", "pythonVersion": "3.12"}),
            encoding="utf-8",
        )
        options = ["--outputjson", "--pythonpath", str(installed_python)]

    # Act
    result = subprocess.run(
        [checker, *options, valid.name, invalid.name],
        check=False,
        capture_output=True,
        cwd=tmp_path,
        env={"PATH": os.environ["PATH"]},
        text=True,
    )

    # Assert
    assert result.returncode == 1, result.stdout + result.stderr
    assert expected
    assert _error_locations(checker, result.stdout) == expected
