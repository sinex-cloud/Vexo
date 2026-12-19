"""Desktop calls that do not depend on the compositor."""

import subprocess

import pytest

from vexo import desktop, errors, process
from vexo.apps import App
from vexo.compositor import hyprland


@pytest.fixture
def calls(monkeypatch):
    log = []
    monkeypatch.setattr(hyprland, "_syntax", "lua")
    monkeypatch.setattr(process, "run", lambda argv, **kw: log.append(argv) or "ok")
    return log


def test_workspace_uses_lua_dispatcher(calls):
    desktop.focus_workspace(3)
    assert calls == [["hyprctl", "dispatch", 'hl.dsp.focus({ workspace = "3" })']]


def test_click_offsets_by_monitor_then_clicks(calls, monkeypatch):
    monkeypatch.setattr(hyprland, "monitor", lambda: {"name": "X", "x": 100, "y": 0})
    desktop.click(10, 20)
    assert calls == [
        ["hyprctl", "dispatch", "hl.dsp.cursor.move({ x = 110, y = 20 })"],
        ["ydotool", "click", "0xC0"],
    ]


def test_press_holds_modifiers(calls):
    desktop.press("ctrl+shift+t")
    assert calls == [["wtype", "-M", "ctrl", "-M", "shift", "-k", "t", "-m", "shift", "-m", "ctrl"]]


def test_window_address_cannot_inject_lua(calls):
    with pytest.raises(ValueError):
        desktop.focus_window('0x1" }) os.execute("x')
    assert calls == []


def test_open_app_focuses_when_already_open(monkeypatch):
    focused, launched = [], []
    monkeypatch.setattr(desktop, "list_apps", lambda: [App("Brave", "brave-browser.desktop")])
    monkeypatch.setattr(desktop, "windows", lambda: [{"class": "brave-browser", "address": "0xab"}])
    monkeypatch.setattr(desktop, "focus_window", focused.append)
    monkeypatch.setattr(desktop, "launch_app", launched.append)
    assert desktop.open_app("brave") and focused == ["0xab"] and launched == []
    assert not desktop.open_app("notes for sam")


def test_default_browser_falls_back_to_xdg_settings(monkeypatch):
    calls = []

    def run(argv, **kw):
        calls.append(argv[0])
        if argv[0] == "omarchy-cmd-default-browser":
            raise errors.ToolMissing(argv[0])
        return "firefox.desktop\n"
    monkeypatch.setattr(desktop, "_run", run)
    app = desktop._default_app("browser", [desktop.App("Firefox", "firefox.desktop")])
    assert app.desktop_id == "firefox.desktop" and calls == ["omarchy-cmd-default-browser", "xdg-settings"]


def test_default_browser_unknown_everywhere_is_none(monkeypatch):
    def run(argv, **kw):
        raise errors.ToolMissing(argv[0])
    monkeypatch.setattr(desktop, "_run", run)
    assert desktop._default_app("browser", []) is None


def test_desktop_run_turns_a_missing_tool_into_toolmissing(monkeypatch):
    def boom(*a, **k):
        raise FileNotFoundError(2, "no such file")
    monkeypatch.setattr(desktop.subprocess, "run", boom)
    with pytest.raises(errors.ToolMissing):
        process.run(["grim", "-"])


def test_questions_stay_visible_for_the_whole_window(monkeypatch):
    calls = []
    monkeypatch.setattr(desktop, "_run", lambda argv, **kw: calls.append(argv))
    desktop.notify("Send it?")
    assert calls[0][calls[0].index("-t") + 1] == str(int(desktop.settings["ask_window"] * 1000))


def test_notification_failure_is_harmless(monkeypatch):
    def fail(argv, **kw):
        raise subprocess.TimeoutExpired(argv, 15)

    monkeypatch.setattr(desktop, "_run", fail)
    desktop.notify("hi")


def test_close_app_closes_the_most_recent_window_of_that_app(monkeypatch):
    done = []
    monkeypatch.setattr(desktop, "list_apps", lambda: [App("Chromium", "chromium.desktop")])
    monkeypatch.setattr(desktop, "windows", lambda: [
        {"class": "chromium", "address": "0xaa", "focusHistoryID": 3},
        {"class": "chromium", "address": "0xbb", "focusHistoryID": 1},
        {"class": "ghostty", "address": "0xcc", "focusHistoryID": 0},
    ])
    monkeypatch.setattr(desktop, "focus_window", lambda a: done.append(("focus", a)))
    monkeypatch.setattr(desktop, "close_window", lambda: done.append("close"))
    assert desktop.close_app("chromium") is True
    assert done == [("focus", "0xbb"), "close"]


