# Adding a compositor (window manager) backend

Vexo controls windows and workspaces through one module per compositor in `src/vexo/compositor/`.
Hyprland (`hyprland.py`) and Sway (`sway.py`) are done. GNOME, KDE, niri and X11 are not, and they are the most useful thing you can add.

Everything else (screenshots, mouse, keys, opening apps, speech, the AI) already works on any Wayland desktop.

## What a backend is

A module with these functions. Each one does exactly what its name says and raises `RuntimeError` with a plain message when the compositor refuses.

| Function | Returns / does |
|---|---|
| `windows()` | a list of dicts, one per window (shape below) |
| `active()` | the focused window as one dict, or `{}` |
| `monitor()` | the focused monitor: `{"name": ..., "x": ..., "y": ...}` (its name for `grim`, and where its top left corner is in the layout) |
| `focus_window(address)` | bring that window to the front. Validate `address`: it comes from the AI |
| `focus_workspace(n)` | switch to workspace `n` (1 to 10) |
| `move_to_workspace(n)` | move the focused window to workspace `n` |
| `close_window()` | close the focused window |
| `fullscreen()` | toggle fullscreen for the focused window |
| `focus_direction(d)` | move focus: `l`, `r`, `u` or `d` |
| `move_cursor_to(x, y)` | put the pointer at `x, y` in screen pixels |
| `current_workspace()` | the number of the workspace you are on (an empty one has no window to ask). "Next workspace" is this plus one, wrapping 10 to 1 |
| `window_op(op)` | run a named action and return `True`, or return `False` if this compositor has none (the AI then does it). The names are `float_on`, `float_off`, `float_toggle`, `maximize`, `next_window`, `previous_window`. Look at `_OPS` in `hyprland.py` and `sway.py` |

A window dict uses Hyprland's names, so the rest of Vexo needs no change:

```python
{"address": "0x55d1", "class": "firefox", "title": "Docs", "workspace": {"id": 2, "name": "2"},
 "at": [10, 40], "size": [1900, 1000], "focusHistoryID": 0}
```

`focusHistoryID` is 0 for the most recently focused window, 1 for the one before it, and so on.

## Steps

1. Copy `sway.py` as a starting point. Keep every call to an outside program going through `vexo.process.run`, so tests can replace it.
2. Add the name to `BACKENDS` and to `detect()` in `compositor/__init__.py`, and to the choices of the `compositor` setting in `config.py`.
3. Test it. Look at `tests/test_compositor.py` (canned replies) and `tests/test_sway_integration.py`, which starts a real headless Sway
   and skips itself when Sway is not installed. A real-compositor test is worth far more than canned replies.
4. Run `uv run vexo doctor`: add your compositor's command to `errors.PACKAGES` and to `doctor._compositor()`.
5. Say in the README what you tested it on. "Built, untested on a real session" is an honest label and we use it for Sway.

## What is hard on some desktops

- **GNOME and KDE** do not offer the window-list protocols Hyprland and Sway do. GNOME needs a small Shell extension, KDE a KWin script or its D-Bus interface.
  Both are real work, and a backend that only supports some of the functions is welcome: `NoCompositor` already covers "window control is off".
- **Moving the pointer** is the same on every Wayland desktop through `ydotool`, so `move_cursor_to` can use the compositor's own command when it has one, as Sway does.
