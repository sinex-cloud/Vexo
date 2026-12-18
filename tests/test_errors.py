"""Errors that tell a person how to fix them."""

from vexo import errors


def test_missing_tool_message_names_the_package():
    e = errors.ToolMissing("grim")
    assert "sudo pacman -S grim" in str(e) and "vexo doctor" in str(e) and isinstance(e, FileNotFoundError)


def test_missing_claude_gives_no_pacman_line():
    assert "pacman" not in str(errors.ToolMissing("claude"))