def test_close_app_that_is_not_open_is_not_handled(monkeypatch):
    monkeypatch.setattr(desktop, "list_apps", lambda: [App("Chromium", "chromium.desktop")])
    monkeypatch.setattr(desktop, "windows", lambda: [])
    monkeypatch.setattr(desktop, "close_window", lambda: pytest.fail("closed something"))
    assert desktop.close_app("chromium") is False


def test_search_types_into_the_address_bar(monkeypatch):
    calls = []
    monkeypatch.setattr(desktop, "press", lambda k: calls.append(("press", k)))
    monkeypatch.setattr(desktop, "type_text", lambda t: calls.append(("type", t)))
    monkeypatch.setattr(desktop.time, "sleep", lambda s: None)
    desktop.search("child mode", new_tab=True)
    desktop.search("cats")
    assert calls == [("press", "ctrl+t"), ("type", "child mode"), ("press", "Return"),
                     ("press", "ctrl+l"), ("type", "cats"), ("press", "Return")]


def test_popups_carry_the_logo(monkeypatch):
    calls = []
    monkeypatch.setattr(desktop, "_run", lambda argv, **kw: calls.append(argv))
    desktop.notify("hi")
    icon = calls[0][calls[0].index("-i") + 1]
    assert icon.endswith("vexo.svg") and desktop.ICON.exists()


def test_in_terminal_is_false_when_the_compositor_cannot_answer(monkeypatch):
    def broken():
        raise RuntimeError("no compositor")

    monkeypatch.setattr(desktop.compositor, "current", broken)
    assert desktop.in_terminal() is False


@pytest.mark.parametrize("said,kind", [("file manager", "files"), ("File Explorer", "files"), ("web browser", "browser"),
                                       ("command line", "terminal"), ("files", "files")])
def test_other_names_for_a_kind_of_app_find_the_default_app(monkeypatch, said, kind):
    asked = []
    monkeypatch.setattr(desktop, "list_apps", lambda: [])
    monkeypatch.setattr(desktop, "_default_app", lambda k, apps: asked.append(k) or desktop.App(k, k + ".desktop"))
    assert desktop._find_app(said).name == kind
    assert asked == [kind]


def _rig(monkeypatch, wins, default_browser_id="chromium.desktop"):
    """A desktop with these windows; the default browser is Chromium."""
    done = []
    monkeypatch.setattr(desktop, "list_apps", lambda: [App("Chromium", "chromium.desktop"), App("Spotify", "spotify.desktop")])
    monkeypatch.setattr(desktop, "_default_app", lambda kind, apps: App("Chromium", default_browser_id))
    monkeypatch.setattr(desktop, "windows", lambda: wins)
    monkeypatch.setattr(desktop, "focus_window", lambda a: done.append(("focus", a)))
    monkeypatch.setattr(desktop, "close_window", lambda: done.append("close"))
    return done


def test_close_the_browser_finds_a_web_app_window_the_app_list_does_not_know(monkeypatch):
    # the AI opened a site as an app window: its class is not the browser's desktop id
    done = _rig(monkeypatch, [{"class": "chrome-youtube.com__-Default", "address": "0xaa", "focusHistoryID": 0}])
    assert desktop.close_app("browser") is True and done == [("focus", "0xaa"), "close"]


def test_close_the_browser_closes_the_most_recent_of_several(monkeypatch):
    done = _rig(monkeypatch, [{"class": "brave-browser", "address": "0xaa", "focusHistoryID": 4},
                              {"class": "firefox", "address": "0xbb", "focusHistoryID": 2},
                              {"class": "ghostty", "address": "0xcc", "focusHistoryID": 0}])
    assert desktop.close_app("browser") is True and done == [("focus", "0xbb"), "close"]


def test_close_an_app_by_a_name_found_only_in_the_window_class(monkeypatch):
    done = _rig(monkeypatch, [{"class": "com.anthropic.Claude", "address": "0xaa", "focusHistoryID": 0}])
    assert desktop.close_app("claude") is True and done == [("focus", "0xaa"), "close"]


def test_a_title_alone_never_closes_a_window(monkeypatch):
    # "close google docs" must not close a whole browser window because one tab has that title
    done = _rig(monkeypatch, [{"class": "brave-browser", "title": "Google Docs - Brave", "address": "0xaa", "focusHistoryID": 0}])
    assert desktop.close_app("google docs") is False and done == []


def test_a_short_name_matches_no_window_class(monkeypatch):
    done = _rig(monkeypatch, [{"class": "org.gnome.Nautilus", "address": "0xaa", "focusHistoryID": 0}])
    assert desktop.close_app("it") is False and desktop.close_app("go") is False and done == []


