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


@pytest.mark.parametrize("window,typed", [("chromium", True), ("com.mitchellh.ghostty", False)])
def test_search_types_in_a_browser_and_opens_the_results_elsewhere(window, typed, monkeypatch):
    ran, started = [], []
    monkeypatch.setattr(desktop, "active_class", lambda: window)
    monkeypatch.setattr(desktop, "search", lambda text, new_tab=False: ran.append((text, new_tab)))
    monkeypatch.setattr(fastlane.process, "start", started.append)
    assert fastlane.execute(fastlane.Action("search_tab", "cats")) is True
    assert ran == ([("cats", True)] if typed else [])
    assert started == ([] if typed else [["xdg-open", "https://www.google.com/search?q=cats"]])


@pytest.mark.parametrize("said,n", [
    ("Go back to our station 2.", "2"), ("go to oxidation 1", "1"), ("our station three", "3"),
    ("switch to walk station 4", "4"),
])
def test_misheard_workspace_before_a_number(said, n):
    assert fastlane.match(said) == fastlane.Action("workspace", n)


@pytest.mark.parametrize("said", ["go to page 3", "go to chapter 2", "oxidation 1"])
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


@pytest.mark.parametrize("said,action", [
    ("next track", Action("media", "next")), ("next song", Action("media", "next")), ("skip", Action("media", "next")),
    ("skip this song", Action("media", "next")), ("previous track", Action("media", "previous")),
    ("previous song", Action("media", "previous")), ("last song", Action("media", "previous")),
    ("copy", Action("clip", "copy")), ("copy that", Action("clip", "copy")), ("paste", Action("clip", "paste")),
    ("paste it", Action("clip", "paste")), ("cut that", Action("clip", "cut")), ("undo", Action("clip", "undo")),
    ("undo that", Action("clip", "undo")), ("redo", Action("clip", "redo")), ("select all", Action("clip", "select_all")),
    ("brightness up", Action("brightness", "10%+")), ("brightness down", Action("brightness", "10%-")),
    ("turn the brightness down", Action("brightness", "10%-")),
])
def test_media_clipboard_and_brightness_commands(said, action):
    assert fastlane.match(said) == action


@pytest.mark.parametrize("said", ["skip the intro and open the browser", "copy the file to my desktop", "paste it into the chat",
                                  "undo everything I did yesterday", "brightness of the screenshot"])
def test_longer_sentences_with_the_same_words_go_to_the_ai(said):
    assert fastlane.match(said) is None


@pytest.mark.parametrize("kind,keys", [("copy", "ctrl+c"), ("paste", "ctrl+v"), ("cut", "ctrl+x"), ("undo", "ctrl+z"),
                                       ("redo", "ctrl+shift+z"), ("select_all", "ctrl+a")])
def test_clipboard_keys_in_a_normal_window(kind, keys, monkeypatch):
    sent = []
    monkeypatch.setattr(desktop, "in_terminal", lambda: False)
    monkeypatch.setattr(desktop, "press", sent.append)
    assert fastlane.execute(Action("clip", kind)) is True
    assert sent == [keys]


def test_a_terminal_gets_its_own_copy_and_paste_and_nothing_that_could_stop_a_program(monkeypatch):
    sent = []
    monkeypatch.setattr(desktop, "in_terminal", lambda: True)
    monkeypatch.setattr(desktop, "press", sent.append)
    assert fastlane.execute(Action("clip", "copy")) is True
    assert fastlane.execute(Action("clip", "paste")) is True
    for kind in ("cut", "undo", "redo", "select_all"):  # ctrl+z would suspend the running program
        assert fastlane.execute(Action("clip", kind)) is False
    assert sent == ["ctrl+shift+c", "ctrl+shift+v"]


def test_media_keys(monkeypatch):
    sent = []
    monkeypatch.setattr(desktop, "press", sent.append)
    fastlane.execute(Action("media", "next"))
    fastlane.execute(Action("media", "previous"))
    assert sent == ["XF86AudioNext", "XF86AudioPrev"]


def test_brightness_never_goes_to_black(monkeypatch):
    ran = []
    monkeypatch.setattr(desktop, "_run", ran.append)
    fastlane.execute(Action("brightness", "10%-"))
    assert ran == [["brightnessctl", "--min-value=1", "set", "10%-"]]


