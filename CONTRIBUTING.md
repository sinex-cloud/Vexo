# Contributing

Thanks for helping. Vexo is small on purpose: keep changes minimal and tested.

## Set up

    git clone <your fork> && cd Vexo
    uv sync
    uv run pytest -q

Tests use fakes (fake Claude, fake desktop), so they need no microphone, GPU or Hyprland.
`tests/test_<module>.py` tests `src/vexo/<module>.py`; shared fakes are in `tests/helpers.py`.
Read `docs/architecture.md` first: it says what each module does.
Check style with `uv run ruff check src tests bench`.
Want to add GNOME, KDE, niri or X11? Read `docs/adding-a-compositor.md`.

## Rules
- One change per pull request, with a test that fails without it.
- `uv run pytest -q` must pass.
- No new dependency unless the standard library cannot do it.
- Anything that sends or deletes on the user's behalf must ask first, in code, not only in a prompt.
- Do not log what the user says unless `--record` or debug is on.
- Plain commit messages that say what changed and why.
- `main` is protected: the `tests` checks must pass, history stays linear (rebase or squash, no merge commits), and force pushes are blocked.

## Reporting bugs
Open an issue with your Hyprland version, GPU or CPU, and the output of `vexo --version`.
Never paste recordings or voice data.
