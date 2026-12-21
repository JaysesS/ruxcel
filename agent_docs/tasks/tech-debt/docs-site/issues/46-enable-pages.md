# 46. Enable GitHub Pages and verify the first public release

Type: task
Status: ready-for-human
Blocked by: excel-engine/42

## What to build

Once the site passes acceptance checks and the package release is confirmed, the owner or a maintainer with access to the repository settings enables publishing through Actions. This is a one-time setup.

## Acceptance criteria

- [ ] Confirm site acceptance, installation of a specific release from production PyPI and a match with the verified wheel. Check the LoadLimits signatures. If the W1 summary is unavailable, keep the methodology page.
- [ ] Select GitHub Actions in the [Pages settings](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site). Verify the project base URL and confirm that only trusted runs can access the deployment environment.
- [ ] The first run publishes the verified release and dev. Check the site root, latest/, the numbered version, dev/, search, static assets, direct links to the API and version switching at the live URLs.
- [ ] Record the public URL, version, revision and verification result. Confirm that subsequent updates require no manual uploads. Test the procedure for restoring a successful build.

## Comments

Access to the Pages settings is required once. The separate issue excel-engine/42 covers package publication. This issue covers only the site. See the [publishing requirements](../spec.md#publishing).
