"""The README keeps up with the code: a setting nobody documented is a setting nobody finds."""

from pathlib import Path

import pytest

from vexo.config import _DEFAULTS

README = (Path(__file__).parent.parent / "README.md").read_text()


@pytest.mark.parametrize("setting", sorted(_DEFAULTS))
def test_every_setting_is_in_the_readme(setting):
    assert setting in README, f"add `{setting}` to the settings in README.md"
