# Ruxcel documentation archive

The Pages workflow stores verified release sites in `archive/<version>/`.
Each `archive/<version>.json` records the release version, source commit,
wheel filename, and SHA-256 checksum.

The `retain` job updates this branch. Edit documentation on `develop`.
Pages serves the newest verified release at `latest/` and builds `dev/`
from `develop`.
