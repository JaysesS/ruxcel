import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def main() -> None:
    for example in sorted(EXAMPLES.rglob("*.py")):
        print(f"Running {example.relative_to(EXAMPLES)}", flush=True)
        with TemporaryDirectory() as directory:
            subprocess.run([sys.executable, "-I", example], cwd=directory, check=True)


if __name__ == "__main__":
    main()