@pytest.fixture
def my_commands(monkeypatch):
    mine = {"lock the screen": ["loginctl", "lock-session"], "open the browser": ["my-browser"]}
    monkeypatch.setattr(fastlane, "_CUSTOM", mine)
    return mine


@pytest.mark.parametrize("said", ["lock the screen", "Hey Vexo, please lock the screen.", "Lock the screen!"])
def test_your_own_command_is_matched_like_any_other(my_commands, said):
    assert fastlane.match(said) == Action("custom", "lock the screen")


def test_your_command_wins_over_a_built_in_with_the_same_words(my_commands):
    assert fastlane.match("open the browser") == Action("custom", "open the browser")


def test_a_longer_sentence_is_not_your_command(my_commands):
    assert fastlane.match("lock the screen and then open the browser") is None


def test_running_your_command_starts_the_program_without_a_shell(my_commands, monkeypatch):
    started = []
    monkeypatch.setattr(fastlane.process, "start", started.append)
    assert fastlane.execute(Action("custom", "lock the screen")) is True
    assert started == [["loginctl", "lock-session"]]


@pytest.mark.parametrize("phrase", ["stop", "sleep", "go to sleep", "stop listening", "start listening", "thank you"])
def test_phrases_that_mean_stop_are_reserved(phrase):
    assert fastlane.reserved(phrase) is True


def test_ordinary_phrases_are_not_reserved():
    assert fastlane.reserved("lock the screen") is False


@pytest.mark.parametrize("text,action", [
    ("zoom in", Action("press", "ctrl+equal")), ("Zoom out.", Action("press", "ctrl+minus")),
    ("reset zoom", Action("press", "ctrl+0")), ("actual size", Action("press", "ctrl+0")),
    ("switch to firefox", Action("switch", "firefox")), ("go to the file manager", Action("switch", "file manager")),
    ("volume 5", Action("volume", "5%")),
    ("set the volume to 40", Action("volume", "40%")), ("volume 70 percent", Action("volume", "70%")),
    ("volume to 150", Action("volume", "100%")),  # never louder than full
    ("take a screenshot", Action("screenshot")), ("screenshot", Action("screenshot")),
    ("what time is it", Action("info", "time")), ("What's the time?", Action("info", "time")),
    ("what is the date", Action("info", "date")), ("what day is it today", Action("info", "date")),
    ("battery level", Action("info", "battery")), ("how much battery do I have", Action("info", "battery")),
])
def test_more_commands_run_locally(text, action):
    assert match(text) == action


@pytest.mark.parametrize("text", ["go to sleep", "go to workspace 3", "go to the next tab", "switch to workspace two",
                                  "go to the top of the page", "what time does the movie start"])
def test_the_new_phrases_do_not_steal_older_commands(text):
    assert match(text) is None or match(text).name not in ("open", "switch")


def test_time_and_date_answer_without_the_ai():
    assert fastlane.execute(Action("info", "time")).startswith("It is ")
    assert len(fastlane.execute(Action("info", "date"))) > 8


def test_battery_reads_the_system_and_says_when_there_is_none(tmp_path, monkeypatch):
    monkeypatch.setattr(fastlane, "POWER_DIR", tmp_path)
    assert fastlane.execute(Action("info", "battery")) == "No battery found."
    (tmp_path / "BAT0").mkdir()
    (tmp_path / "BAT0" / "capacity").write_text("57\n")
    (tmp_path / "BAT0" / "status").write_text("Discharging\n")
    assert fastlane.execute(Action("info", "battery")) == "Battery 57%, discharging."


def test_screenshot_saves_a_file_and_says_where(tmp_path, monkeypatch):
    ran = []
    monkeypatch.setattr(fastlane, "PICTURES", tmp_path)
    monkeypatch.setattr(fastlane.process, "run", lambda argv, **kw: ran.append(argv) or "")
    said = fastlane.execute(Action("screenshot"))
    assert ran[0][0] == "grim" and ran[0][1].startswith(str(tmp_path)) and ran[0][1].endswith(".png")
    assert said.startswith("Screenshot saved")


def test_switch_focuses_a_window_that_is_open_and_never_launches_anything(monkeypatch):
    seen = []
    monkeypatch.setattr(fastlane.desktop, "switch_to_app", lambda name: seen.append(name) or False)
    monkeypatch.setattr(fastlane.desktop, "open_app", lambda name: seen.append("LAUNCHED") or True)
    assert fastlane.execute(Action("switch", "vocation")) is False  # not open: the AI gets it
    assert seen == ["vocation"]


