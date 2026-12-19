"""The lock on irreversible actions: only a yes to a question unlocks one, once."""

import pytest
from helpers import DaemonRig

from vexo import safety, tools


@pytest.mark.parametrize("text,yes", [
    ("yes", True), ("Yes, close it", True), ("close it", True), ("Delete that.", True), ("of course", True),
    ("absolutely", True), ("affirmative", True), ("definitely", True), ("yeah", True), ("go ahead", True), ("okay!", True),
    ("no", False), ("no, don't", False), ("maybe later", False), ("yesterday I closed it", False), ("", False)])
def test_what_counts_as_a_yes(text, yes):
    assert safety.is_yes(text) is yes


def test_closing_a_window_needs_no_yes(monkeypatch):
    closed = []
    monkeypatch.setattr(tools.desktop, "close_window", lambda: closed.append(1))
    assert tools.close_window() == "closed" and tools.close_window() == "closed" and closed == [1, 1]


def test_without_a_yes_the_delete_key_is_refused(monkeypatch):
    pressed = []
    monkeypatch.setattr(tools.desktop, "press", pressed.append)
    result = tools.press_keys("Delete")
    assert pressed == [] and str(result[0]).startswith("blocked") and "yes/no question" in str(result[0])


def test_a_yes_unlocks_exactly_one_delete(monkeypatch):
    pressed = []
    monkeypatch.setattr(tools.desktop, "press", pressed.append)
    monkeypatch.setattr(tools, "_then_look", lambda done: [done])
    safety.approve()
    assert tools.press_keys("Delete") == ["pressed"]
    assert str(tools.press_keys("Delete")[0]).startswith("blocked") and pressed == ["Delete"]  # the yes was used up


def test_an_old_yes_has_expired():
    safety.approve(clock=lambda: 1000.0)
    assert safety.consume(clock=lambda: 1000.0 + safety.APPROVAL_SECONDS + 1) is False


def test_a_broken_approval_file_means_no():
    path = safety.approval_file()
    path.parent.mkdir(parents=True)
    path.write_text("{not json")
    assert safety.consume() is False


@pytest.mark.parametrize("keys,risky", [("Delete", True), ("ctrl+shift+Delete", True), ("KP_Delete", True),
                                         ("shift+Delete", True), ("ctrl + Delete", True),
                                         ("ctrl+w", False), ("Alt+F4", False), ("ctrl+shift+w", False), ("ctrl+Q", False),
                                         ("ctrl+t", False), ("Return", False), ("ctrl+l", False), ("ctrl+shift+t", False),
                                         ("shift+Return", False), ("alt+Left", False), ("BackSpace", False)])
def test_only_the_delete_shortcuts_are_locked(keys, risky, monkeypatch):
    pressed = []
    monkeypatch.setattr(tools.desktop, "press", pressed.append)
    monkeypatch.setattr(tools, "_then_look", lambda done: [done])
    result = tools.press_keys(keys)
    assert safety.risky_keys(keys) is risky
    assert (pressed == []) is risky and (str(result[0]).startswith("blocked") is risky)


def test_saying_yes_to_a_question_records_it():
    jobs = []
    r = DaemonRig("Delete the old draft?", handled=False, submit=jobs.append)
    r.hear("Hey Vexo, delete the old draft")
    jobs.pop()()  # the AI asks
    assert not safety.approval_file().exists()
    r.hear("yes")
    assert safety.approval_file().exists()


def test_a_yes_without_a_question_unlocks_nothing():
    r = DaemonRig("ok", handled=False, submit=lambda job: None)
    r.hear("Hey Vexo, yes")
    assert not safety.approval_file().exists()


def test_stop_takes_the_yes_back():
    jobs = []
    r = DaemonRig("Delete it?", handled=False, submit=jobs.append)
    r.hear("Hey Vexo, delete the file")
    jobs.pop()()
    r.hear("yes")
    r.hear("stop")
    assert not safety.approval_file().exists()


