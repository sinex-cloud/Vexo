"""Common commands, matched and run locally without any AI."""

import re
import time
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote_plus

from vexo import commands, config, desktop, process


@dataclass(frozen=True)
class Action:
    name: str
    arg: str = ""


POWER_DIR = Path("/sys/class/power_supply")
PICTURES = Path.home() / "Pictures"

_NUMBERS = dict(zip("one two three four five six seven eight nine ten".split(), map(str, range(1, 11)), strict=True))
_NUM = r"(10|[1-9]|" + "|".join(_NUMBERS) + ")"
_DIRECTIONS = {"left": "l", "right": "r", "up": "u", "down": "d"}
_MODS = {"control": "ctrl", "ctrl": "ctrl", "shift": "shift", "alt": "alt", "super": "super", "windows": "super"}
_KEYS = {
    "enter": "Return", "return": "Return", "escape": "Escape", "tab": "Tab", "space": "space",
    "backspace": "BackSpace", "delete": "Delete", "up": "Up", "down": "Down", "left": "Left",
    "right": "Right", "page up": "Page_Up", "page down": "Page_Down", "home": "Home", "end": "End",
}

_BROWSERS = desktop.BROWSER_CLASSES
_APP_KEYS = {"app_save": "ctrl+s", "app_find": "ctrl+f", "app_newwindow": "ctrl+n", "app_bookmark": "ctrl+d",
             "app_print": "ctrl+p", "app_history": "ctrl+h", "app_downloads": "ctrl+j", "app_devtools": "F12",
             "app_lasttab": "ctrl+9"}  # shortcuts nearly every app and browser share
_SHORTCUTS = {  # spoken command -> the keys a browser binds
    "back": "alt+Left", "forward": "alt+Right", "newtab": "ctrl+t", "closetab": "ctrl+w",
    "nexttab": "ctrl+Page_Down", "prevtab": "ctrl+Page_Up", "reload": "F5", "address": "ctrl+l",
}

# words people put in front of a command
_FILLERS = (r"^(?:(?:okay|ok|now|yeah|so|and|then|just|please|kindly|can you|could you|would you|will you|go ahead and"
            r"|i meant|i want you to|i need you to|i(?:'| )?d like you to|i would like you to"
            r"|i want to|i would like to|i(?:'| )?d like to"
            r"|let(?:'| )?s|hey|vexo)\b[\s,.!]*)+(?=\w)")
_WORKSPACE = r"work ?(?:space|station)"  # Whisper often hears "workstation"

_SEARCH = re.compile(
    r"\W*(?P<tab>(?:open )?(?:a )?new tab(?: and)? )?(?:(?P<google>google)|search(?: for)?)\s+(?P<query>.+?)\W*",
    re.IGNORECASE | re.DOTALL)