def test_go_to_something_that_is_not_an_app_is_left_to_the_ai():
    assert match("go to vocation") == Action("switch", "vocation")
    assert match("go to page 3") is None


@pytest.mark.parametrize("text,names", [
    ("open the terminal and go to workspace 3", ["open", "workspace"]),
    ("workspace 2, then scroll down", ["workspace", "scroll"]),
    ("Workspace two, and then fullscreen.", ["workspace", "fullscreen"]),
    ("volume up and next track", ["volume", "media"]),
    ("copy and paste", ["clip", "clip"]),
    ("workspace 1, workspace 2, workspace 3, workspace 4", ["workspace"] * 4),
    ("open YouTube, then close the browser", ["open", "close_app"]),  # a real sentence that used to go to the AI
    ("Open YouTube and close the browser.", ["open", "close_app"]),
    ("open the browser and scroll down", ["open", "scroll"]),
    ("close this and workspace 2", ["close", "workspace"]),
    ("workspace 2 and close the browser", ["workspace", "close_app"]),
    ("new tab and close tab", ["browser", "browser"]),
])
def test_a_sentence_of_fast_commands_is_split_into_steps(text, names):
    chain = fastlane.match_all(text)
    assert [a.name for a, _ in chain.steps] == names and chain.rest == ""


@pytest.mark.parametrize("text", [
    "fullscreen",  # one command is not a chain
    "search google for cats and dogs",  # the "and" belongs to the query
    "type hello and goodbye",  # the "and" belongs to the text
    "reply to Sam and say I am late",  # starts with something only the AI can do
    "tell me a joke and open the browser",  # the AI goes first, so it gets the whole sentence
    "workspace 1, workspace 2, workspace 3, workspace 4, workspace 5",  # too long to trust
    "workspace 2 and stop",  # the AI is never told to stop
    "stop and workspace 2",
    "hello there and goodbye",
    "open the browser",  # a single open is handled by match()
])
def test_anything_else_has_nothing_to_run_first(text):
    assert fastlane.match_all(text) is None


@pytest.mark.parametrize("text,names,rest", [
    ("open the terminal and then tell me a joke", ["open"], "tell me a joke"),
    ("open YouTube and play lofi", ["open"], "play lofi"),
    ("workspace 2, then reply to Sam and say I am late", ["workspace"], "reply to Sam and say I am late"),
    ("open the browser and type hello", ["open"], "type hello"),  # typed text may land before the page is ready
    ("open the browser and search for cats", ["open"], "search for cats"),
    ("fullscreen and workspace 2 and what is on my screen", ["fullscreen", "workspace"], "what is on my screen"),
])
def test_the_start_runs_here_and_the_rest_goes_to_the_ai(text, names, rest):
    chain = fastlane.match_all(text)
    assert [a.name for a, _ in chain.steps] == names and chain.rest == rest


@pytest.mark.parametrize("text,args", [
    ("open terminal and files", ["terminal", "files"]),
    ("open the terminal and the browser", ["terminal", "browser"]),
    ("open firefox, spotify", ["firefox", "spotify"]),
    ("open the browser and github", ["browser", "github"]),  # a well-known site counts too
])
def test_a_bare_app_name_after_an_open_is_another_open(text, args):
    chain = fastlane.match_all(text)
    assert [(a.name, a.arg) for a, _ in chain.steps] == [("open", arg) for arg in args] and chain.rest == ""


def test_a_word_that_is_no_app_after_an_open_stays_with_the_ai():
    chain = fastlane.match_all("open the terminal and lofi")
    assert [a.arg for a, _ in chain.steps] == ["terminal"] and chain.rest == "lofi"


@pytest.mark.parametrize("text,action", [
    ("move window to the next workspace", Action("window", "move_next_workspace")),
    ("send this to the previous workspace", Action("window", "move_previous_workspace")),
    ("send this to workspace 4", Action("move", "4")),
    ("make this window float", Action("window", "float_on")),
    ("float", Action("window", "float_on")),
    ("tile this window", Action("window", "float_off")),
    ("unfloat", Action("window", "float_off")),
    ("toggle floating", Action("window", "float_toggle")),
    ("maximize this window", Action("window", "maximize")),
    ("next window", Action("window", "next_window")),
    ("alt tab", Action("window", "next_window")),
    ("previous window", Action("window", "previous_window")),
    ("next workspace", Action("window", "next_workspace")),
    ("go to the previous workspace", Action("window", "previous_workspace")),
    ("lock the screen", Action("lock")),
    ("lock my computer", Action("lock")),
    ("louder", Action("volume", "5%+")),
    ("turn it down", Action("volume", "5%-")),
    ("quieter", Action("volume", "5%-")),
    ("set brightness to 40", Action("brightness", "40%")),
    ("brightness 0 percent", Action("brightness", "1%")),
    ("brightness to 250", Action("brightness", "100%")),
    ("play music", Action("pause")),
    ("page down", Action("press", "Page_Down")),
    ("hit space", Action("press", "space")),
    ("focus the address bar", Action("browser", "ctrl+l")),
])
def test_everyday_window_and_system_commands(text, action):
    assert match(text) == action