def test_a_yes_given_for_one_window_does_not_cover_another():
    safety.approve(window="0xaa")
    assert safety.consume(window="0xbb") is False  # focus moved to another window in the meantime
    assert safety.consume(window="0xaa") is False  # and the yes is gone: it must be asked again


def test_a_yes_for_the_same_window_works_once():
    safety.approve(window="0xaa")
    assert safety.consume(window="0xaa") is True
    assert safety.consume(window="0xaa") is False


def test_a_yes_without_a_known_window_still_works():
    safety.approve(window="")  # hyprctl could not say which window was focused
    assert safety.consume(window="0xbb") is True


def test_delete_refuses_when_the_focus_moved_since_the_yes(monkeypatch):
    pressed = []
    monkeypatch.setattr(tools.desktop, "press", pressed.append)
    monkeypatch.setattr(tools.desktop, "active_address", lambda: "0xbb")
    safety.approve(window="0xaa")
    result = tools.press_keys("Delete")
    assert pressed == [] and str(result[0]).startswith("blocked") and "window" in str(result[0])


@pytest.mark.parametrize("question,unlocks", [
    ("Delete the draft?", True), ("Remove the old photos?", True),
    ("Run `ls -la` in the terminal?", True), ("Execute the command?", True), ("Kill that process?", True),
    ("Close the Files window?", False), ("Quit the browser?", False), ("Shut it down?", False),
    ("Do you like pizza?", False), ("Shall I continue?", False), ("Is this the right page?", False),
    ("Should I open it in a new tab?", False), ("", False),
])
def test_a_yes_unlocks_only_when_the_question_named_the_risky_action(question, unlocks):
    """A yes to "Shall I continue?" must not become permission to delete something a moment later."""
    assert safety.question_unlocks(question) is unlocks


def test_a_yes_to_an_unrelated_question_unlocks_nothing():
    jobs = []
    r = DaemonRig("Do you like pizza?", handled=False, submit=jobs.append)
    r.hear("Hey Vexo, order food")
    jobs.pop()()
    r.hear("yes")
    assert not safety.approval_file().exists()


def test_a_yes_to_a_terminal_question_unlocks_it():
    jobs = []
    r = DaemonRig("Run `ls` in the terminal?", handled=False, submit=jobs.append)
    r.hear("Hey Vexo, list the files")
    jobs.pop()()
    r.hear("yes")
    assert safety.approval_file().exists()


def test_a_yes_to_a_question_that_names_the_window_survives_the_focus_moving():
    # focus follows the mouse: the AI focuses the window it asked about, so it is not the one focused at "yes"
    safety.approve(window="0xaa", question="Close the Files window?")
    assert safety.consume(window="0xbb", about="org.gnome.Nautilus Files") is True


def test_a_yes_does_not_cover_a_window_the_question_never_named():
    safety.approve(window="0xaa", question="Close the Files window?")
    assert safety.consume(window="0xbb", about="brave-browser Inbox - Brave") is False


def test_filler_and_tiny_words_never_make_a_match():
    safety.approve(window="0xaa", question="Close the window? It is on my pc.")
    assert safety.consume(window="0xbb", about="firefox the window of pc") is False


def test_a_question_naming_the_app_lets_its_delete_through(monkeypatch):
    pressed = []
    monkeypatch.setattr(tools.desktop, "press", pressed.append)
    monkeypatch.setattr(tools, "_then_look", lambda done: [done])
    monkeypatch.setattr(tools.desktop, "active_address", lambda: "0xbb")
    monkeypatch.setattr(tools.desktop, "active_text", lambda: "brave-browser Inbox - Brave")
    safety.approve(window="0xaa", question="Delete the draft in Brave, the tab 'Inbox'?")
    assert tools.press_keys("Delete") == ["pressed"] and pressed == ["Delete"]