_PATTERNS = [
    (rf"(?:(?:go|switch)(?: back)?(?: to)? )?{_WORKSPACE} {_NUM}", "workspace"),
    (rf"(?:move|send) (?:this|it|window|this window) (?:to )?{_WORKSPACE} {_NUM}", "move"),
    (rf"(?:move|send) (?:this|it|window|this window) to (?:the )?(next|previous) {_WORKSPACE}", "winmove"),
    (r"close (?:this|window|this window)", "close"),
    (r"(?:go )?back(?:(?: to)?(?: the)? previous page| one page)?", "back"),
    (r"(?:go )?forward", "forward"),
    (r"(?:open )?(?:a )?new tab", "newtab"),
    (r"close (?:this |the |that |current )?tab", "closetab"),
    (r"close (?:(?:the|a|an|my|this|that)(?: entire| whole)? )?(\S+(?: \S+){0,2})", "close_app"),
    (r"(?:go to )?(?:the )?next tab", "nexttab"),
    (r"(?:go to )?(?:the )?previous tab", "prevtab"),
    (r"(?:reload|refresh)(?: this| the)?(?: page)?", "reload"),
    (r"(?:make it |go )?full ?screen", "fullscreen"),
    (r"focus (left|right|up|down)", "focus"),
    (r"scroll (up|down|left|right)", "scroll"),
    (r"(?:scroll|go) (?:to )?(?:the )?(top|bottom)(?: of (?:the |this )?page)?", "edge"),
    (r"(?:hit )?(enter)", "press"),
    (r"volume (up|down)", "volume"),
    (r"louder|(?:turn|raise|bring) (?:the )?(?:volume |it )?up(?: a bit)?|raise the volume", "volume_up"),
    (r"quieter|(?:turn|lower|bring) (?:the )?(?:volume |it )?down(?: a bit)?|lower the volume", "volume_down"),
    (r"(?:un)?mute(?: audio| sound)?", "volume_mute"),
    (r"(?:pause|resume|play)(?: the)?(?: music| song| video| track| media| playback)?", "pause"),
    (r"stop(?: it| that| now)?(?: stop(?: it| that| now)?)*", "stop"),
    # ways of saying "I am done": same as stop, it goes to sleep
    (r"(?:go to )?sleep|that(?: s| is)? (?:all|it|enough)|never ?mind|cancel|enough|good ?bye|bye|be quiet"
     r"|(?:thanks|thank you)(?: very much| a lot)?", "stop"),
    (r"stop listening", "mute"),
    (r"start listening", "unmute"),
    (r"skip(?: this)?(?: track| song)?|next (?:track|song)", "media_next"),
    (r"(?:previous|last) (?:track|song)", "media_previous"),
    (r"(copy|paste|cut|undo|redo)(?: that| this| it)?", "clip"),
    (r"select all", "clip_select_all"),
    (r"(?:turn )?(?:the )?brightness (up|down)", "brightness"),
    (r"zoom (in|out)", "zoom"),
    (r"reset zoom|zoom reset|actual size|zoom normal", "zoom_reset"),
    (r"(?:set )?(?:the )?volume (?:to |at )?(\d{1,3})(?: percent)?", "volume_to"),
    (r"(?:set )?(?:the )?brightness (?:to |at )?(\d{1,3})(?: percent)?", "brightness_to"),
    (r"(?:take (?:a )?)?screenshot", "screenshot"),
    (r"what(?: s| is)? the time(?: is it)?|what time is it(?: now)?", "info_time"),
    (r"what(?: s| is)?(?: the)? (?:date|day)(?: is it| it is)?(?: today)?|what day is it(?: today)?|today s date", "info_date"),
    (r"(?:what(?: s| is) )?(?:the )?battery(?: level| percentage| status)?|how much battery(?: do i have| is left| left)?",
     "info_battery"),
    (r"save(?: this| it| that| the file| the document| the page)?", "app_save"),
    (r"find(?: in| on)?(?: this| the)? page|search in(?: this| the)? page", "app_find"),
    (r"(?:open )?(?:a )?new window", "app_newwindow"),
    (r"bookmark(?: this| it| that)?(?: page)?", "app_bookmark"),
    (r"print(?: this| it| that)?(?: page)?", "app_print"),
    (r"(?:open|show)(?: me)?(?: the| my)? (?:browsing )?history", "app_history"),
    (r"(?:open|show)(?: me)?(?: the| my)? downloads", "app_downloads"),
    (r"(?:open |show )?(?:the )?(?:dev|developer) tools", "app_devtools"),
    (r"(?:go to )?(?:the )?last tab", "app_lasttab"),
    (r"(?:go to |switch to )?tab (one|two|three|four|five|six|seven|eight|[1-8])", "tabn"),
    (r"lock(?: the| my)?(?: screen| computer| laptop| pc)?|lock it", "lock"),
    (rf"(?:go to |switch to )?(?:the )?next {_WORKSPACE}|{_WORKSPACE} next", "wop_next_workspace"),
    (rf"(?:go to |switch to )?(?:the )?previous {_WORKSPACE}|{_WORKSPACE} previous", "wop_previous_workspace"),
    (r"(?:next|switch) window|alt ?tab", "wop_next_window"),
    (r"previous window", "wop_previous_window"),
    (r"(?:make (?:this|it|this window) )?float(?:ing)?(?: this| it)?(?: window)?", "wop_float_on"),
    (r"(?:tile|un ?float)(?: this| it)?(?: window)?|make (?:this|it|this window) tiled?", "wop_float_off"),
    (r"toggle (?:window )?float(?:ing)?(?: mode)?", "wop_float_toggle"),
    (r"maxim[iy]ze(?: this| it)?(?: window)?|make (?:this|it)(?: window)? maxim[iy]zed", "wop_maximize"),
    (r"(?:focus|select|go to)(?: the)? (?:address|url|location) bar", "address"),
    (r"(page up|page down)", "press"),
    (r"open (?:(?:the|a|an|my) )?(\S+(?: \S+){0,2})", "open"),
    (r"(?:switch|go|jump) to (?:(?:the|a|an|my) )?(\S+(?: \S+){0,2})", "switch"),  # only an app that is already open
    (r"(?:press|hit) (.+)", "press"),
]


