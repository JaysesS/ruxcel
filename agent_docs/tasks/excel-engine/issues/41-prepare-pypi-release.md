# 41. Prepare the Ruxcel release artifacts and verify them on TestPyPI

Type: task
Status: ready-for-human
Blocked by: none

## Acceptance criteria

- [ ] Check the availability of the name `ruxcel` and version `0.1.0`. Verify
  [README rendering](../../readme/spec.md#testing-decisions) before the final build.
- [ ] From a single clean revision, build one sdist and nine wheels for CPython
  3.12, 3.13 and 3.14 on Linux x86_64 (manylinux), Windows x86_64 and macOS arm64.
  Check the version against Cargo, package metadata and `ruxcel.__version__`.
- [ ] Install the wheel and sdist separately on each combination. Check imports
  outside the source tree, typing, E2E tests and examples. Record the SHA-256,
  revision, platform details and results for each file.
- [ ] Verify the complete set with `scripts/check_release.py --source . --release`
  and `twine check --strict`. The sdist must include source code, build files,
  the README, MIT license, typing files and tests. Exclude internal docs and benchmarks.
- [ ] The owner uploads the approved files to TestPyPI, verifies the hashes and
  description, then repeats the installation and Quickstart in a clean environment.

## Comments

The [manual Actions build](../../../../.github/workflows/release.yml) saves
`dist/`, `revision.txt` and `release.sha256`. Verify the revision SHA and run
`sha256sum -c release.sha256` from the root of the extracted artifact.
See [build and installation checks](../../../../.github/CONTRIBUTING.md#local-installation-and-release-builds).

The SHA-256 hashes of all nine wheels and the sdist for 0.1.0 on
[TestPyPI](https://test.pypi.org/project/ruxcel/0.1.0/) have already been checked
against `release.sha256`. Before closing, verify the version and revision `0798f2c`
against the [Release workflow run](https://github.com/JaysesS/ruxcel/actions/runs/50677036808).
