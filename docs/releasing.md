# Releasing

For maintainers. Nothing here runs by itself except the tag workflow.

1. Move the `[Unreleased]` notes in `CHANGELOG.md` under a new version heading and set `version` in `pyproject.toml`.
2. `uv run ruff check src tests bench && uv run pytest -q` must pass, and `vexo doctor` must be clean on a real desktop.
3. Commit, then tag with the same number: `git tag v0.1.0 && git push origin v0.1.0`.
4. The `release` workflow checks the tag matches `pyproject.toml`, runs the tests, builds the wheel and source archive, writes `SHA256SUMS`,
   attaches a build provenance attestation, and creates the GitHub release with generated notes.
5. `install.sh` installs from the main branch. After a release, point it (and the README) at the tag: `git+https://github.com/sinex-cloud/Vexo@v0.1.0`.

Check a download before trusting it: `sha256sum -c SHA256SUMS`, and `gh attestation verify <file> --repo sinex-cloud/Vexo`.

PyPI is not used yet. When it is, use PyPI trusted publishing from this workflow, never a stored token. The README uses relative image paths that
GitHub renders and PyPI does not, so switch them to absolute URLs first.