def reserved(said: str) -> bool:
    """Phrases that mean stop, sleep or listen: your own commands cannot take these over."""
    return any(re.fullmatch(pattern, said) for pattern, name in _PATTERNS if name in ("stop", "mute", "unmute"))


_CUSTOM, _custom_problems = commands.load(reserved=reserved)  # your own commands, see commands.py
config.problems.extend(_custom_problems)


def custom_command(phrase: str) -> list[str]:
    """The program one of your own commands runs."""
    return _CUSTOM.get(phrase, [])


def _keys(spoken: str) -> str | None:
    words = spoken.split()
    mods = []
    while words and words[0] in _MODS:
        mods.append(_MODS[words.pop(0)])
    key = " ".join(words)
    key = _KEYS.get(key, _NUMBERS.get(key, key if len(key) == 1 else None))
    return "+".join([*mods, key]) if key else None


_OPEN_WORDS = re.compile(r"(?:launch|start up|start|run|fire up|bring up|pull up|boot up|load)\b\s*(.*)", re.IGNORECASE)
_CLOSE_WORDS = re.compile(r"(?:quit|exit|kill|terminate|shut down|dismiss)\b\s*(.+)", re.IGNORECASE)
_TLDS = "com|org|net|io|dev|app|ai|co|edu|gov|me|tv|xyz|info|uk|us|de|fr"
_HOST = rf"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)*\.(?:{_TLDS})"
_ADDRESS = re.compile(rf"(?:open|go to|visit|browse to|navigate to|take me to) (?P<host>{_HOST})\W*", re.IGNORECASE)
_SITE_SEARCH = re.compile(r"search (youtube|wikipedia|github|maps|google maps) (?:for )?(.+)")
_WEB_SEARCH = re.compile(
    r"(?:look up|search (?:the )?(?:web|internet|online)(?: for)?|web search(?: for)?|google search(?: for)?) (.+)")
_SEARCH_URLS = {
    "youtube": "https://www.youtube.com/results?search_query={}", "wikipedia": "https://en.wikipedia.org/w/index.php?search={}",
    "github": "https://github.com/search?q={}", "maps": "https://www.google.com/maps/search/{}",
    "google maps": "https://www.google.com/maps/search/{}", "google": "https://www.google.com/search?q={}",
}


def match(text: str) -> Action | None:
    """The whole sentence must be a known command; otherwise None. "Launch X" means "open X", "quit X" means "close X"."""
    if action := _match(text):
        return action
    stripped = re.sub(_FILLERS, "", text.strip(), flags=re.IGNORECASE)
    if m := _OPEN_WORDS.fullmatch(stripped):
        return _match(f"open {m[1]}") if m[1] else None
    if m := _CLOSE_WORDS.fullmatch(stripped):
        return _match(f"close {m[1]}")
    return None


