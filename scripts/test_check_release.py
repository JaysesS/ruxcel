from pathlib import Path

import pytest

from scripts.check_release import check_targets


def test_release_matrix_counts_manylinux_aliases_once() -> None:
    # Arrange
    wheels = [
        Path(f"ruxcel-0.1.0-cp{py}-cp{py}-{tag}.whl")
        for py in (312, 313, 314)
        for tag in (
            "manylinux_2_17_x86_64.manylinux2014_x86_64",
            "win_amd64",
            "macosx_11_0_arm64",
        )
    ]
    sdist = Path("ruxcel-0.1.0.tar.gz")

    # Act
    check_targets([sdist, *wheels])

    # Assert
    for target in ("manylinux_2_17_x86_64.win_amd64", "linux_x86_64", "win_amd64"):
        replacement = Path(f"ruxcel-0.1.0-cp312-cp312-{target}.whl")
        with pytest.raises(ValueError, match=r"too many values to unpack|Expected one sdist"):
            check_targets([sdist, replacement, *wheels[1:]])
