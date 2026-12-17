import pytest

from vexo.fastlane import Action, match


@pytest.mark.parametrize("text,action", [
    ("workspace three", Action("workspace", "3")),
    ("Workspace 3.", Action("workspace", "3")),
    ("move this to workspace five", Action("move", "5")),
    ("close this", Action("close")),
    ("fullscreen", Action("fullscreen")),
    ("focus left", Action("focus", "l")),
    ("Scroll down.", Action("scroll", "down")),
    ("press control T", Action("press", "ctrl+t")),
    ("press enter", Action("press", "Return")),
    ("Type Hello World.", Action("type", "Hello World.")),
    ("volume up", Action("volume", "5%+")),
    ("pause", Action("pause")),
    ("open browser", Action("open", "browser")),
    ("Open the terminal.", Action("open", "terminal")),
    ("stop", Action("stop")),
    ("stop listening", Action("mute")),
    ("start listening", Action("unmute")),
])
def test_match(text, action):
    assert match(text) == action


@pytest.mark.parametrize("text", [
    "close this tab but keep the window", "reply to Sam", "workspace", "",
    "open the pull request from yesterday", "press the blue button",
])
def test_no_match(text):
    assert match(text) is None


@pytest.mark.parametrize("text", [
    "Go back to workspace one", "switch to workspace 1.", "Go to workspace one, please.",
    "Can you go back to workspace one?",
])
def test_natural_workspace_phrasings(text):
    assert match(text) == Action("workspace", "1")


@pytest.mark.parametrize("text,action", [  # sentences from the first real session
    ("go to workstation 3", Action("workspace", "3")),
    ("Now go back to workstation 1", Action("workspace", "1")),
    ("Okay, go to workstation 2", Action("workspace", "2")),
    ("Yeah, just scroll to the bottom of the page.", Action("press", "End")),
    ("scroll to the top", Action("press", "Home")),
    ("I meant scroll down.", Action("scroll", "down")),
    ("Vexo enter.", Action("press", "Return")),
    ("Now type YouTube", Action("type", "YouTube")),
    ("Open a browser.", Action("open", "browser")),
    ("Okay, close the browser.", None),  # which window that is, is for Claude
])
def test_real_session(text, action):
    assert match(text) == action