def _match(text: str) -> Action | None:
    text = re.sub(_FILLERS, "", text.strip(), flags=re.IGNORECASE)
    said = " ".join(re.sub(r"[^\w\s]", " ", text.lower()).split())
    said = re.sub(r"(?: (?:please|as well|too|also|again|vexo|for me|right now|now|real quick|quickly|thanks|thank you"
                  r"|if you can))+$", "", said)
    if said in _CUSTOM:
        return Action("custom", said)
    address = _ADDRESS.fullmatch(text) or _ADDRESS.fullmatch(said.replace(" dot ", "."))  # "go to github.com" or "... dot com"
    if address:
        return Action("web", f"https://{address['host'].lower()}")
    if found := _SITE_SEARCH.fullmatch(said):
        return Action("web", _SEARCH_URLS[found[1]].format(quote_plus(found[2])))
    if found := _WEB_SEARCH.fullmatch(said):
        return Action("web", _SEARCH_URLS["google"].format(quote_plus(found[1])))
    searched = _SEARCH.fullmatch(text)
    if searched and (searched["tab"] or searched["google"]):  # plain "search for" may mean this site
        return Action("search_tab" if searched["tab"] else "search", searched["query"])
    typed = re.match(r"\W*type[\s,:]+(.+)", text, re.IGNORECASE | re.DOTALL)
    if typed:  # keep the dictated text exactly as heard
        return Action("type", typed[1].strip())
    for pattern, name in _PATTERNS:
        m = re.fullmatch(pattern, said)
        if not m:
            continue
        arg = m[1] if m.lastindex else ""
        if name in ("workspace", "move"):
            arg = _NUMBERS.get(arg, arg)
        elif name == "edge":
            return Action("press", "Home" if arg == "top" else "End")
        elif name in _SHORTCUTS:
            return Action("browser", _SHORTCUTS[name])
        elif name == "focus":
            arg = _DIRECTIONS[arg]
        elif name == "volume":
            arg = "5%+" if arg == "up" else "5%-"
        elif name in ("volume_up", "volume_down"):
            return Action("volume", "5%+" if name == "volume_up" else "5%-")
        elif name.startswith("wop_"):
            return Action("window", name.removeprefix("wop_"))
        elif name == "winmove":
            return Action("window", f"move_{arg}_workspace")
        elif name == "brightness_to":
            return Action("brightness", f"{max(1, min(int(arg), 100))}%")
        elif name == "volume_mute":
            return Action("volume", "toggle")
        elif name in ("media_next", "media_previous"):
            return Action("media", name.removeprefix("media_"))
        elif name == "clip_select_all":
            return Action("clip", "select_all")
        elif name == "brightness":
            arg = "10%+" if arg == "up" else "10%-"
        elif name == "switch" and re.search(rf"(?:^| ){_NUM}$", arg):
            continue  # "go to page 3" is not an app, and "go to oxidation 1" may be a misheard workspace
        elif name == "zoom":
            return Action("press", "ctrl+equal" if arg == "in" else "ctrl+minus")
        elif name == "zoom_reset":
            return Action("press", "ctrl+0")
        elif name == "volume_to":
            return Action("volume", f"{min(int(arg), 100)}%")
        elif name.startswith("info_"):
            return Action("info", name.removeprefix("info_"))
        elif name in _APP_KEYS:
            return Action("press", _APP_KEYS[name])
        elif name == "tabn":
            return Action("press", f"ctrl+{_NUMBERS.get(arg, arg)}")
        elif name == "press":
            arg = _keys(arg)
            if arg is None:
                return None
        return Action(name, arg)
    return _misheard_workspace(said)


_JOINERS = re.compile(r"\s*,\s*(?:(?:and then|then|and)\s+)?|\s+(?:and then|then|and)\s+", re.IGNORECASE)
_NEEDS_READY = {"search", "search_tab", "press", "type"}  # typed into what is focused: the page must be ready first
_CONTROL = {"stop", "mute", "unmute"}
_NEVER_CHAINED = {"custom"}  # a program of your own may take long or ask for something: the AI does not wait for it
MAX_STEPS = 4


def watch_windows(timeout: float = 6.0):
    """Call this before an open; call what it returns after, to wait until the open shows: a new window, a different
    window focused, or a window whose title changed (a page that loaded). Gives up after `timeout` seconds."""
    def snapshot() -> dict:
        return {w["address"]: (w.get("title", ""), w.get("focusHistoryID")) for w in desktop.windows()}

    before = snapshot()

    def wait() -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and snapshot() == before:
            time.sleep(0.1)
        time.sleep(0.4)  # let the window draw before the next step uses it
    return wait


class Chain(NamedTuple):
    steps: list[tuple[Action, str]]  # the fast commands to run first, each with the words it came from
    rest: str  # what is left for the AI after them, "" when the sentence was all fast commands