@pytest.mark.parametrize("text", ["toggle the lights", "lock in the changes", "next windows update", "floating point"])
def test_near_misses_are_not_taken(text):
    assert match(text) is None


def test_window_actions_and_lock_reach_the_desktop(monkeypatch):
    seen = []
    monkeypatch.setattr(fastlane.desktop, "window_op", lambda op: seen.append(op) or True)
    monkeypatch.setattr(fastlane.desktop, "lock_screen", lambda: seen.append("lock") or True)
    assert fastlane.execute(Action("window", "float_on")) is True
    assert fastlane.execute(Action("lock")) is True
    assert seen == ["float_on", "lock"]


def test_a_desktop_without_the_action_hands_it_to_the_ai(monkeypatch):
    monkeypatch.setattr(fastlane.desktop, "window_op", lambda op: False)
    monkeypatch.setattr(fastlane.desktop, "lock_screen", lambda: False)
    assert fastlane.execute(Action("window", "maximize")) is False
    assert fastlane.execute(Action("lock")) is False


@pytest.mark.parametrize("said,url", [
    ("youtube", "https://www.youtube.com"),
    ("you tube", "https://www.youtube.com"),
    ("github", "https://github.com"),
    ("gmail", "https://mail.google.com"),
    ("google maps", "https://maps.google.com"),
    ("wikipedia", "https://wikipedia.org"),
])
def test_open_a_well_known_website_when_no_app_has_that_name(monkeypatch, said, url):
    started = []
    monkeypatch.setattr(fastlane.desktop, "open_app", lambda name: False)
    monkeypatch.setattr(fastlane.process, "start", started.append)
    assert fastlane.execute(Action("open", said)) is True
    assert started == [["xdg-open", url]]


def test_an_app_wins_over_a_website_of_the_same_name(monkeypatch):
    started = []
    monkeypatch.setattr(fastlane.desktop, "open_app", lambda name: True)
    monkeypatch.setattr(fastlane.process, "start", started.append)
    assert fastlane.execute(Action("open", "github")) is True and started == []


def test_open_something_unknown_is_still_left_to_the_ai(monkeypatch):
    started = []
    monkeypatch.setattr(fastlane.desktop, "open_app", lambda name: False)
    monkeypatch.setattr(fastlane.process, "start", started.append)
    assert fastlane.execute(Action("open", "my secret project")) is False and started == []


@pytest.mark.parametrize("text,action", [
    ("could you please open the browser for me", Action("open", "browser")),
    ("go ahead and open the browser", Action("open", "browser")),
    ("I want you to open the terminal", Action("open", "terminal")),
    ("let's open files", Action("open", "files")),
    ("launch firefox", Action("open", "firefox")),
    ("start the terminal", Action("open", "terminal")),
    ("bring up the browser right now", Action("open", "browser")),
    ("fire up spotify", Action("open", "spotify")),
    ("quit spotify", Action("close_app", "spotify")),
    ("kill the browser", Action("close_app", "browser")),
    ("shut down the terminal", Action("close_app", "terminal")),
    ("please close this tab thanks", Action("browser", "ctrl+w")),
    ("workspace 2 real quick", Action("workspace", "2")),
])
def test_polite_words_and_other_verbs_mean_the_same_command(text, action):
    assert match(text) == action


@pytest.mark.parametrize("text", [
    "start listening",  # its own command, not "open listening"
    "quit", "exit", "launch", "shut up",
])
def test_a_verb_synonym_never_steals_another_command(text):
    result = match(text)
    assert result is None or result.name in ("unmute",)


