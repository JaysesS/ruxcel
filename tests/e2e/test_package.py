from pathlib import Path


def test_build_creates_distributions(distributions: dict[str, Path]) -> None:
    for artifact in distributions.values():
        assert artifact.is_file()
