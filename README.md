# Vexo

Voice control for an Omarchy (Hyprland) laptop. Say "Hey Vexo" and a command.
Common commands run at once. Everything else goes to Claude, which can see the
screen and use the mouse and keyboard.

## Setup

Needs `uv`, Claude Code (signed in), `grim`, `wtype`, and `ydotool`:

    sudo pacman -S ydotool
    echo 'KERNEL=="uinput", GROUP="input", MODE="0660"' | sudo tee /etc/udev/rules.d/60-uinput.rules
    echo uinput | sudo tee /etc/modules-load.d/uinput.conf
    sudo modprobe uinput && sudo udevadm control --reload && sudo udevadm trigger /dev/uinput
    systemctl --user enable --now ydotool.service

The udev rule lets any program in the `input` group simulate input. Your user
must be in that group.

    uv sync
    uv run vexo enroll      # record your voice (run again if it ignores you)
    uv run vexo run         # try it in a terminal, Ctrl+C to quit

To start it at login:

    systemctl --user enable --now "$PWD/vexo.service"

The service expects this folder at `~/Projects/vexo-assistant`.

## Commands

| Say (after "Hey Vexo") | It does |
|---|---|
| "open browser / terminal / files / an app name" | opens or focuses it |
| "workspace three", "move this to workspace five" | workspaces |
| "close this", "fullscreen", "focus left" | windows |
| "go back", "go forward", "reload" | browser page |
| "new tab", "close tab", "next tab", "previous tab" | browser tabs |
| "scroll down", "scroll up" | scrolls |
| "press enter", "press control T" | keys |
| "type ..." | types the rest of the sentence |
| "volume up", "mute", "pause" | sound and media |
| "stop listening", "start listening" | ignore commands, or listen again |
| "stop" | stops what Claude is doing (no "Hey Vexo" needed then) |
| anything else | Claude does it |

For 8 seconds after a command you can speak without "Hey Vexo". When Claude asks
something, answer "yes" or "no". If you pause where a sentence cannot end ("search
for ..."), it waits up to 3 seconds for the rest.

## Turn it off

    systemctl --user stop vexo          # now
    systemctl --user disable --now vexo # and at login

## Settings

`~/.config/vexo/config.toml`, all optional:

    wake = "hey vexo"
    window = 8.0             # seconds without the wake phrase
    silence = 0.3            # pause that ends a sentence
    speech_model = "auto"    # small.en on a GPU, base.en on the CPU
    continue_wait = 3.0      # wait for the rest of a sentence cut off mid-way
    speaker_threshold = 0.4  # voice check to wake it; raise if other voices get through
    follow_up_threshold = 0.3  # voice check while awake
    claude_model = "sonnet"

`journalctl --user -u vexo -f` shows the voice match score of each sentence, the
text of any that were ignored, and how long Claude took.

## Privacy and limits

- Speech is turned into text on the laptop. No audio is saved, unless you start it
  with `vexo run --record`: then every sentence goes to `~/.local/share/vexo/recordings/`
  (audio plus the text heard), only on this laptop. Delete the folder when done.
- Fast commands stay local. Anything else sends its text, and screenshots when
  needed, to Anthropic.
- Claude has no shell or file tools, but it could type into an open terminal.
- "Ask before sending or deleting" is an instruction to Claude, not a guarantee.
- The voice check covers every command except "stop", but a recording of you could
  pass it. Very short answers may match less well.
- Speech to text runs on the CPU. For an NVIDIA GPU: `uv sync --extra gpu` (about
  2 GB of libraries).