@pytest.mark.parametrize("text,url", [
    ("go to github.com", "https://github.com"),
    ("open example.org", "https://example.org"),
    ("visit news.ycombinator.com", "https://news.ycombinator.com"),
    ("go to github dot com", "https://github.com"),
    ("open docs dot python dot org", "https://docs.python.org"),
    ("browse to wikipedia.org.", "https://wikipedia.org"),
])
def test_a_web_address_opens_in_the_default_browser(text, url):
    assert match(text) == Action("web", url)


@pytest.mark.parametrize("text", [
    "go to the file.txt", "open notes.md", "open my.config", "go to com", "open dot com", "visit github dot",
    "open file.sh && rm", "go to evil.com/../x", "open a.b",
])
def test_things_that_are_not_web_addresses_are_not_opened_as_sites(text):
    result = match(text)
    assert result is None or result.name != "web"


@pytest.mark.parametrize("text,url", [
    ("search youtube for lofi beats", "https://www.youtube.com/results?search_query=lofi+beats"),
    ("search wikipedia for black holes", "https://en.wikipedia.org/w/index.php?search=black+holes"),
    ("search github for voice assistant", "https://github.com/search?q=voice+assistant"),
    ("look up the weather in tunis", "https://www.google.com/search?q=the+weather+in+tunis"),
    ("search the web for linux tips", "https://www.google.com/search?q=linux+tips"),
])
def test_a_search_on_a_named_site_opens_the_results(text, url):
    assert match(text) == Action("web", url)


def test_a_web_action_opens_the_address_with_xdg_open(monkeypatch):
    started = []
    monkeypatch.setattr(fastlane.process, "start", started.append)
    assert fastlane.execute(Action("web", "https://github.com")) is True
    assert started == [["xdg-open", "https://github.com"]]


def test_a_web_action_refuses_anything_that_is_not_https(monkeypatch):
    started = []
    monkeypatch.setattr(fastlane.process, "start", started.append)
    for bad in ("file:///etc/passwd", "javascript:alert(1)", "--help", "http://x.com", "https://"):
        assert fastlane.execute(Action("web", bad)) is False
    assert started == []


def test_a_search_outside_a_browser_opens_the_results_instead_of_going_to_the_ai(monkeypatch):
    started = []
    monkeypatch.setattr(fastlane.desktop, "active_class", lambda: "ghostty")
    monkeypatch.setattr(fastlane.process, "start", started.append)
    assert fastlane.execute(Action("search", "cats and dogs")) is True
    assert started == [["xdg-open", "https://www.google.com/search?q=cats+and+dogs"]]


@pytest.mark.parametrize("text,keys", [
    ("save this", "ctrl+s"), ("find in page", "ctrl+f"), ("new window", "ctrl+n"), ("bookmark this page", "ctrl+d"),
    ("print this", "ctrl+p"), ("open the history", "ctrl+h"), ("show downloads", "ctrl+j"), ("developer tools", "F12"),
    ("tab 3", "ctrl+3"), ("go to tab five", "ctrl+5"), ("last tab", "ctrl+9"),
])
def test_common_app_shortcuts_run_locally(text, keys):
    assert match(text) == Action("press", keys)


@pytest.mark.parametrize("action,words", [
    (Action("workspace", "3"), "Workspace 3"),
    (Action("window", "float_on"), "Float window"),
    (Action("window", "move_next_workspace"), "Move to next workspace"),
    (Action("volume", "5%+"), "Volume up"),
    (Action("volume", "toggle"), "Mute"),
    (Action("volume", "40%"), "Volume 40%"),
    (Action("brightness", "40%"), "Brightness 40%"),
    (Action("open", "terminal"), "Open terminal"),
    (Action("close_app", "spotify"), "Close spotify"),
    (Action("browser", "alt+Left"), "Back"),
    (Action("focus", "l"), "Focus left"),
    (Action("media", "next"), "Next track"),
    (Action("clip", "select_all"), "Select all"),
    (Action("lock"), "Lock screen"),
    (Action("scroll", "down"), "Scroll down"),
    (Action("custom", "my phrase"), "my phrase"),
])
def test_describe_says_what_a_command_does_in_a_few_plain_words(action, words):
    assert fastlane.describe(action) == words


def test_every_command_the_patterns_can_produce_has_words():
    for text in ("workspace 2", "tile this window", "lock the screen", "louder", "next workspace", "go back",
                 "open firefox", "scroll down", "take a screenshot", "page down", "set brightness to 30"):
        assert fastlane.describe(match(text)).strip()