def match_all(text: str) -> Chain | None:
    """Splits a sentence at "and", "then" and commas into the fast commands it starts with and what is left.

    "open the terminal and go to workspace 3" is all fast commands. "open YouTube and play lofi" runs the open at once
    and leaves "play lofi" for the AI: Vexo drives as far as it can, then the AI takes the wheel from there, and the
    AI never redoes what was done. None when there is nothing to run first: the sentence is one command by itself, or
    it starts with something only the AI can do, or it holds stop, or a chain of more than four fast commands.
    Typing and searching never follow an open (the page may not be ready), so the AI takes the wheel there."""
    whole = match(text)
    joined = bool(re.search(r"\b(?:and|then)\b", whole.arg) or "," in text) if whole else False
    if whole and not (whole.name in ("open", "switch", "close_app") and joined):
        return None
    cuts, start = [], 0  # where each part begins and ends in the original words
    for m in _JOINERS.finditer(text):
        cuts.append((start, m.start()))
        start = m.end()
    cuts.append((start, len(text)))
    cuts = [(a, b) for a, b in cuts if text[a:b].strip(" .!?,")]
    steps, opened = [], False
    for begin, end in cuts:
        part = text[begin:end]
        action = match(part)
        if action is None and steps and steps[-1][0].name == "open":
            action = _bare_open(part)
        if action and action.name in _CONTROL:
            return None  # "workspace 2 and stop": the AI is never told to stop
        if action is None or action.name in _NEVER_CHAINED or (opened and action.name in _NEEDS_READY):
            break
        steps.append((action, part))
        opened = opened or action.name in ("open", "web")
    rest = text[cuts[len(steps)][0]:].strip() if len(steps) < len(cuts) else ""
    if not steps or (not rest and len(steps) < 2) or len(steps) > MAX_STEPS:
        return None
    return Chain(steps, rest)


def _bare_open(part: str) -> Action | None:
    """"open the terminal and files": a bare app or site name after an open is another open. Anything that is not an
    installed app or a known site ("play lofi") is left for the AI."""
    said = part.strip(" .!?,")
    if len(said.split()) > 3 or not (action := match(f"open {said}")) or action.name != "open":
        return None
    return action if desktop.knows_app(action.arg) or action.arg.lower() in _SITES else None


def _misheard_workspace(said: str) -> Action | None:
    """"go back to our station 2": a word that sounds like workspace, then a number."""
    m = re.fullmatch(rf"((?:go|switch)(?: back)?(?: to)? )?(\w+(?: \w+)?) {_NUM}", said)
    if not m:
        return None
    noun = m[2].replace(" ", "")
    close = max(SequenceMatcher(None, noun, word).ratio() for word in ("workspace", "workstation"))
    if close >= (0.59 if m[1] else 0.75):  # "go to" says more than a bare number does
        return Action("workspace", _NUMBERS.get(m[3], m[3]))
    return None


_RUN = {
    "workspace": lambda a: desktop.focus_workspace(int(a)),
    "move": lambda a: desktop.move_to_workspace(int(a)),
    "close": lambda a: desktop.close_window(),
    "fullscreen": lambda a: desktop.fullscreen(),
    "focus": desktop.focus_direction,
    "scroll": lambda a: desktop.scroll_window(a),
    "press": lambda a: desktop.press(a),
    "type": lambda a: desktop.type_text(a),
    "volume": lambda a: desktop.volume(a),
    "pause": lambda a: desktop.media_pause(),
    "media": lambda a: desktop.press({"next": "XF86AudioNext", "previous": "XF86AudioPrev"}[a]),
    "brightness": lambda a: desktop.brightness(a),
}


_WINDOW_WORDS = {
    "float_on": "Float window", "float_off": "Tile window", "float_toggle": "Toggle floating", "maximize": "Maximize",
    "next_window": "Next window", "previous_window": "Previous window", "next_workspace": "Next workspace",
    "previous_workspace": "Previous workspace", "move_next_workspace": "Move to next workspace",
    "move_previous_workspace": "Move to previous workspace",
}
_BROWSER_WORDS = {"alt+Left": "Back", "alt+Right": "Forward", "ctrl+t": "New tab", "ctrl+w": "Close tab",
                  "ctrl+Page_Down": "Next tab", "ctrl+Page_Up": "Previous tab", "F5": "Reload", "ctrl+l": "Address bar"}


