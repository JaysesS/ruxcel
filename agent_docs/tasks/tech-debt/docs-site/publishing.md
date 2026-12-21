# Preparing the documentation archive

The [Pages workflow](../../../../.github/workflows/pages.yml) builds and publishes
the site on pushes to main or develop and on a schedule. Local checks require
no access to Pages settings, PyPI uploads or new tags.

## Local checks

Run these commands from the repository root on Linux with Python 3.14,
Rust 1.88.0 and uv 0.8.14.

```bash
uv sync --locked --group docs
make test-infra
make docs
make docs-browser
```

The checks in scripts/test_stage_docs.py stub only external sources and,
in the event ordering test, the expensive build. They cover a delayed wheel,
TestPyPI, an incorrect hash or revision, a yanked release, a repeated event,
an older version arriving after a newer one, a separate dev build, failure
and recovery. To check your own prebuilt sites, place a dev/ directory and
X.Y.Z/ directories under target/retained/. Each must contain the contents
of its own site/ directory. Choose an unused output directory for each run.

```bash
uv run --no-sync python scripts/docs_versions.py target/retained target/preview/ruxcel
python3 -m http.server 8766 --bind 127.0.0.1 --directory target/preview
```

Open /ruxcel/, /ruxcel/latest/, /ruxcel/dev/ and a direct link to
api/#ruxcel.Worksheet.write_matrix in each version. Check that switching
versions keeps you on the same method and that search links preserve the
path prefix. A standalone build needs only make docs. Git supplies the
dev label.

## Publishing a version

1. Verify the site against the [acceptance criteria](spec.md#testing-decisions)
   and confirm [installation from production PyPI](../../excel-engine/issues/42-publish-first-release-to-pypi.md).
   Add the release to the [registry](../../../../.github/docs-releases.json)
   on main. Each entry contains version (X.Y.Z), revision (the full Git SHA
   of the accepted commit in the history of main), wheel (the exact filename
   of the verified manylinux x86_64 cp314 wheel) and sha256 (64 hexadecimal
   digits from the build report). Accept entries only after independently
   checking them against the release. Never take the trusted hash from the
   same PyPI response you are verifying.
2. Protect the docs-archive branch against unauthorized writes. Allow only
   the retain job to write to it. Restrict changes to the workflow, registry
   and trusted branches. Follow the [D46 checklist](issues/46-enable-pages.md)
   to verify permissions for the github-pages environment and confirm that
   GitHub Actions is the Pages source.
3. On every push to main or develop and on a schedule, the preparation step
   reads the current branch tips under a shared lock. For a new release, it
   queries only production PyPI. If the package or wheel is missing, it tries
   again on the next run. A conflicting version, hash or source, or an attempt
   to overwrite a confirmed version, stops the build. The first deployment
   receives no artifact until a stable release is available.
4. For each new version, extract the output of git archive for its revision.
   In a separate environment, check the wheel structure, import, extension,
   examples, reference and strict build. Keep stable versions with records
   of their provenance. Build dev from the latest develop revision. The
   version archive selects latest by Python version ordering, regardless of
   event order. To preview, run the following command in a clean checkout
   of main with the full history and a copy of the accepted archive. It reads
   from production PyPI and writes to the specified local directories.

```bash
uv run --no-sync python -m scripts.stage_docs target/retained-releases target/preview/ruxcel \
  "$(git rev-parse origin/develop)" .github/docs-releases.json
```

5. Compare the prepared artifact with the previous one. Check that internal
   files are absent and verify links, search and the version switcher. A
   separate retain job verifies the starting SHA of the archive branch and
   saves the numbered sites with a regular fast-forward update. Only deploy
   receives `pages: write` and `id-token: write`. HTTP checks run after deploy.
   Record the versions, SHAs of both branches, archive SHA, URLs and artifact
   checksums.
6. If a failure occurs before deploy, the live site stays in place. Check
   the log and repeat verification. To roll back, use the last successful
   build from Pages history. If the artifact is unavailable, retrieve its
   recorded main, develop and docs-archive revisions in an isolated checkout.
   Repeat the local build with the previous command, the same develop SHA
   and a separate directory. Verify latest, older versions, the API and
   check results. Deploy the verified tree through the owner's protected
   environment. Never roll back the main branch history or remove releases
   from the archive.

Testing two versions locally cannot verify environment permissions, GitHub
Actions behavior or external access to the pages. D46 covers these separate
acceptance checks.

## W1 publication criteria

For local dev builds, benchmarks/results/site.json identifies two verified
series with their raw data SHA-256 hashes, version, build revision and SHA-256
hashes of the wheel and sources. A different version or changed sources
leave the methodology in place. No figures are entered manually. The build
runs the runner's pair and pilot checks, then calculates medians and ranges
from validated runs. To generate a standalone infographic, run this command
from the root of a checkout matching the version and source hash in
[site.json](../../../../benchmarks/results/site.json).

```bash
PYTHONPATH=benchmarks uv run --no-sync python scripts/site_w1.py --standalone > target/w1.html
```

Pages preparation disables local dev approval. Add an entry to the
[docs-benchmarks.json](../../../../.github/docs-benchmarks.json) array only
after the verified data has been merged into main with explicit permission
to publish it. Each version may have one entry. The `wheel_sha256` and
`revision` fields must match the retained release record. For a verified
pre-release build, also provide `measured_revision` and `measured_wheel_sha256`.
Both revisions must have the same `sources_sha256` hash of build inputs
from the measurement manifests. The page identifies the source of the
measurements separately.

To show verified measurements from an earlier release, add an entry with
the new release's `version`, `revision` and `wheel_sha256` fields and set
`measurements_from` to the measured release number. For example, 0.1.1 uses
`"measurements_from": "0.1.0"`. Both entries are checked against the archive.
The reference must point directly to an earlier entry with measurements.
The caption above the charts and the build details identify the source
of the measurements. The API and examples match the documentation version
the reader is viewing.

A version without an approved summary displays the verification status.
An update changes the Benchmarks page, its styles, script and search entry
for the verified version and its copy in latest if it is the newest version.
Substituting hashes or sources or supplying an unexpected size blocks
preparation. Processing a summary never publishes a new Python package.
