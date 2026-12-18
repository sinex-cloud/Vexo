"""Fast commands: what is matched and what goes to Claude."""


import pytest

from vexo import desktop, fastlane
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
    ("Okay, close the browser.", Action("close_app", "browser")),
])
def test_real_session(text, action):
    assert match(text) == action


@pytest.mark.parametrize("said,keys", [
    ("go back", "alt+Left"), ("Go back to the previous page.", "alt+Left"), ("back", "alt+Left"),
    ("go forward", "alt+Right"),
    ("open a new tab", "ctrl+t"), ("new tab", "ctrl+t"),
    ("close this tab", "ctrl+w"), ("close the tab", "ctrl+w"), ("close tab", "ctrl+w"),
    ("next tab", "ctrl+Page_Down"), ("go to the previous tab", "ctrl+Page_Up"),
    ("reload", "F5"), ("refresh the page", "F5"),
])
def test_browser_shortcuts_are_fast_commands(said, keys):
    assert fastlane.match(said) == fastlane.Action("browser", keys)


def test_existing_commands_still_win():
    assert fastlane.match("go back to workspace 1") == fastlane.Action("workspace", "1")
    assert fastlane.match("close this") == fastlane.Action("close")
    assert fastlane.match("open the browser") == fastlane.Action("open", "browser")


@pytest.mark.parametrize("window,pressed", [("chromium", True), ("brave-browser", True), ("com.mitchellh.ghostty", False)])
def test_browser_shortcuts_only_go_to_browsers(window, pressed, monkeypatch):
    sent = []
    monkeypatch.setattr(desktop, "active_class", lambda: window)
    monkeypatch.setattr(desktop, "press", sent.append)
    assert fastlane.execute(fastlane.Action("browser", "ctrl+w")) is pressed
    assert sent == (["ctrl+w"] if pressed else [])


@pytest.mark.parametrize("said", ["Stop, stop.", "Stop it.", "stop now"])
def test_stop_variants(said):
    assert fastlane.match(said) == fastlane.Action("stop")


@pytest.mark.parametrize("said,action", [
    ("close the browser", fastlane.Action("close_app", "browser")),
    ("Close Chromium.", fastlane.Action("close_app", "chromium")),
    ("close that tab", fastlane.Action("browser", "ctrl+w")),
    ("close this", fastlane.Action("close")),
    ("close the tab", fastlane.Action("browser", "ctrl+w")),
])
def test_close_commands(said, action):
    assert fastlane.match(said) == action


def test_unknown_app_goes_to_claude(monkeypatch):
    monkeypatch.setattr(desktop, "close_app", lambda name: False)
    assert fastlane.execute(fastlane.Action("close_app", "it")) is False


@pytest.mark.parametrize("said,action", [
    ("open a new tab and search for child mode", fastlane.Action("search_tab", "child mode")),
    ("New tab and search Kernel Hunter.", fastlane.Action("search_tab", "Kernel Hunter")),
    ("Google Kernel Hunter.", fastlane.Action("search", "Kernel Hunter")),
    ("search for cats", None),  # may mean "search this site": Claude decides
    ("Google", None),
])
def test_web_search(said, action):
    assert fastlane.match(said) == action


@pytest.mark.parametrize("window,done", [("chromium", True), ("com.mitchellh.ghostty", False)])
def test_search_only_in_a_browser(window, done, monkeypatch):
    ran = []
    monkeypatch.setattr(desktop, "active_class", lambda: window)
    monkeypatch.setattr(desktop, "search", lambda text, new_tab=False: ran.append((text, new_tab)))
    assert fastlane.execute(fastlane.Action("search_tab", "cats")) is done
    assert ran == ([("cats", True)] if done else [])


@pytest.mark.parametrize("said,n", [
    ("Go back to our station 2.", "2"), ("go to oxidation 1", "1"), ("our station three", "3"),
    ("switch to walk station 4", "4"),
])
def test_misheard_workspace_before_a_number(said, n):
    assert fastlane.match(said) == fastlane.Action("workspace", n)


@pytest.mark.parametrize("said", ["go to page 3", "go to chapter 2", "oxidation 1", "volume 5", "go to vocation"])
def test_other_things_with_a_number_are_not_workspaces(said):
    assert fastlane.match(said) is None


@pytest.mark.parametrize("said,action", [
    ("close this browser", fastlane.Action("close_app", "browser")),
    ("Now close the entire browser", fastlane.Action("close_app", "browser")),
    ("close that whole browser", fastlane.Action("close_app", "browser")),
    ("close the tab as well", fastlane.Action("browser", "ctrl+w")),
    ("go back to workstation 2 please", fastlane.Action("workspace", "2")),
    ("go back to workstation 2 too", fastlane.Action("workspace", "2")),
])
def test_more_ways_to_say_the_same(said, action):
    assert fastlane.match(said) == action


def test_again_and_now_at_the_end_are_ignored():
    assert fastlane.match("open the browser again") == fastlane.Action("open", "browser")
    assert fastlane.match("scroll down again") == fastlane.Action("scroll", "down")


def test_workspace_zero_is_not_a_workspace():
    assert fastlane.match("workspace 0") is None
    assert fastlane.match("move this to workspace 0") is None
    assert fastlane.match("workspace 10") == fastlane.Action("workspace", "10")