def test_switch_to_the_browser_also_finds_a_web_app_window(monkeypatch):
    done = _rig(monkeypatch, [{"class": "chrome-youtube.com__-Default", "address": "0xaa", "focusHistoryID": 2}])
    assert desktop.switch_to_app("browser") is True and done == [("focus", "0xaa")]


def test_open_the_browser_focuses_a_web_app_window_instead_of_launching_another(monkeypatch):
    done = _rig(monkeypatch, [{"class": "chrome-youtube.com__-Default", "address": "0xaa", "focusHistoryID": 2}])
    monkeypatch.setattr(desktop, "launch_app", lambda app: done.append("LAUNCHED"))
    assert desktop.open_app("browser") is True and done == [("focus", "0xaa")]


def test_typed_text_cannot_become_an_option(calls):
    """What you said goes after "--", so text like "-M ctrl" is typed, never taken as a wtype option."""
    desktop.type_text("-M ctrl --help")
    assert calls == [["wtype", "--", "-M ctrl --help"]]


def test_a_double_click_repeats_and_a_right_click_uses_its_own_button(calls, monkeypatch):
    monkeypatch.setattr(hyprland, "monitor", lambda: {"name": "X", "x": 0, "y": 0})
    desktop.click(1, 2, "right", 2)
    assert calls[-1] == ["ydotool", "click", "--repeat", "2", "0xC1"]


def test_scroll_sends_wheel_steps_in_the_right_direction(calls):
    desktop.scroll("down", 3)
    desktop.scroll("left", 2)
    assert calls == [["ydotool", "mousemove", "--wheel", "-x", "0", "-y", "-3"],
                     ["ydotool", "mousemove", "--wheel", "-x", "-2", "-y", "0"]]


def test_scrolling_a_window_first_moves_the_pointer_to_its_middle(calls, monkeypatch):
    monkeypatch.setattr(hyprland, "active", lambda: {"at": [100, 200], "size": [400, 300]})
    desktop.scroll_window("up", 1)
    assert calls[0] == ["hyprctl", "dispatch", "hl.dsp.cursor.move({ x = 300, y = 350 })"]
    assert calls[-1][:3] == ["ydotool", "mousemove", "--wheel"]


def test_volume_never_goes_above_100_percent_and_mute_toggles(calls):
    desktop.volume("5%+")
    desktop.volume("toggle")
    assert calls == [["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", "5%+"],
                     ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"]]


def test_brightness_has_a_floor_so_the_screen_never_goes_black(calls):
    desktop.brightness("10%-")
    assert calls == [["brightnessctl", "--min-value=1", "set", "10%-"]]


def test_a_popup_puts_the_message_after_the_double_dash(calls):
    desktop.notify("-t 1 hello")
    argv = calls[-1]
    assert argv[0] == "notify-send" and argv[-3:] == ["--", "Vexo", "-t 1 hello"]


def test_a_failed_popup_is_logged_and_never_raised(monkeypatch):
    def broken(argv, **kw):
        raise OSError("no notify-send")

    monkeypatch.setattr(process, "run", broken)
    desktop.notify("hello")


def test_a_question_popup_stays_as_long_as_it_can_be_answered(calls):
    from vexo.config import settings

    desktop.notify("Close it?")
    assert calls[-1][calls[-1].index("-t") + 1] == str(int(settings["ask_window"] * 1000))


def test_the_screenshot_is_one_jpeg_of_the_focused_monitor(calls, monkeypatch):
    monkeypatch.setattr(hyprland, "monitor", lambda: {"name": "eDP-2", "x": 0, "y": 0})
    desktop.screenshot()
    assert calls == [["grim", "-s", "1", "-o", "eDP-2", "-t", "jpeg", "-q", "70", "-"]]


def test_look_lists_the_focused_window_first_with_its_address(monkeypatch):
    monkeypatch.setattr(desktop, "screenshot", lambda: b"jpeg")
    monkeypatch.setattr(desktop, "windows", lambda: [
        {"class": "b", "title": "Back", "address": "0x2", "workspace": {"id": 2}, "focusHistoryID": 1},
        {"class": "a", "title": "Front", "address": "0x1", "workspace": {"id": 1}, "focusHistoryID": 0},
    ])
    image, text = desktop.look()
    first, second = text.splitlines()
    assert image == b"jpeg" and "[focused]" in first and "0x1" in first and "0x2" in second


def test_look_with_no_windows_says_so(monkeypatch):
    monkeypatch.setattr(desktop, "screenshot", lambda: b"")
    monkeypatch.setattr(desktop, "windows", lambda: [])
    assert desktop.look() == (b"", "(no windows)")