def describe(action: Action) -> str:
    """A few plain words for what a command does, shown on screen when Vexo runs it itself."""
    name, arg = action.name, action.arg
    if name == "volume":
        return {"toggle": "Mute", "5%+": "Volume up", "5%-": "Volume down"}.get(arg, f"Volume {arg}")
    if name == "brightness":
        return {"10%+": "Brightness up", "10%-": "Brightness down"}.get(arg, f"Brightness {arg}")
    if name == "window":
        return _WINDOW_WORDS.get(arg, arg)
    words = {
        "workspace": f"Workspace {arg}", "move": f"Move to workspace {arg}", "close": "Close window",
        "fullscreen": "Fullscreen", "focus": f"Focus {({'l': 'left', 'r': 'right', 'u': 'up', 'd': 'down'}).get(arg, arg)}",
        "scroll": f"Scroll {arg}", "press": f"Press {arg}", "type": f"Type {arg[:30]}", "pause": "Play or pause",
        "media": f"{arg.capitalize()} track", "browser": _BROWSER_WORDS.get(arg, f"Press {arg}"),
        "search": f"Search {arg}"[:40], "search_tab": f"Search {arg}"[:40], "open": f"Open {arg}",
        "switch": f"Switch to {arg}", "close_app": f"Close {arg}", "web": "Open website", "lock": "Lock screen",
        "clip": arg.replace("_", " ").capitalize(), "screenshot": "Screenshot",
    }
    return words.get(name, arg or name)


def _battery() -> str:
    for battery in sorted(POWER_DIR.glob("BAT*")):
        try:
            level = (battery / "capacity").read_text().strip()
            state = (battery / "status").read_text().strip().lower()
        except OSError:
            continue
        return f"Battery {level}%, {state}."
    return "No battery found."


def _info(what: str) -> str:
    """Answers that need no AI and no screen."""
    if what == "time":
        return time.strftime("It is %H:%M.")
    if what == "date":
        return time.strftime("%A, %B %d.")
    return _battery()


_SITES = {  # spoken name -> address; only these, so "open" never guesses a URL
    "youtube": "https://www.youtube.com", "you tube": "https://www.youtube.com", "github": "https://github.com",
    "gmail": "https://mail.google.com", "google": "https://www.google.com", "google maps": "https://maps.google.com",
    "google drive": "https://drive.google.com", "google calendar": "https://calendar.google.com",
    "wikipedia": "https://wikipedia.org", "reddit": "https://www.reddit.com", "hacker news": "https://news.ycombinator.com",
    "stack overflow": "https://stackoverflow.com", "linkedin": "https://www.linkedin.com", "netflix": "https://www.netflix.com",
    "spotify": "https://open.spotify.com", "twitter": "https://x.com", "chatgpt": "https://chatgpt.com",
}


_URL = re.compile(r"https://[a-z0-9][a-z0-9.-]*\.[a-z]{2,}(?:[/?#][A-Za-z0-9._~:/?#@!$&'()*+,;=%\[\]-]*)?")


def _open_url(url: str) -> bool:
    """Opens an https address in the default browser. Anything else is refused: this runs on what you said."""
    if not _URL.fullmatch(url):
        return False
    process.start(["xdg-open", url])
    return True


def _open_site(name: str) -> bool:
    """Opens a well-known website in the default browser, when no app has that name."""
    url = _SITES.get(name.strip().lower())
    return url is not None and _open_url(url)


def _screenshot() -> str:
    PICTURES.mkdir(parents=True, exist_ok=True)
    path = PICTURES / time.strftime("vexo-%Y%m%d-%H%M%S.png")
    process.run(["grim", str(path)])
    return f"Screenshot saved to {path}"


def execute(action: Action) -> bool | str:
    """False means "not handled here, give it to Claude". A string means handled, and it is the answer to show."""
    if action.name == "info":
        return _info(action.arg)
    if action.name == "screenshot":
        return _screenshot()
    if action.name == "window":
        return desktop.window_op(action.arg)
    if action.name == "lock":
        return desktop.lock_screen()
    if action.name == "open":
        return desktop.open_app(action.arg) or _open_site(action.arg)
    if action.name == "switch":
        return desktop.switch_to_app(action.arg)
    if action.name == "close_app":
        return desktop.close_app(action.arg)
    if action.name == "custom":
        argv = _CUSTOM.get(action.arg)
        if argv is None:
            return False
        process.start(argv)
        return True
    if action.name == "clip":
        return desktop.clipboard(action.arg)
    if action.name == "web":
        return _open_url(action.arg)
    if action.name in ("browser", "search", "search_tab"):  # in a terminal or editor the keys do something else
        if not any(b in desktop.active_class().lower() for b in _BROWSERS):
            if action.name == "browser":
                return False
            return _open_url(_SEARCH_URLS["google"].format(quote_plus(action.arg)))  # no browser in front: show the results
        if action.name == "browser":
            desktop.press(action.arg)
        else:
            desktop.search(action.arg, new_tab=action.name == "search_tab")
        return True
    _RUN[action.name](action.arg)
    return True
