# 42. Publish the first release to PyPI

Type: task
Status: ready-for-human
Blocked by: 41

## Acceptance criteria

- [ ] The owner confirms the [E41 artifacts](41-prepare-pypi-release.md),
  [Excel acceptance](https://github.com/JaysesS/ruxcel/blob/b10777dd4d07eee1bf7d1063a92d3e37c50a7b06/agent_docs/tasks/excel-engine/issues/46-desktop-excel-acceptance.md#answer),
  access to the PyPI project and the absence of known reproducible violations of the public contract.
- [ ] Confirm that production PyPI received the same ten `ruxcel==0.1.0` files
  that passed verification on TestPyPI. Check the SHA-256 hashes and description.
- [ ] Install the package from production in a clean environment. Check imports,
  the version, extras and XLSX creation, writing and reading.

## Comments

Version 0.1.0 is already in the [release registry](../../../../.github/docs-releases.json).
Compare `git rev-parse 'v0.1.0^{}'` with the SHA in `revision.txt` and the GitHub Release tag.
Do not upload the files again or move the tag.
[Pages acceptance](../../tech-debt/docs-site/issues/46-enable-pages.md) requires installation confirmation.
