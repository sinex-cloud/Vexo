<p align="center"><img src="src/vexo/assets/vexo.svg" width="72" alt=""></p>

# Vexo

Voice control for an Omarchy (Hyprland) laptop. Say "Hey Vexo" or just "Vexo", then a command.
Common commands run at once. Everything else goes to Claude, which can see the
screen and use the mouse and keyboard.

> **Early development.** Vexo works on the author's Hyprland laptop. It has not been tested
> elsewhere yet, the install steps will change, and some features described below are
> still being built. Not ready for everyday use. Bug reports and testers are welcome.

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
    uv run vexo mic         # check the microphone level first
    uv run vexo enroll      # record your voice (run again if it ignores you)
    uv run vexo run         # try it in a terminal, Ctrl+C to quit

To start it at login (works from any folder; it points at the Python that runs the command):

    uv run vexo install-service --now
    uv run vexo uninstall-service    # to remove it

It never replaces a service file it did not write, unless you pass `--force`.

## What it runs on

- **Hyprland on Wayland with PipeWire.** Tested on Hyprland 0.57 with the Lua config
  (Omarchy 4.6). Older Hyprland with the classic config is supported through a second
  command syntax that is chosen automatically, but only tested against a stand-in
  `hyprctl`, not a real older install. Sway, GNOME and KDE are not supported.
- **Speech on the CPU or an NVIDIA GPU.** On a CPU-only machine it uses `base.en`.
  Measured on a 20-core laptop: `base.en` about 0.3 s a sentence, `small.en` about 0.9 s
  (median, on CPU). Slower CPUs will be slower; not measured. AMD and Intel GPUs are not
  used: they run in CPU mode.
- The V overlay needs Omarchy. Without it, replies show as desktop popups.

## The V on your screen

A small overlay under the bar, in the middle (under the date). It is a V made of seven
sound bars. Asleep it is hidden. When you say "Vexo" it appears and the bars move with your
voice and say "Listening", with a thin line that drains as the awake time runs out.
Amber bars say "Working" while Claude works. Coral bars say "Waiting for your answer".
While Claude works, the V shows what it is doing ("Clicking", "Opening firefox").
Claude's replies and errors appear in the same place for a few seconds, so there are
no popups on the right. It hides itself when Vexo is not running and ignores clicks.

    ln -s "$PWD/overlay-plugin" ~/.config/omarchy/plugins/sinex-cloud.vexo-overlay
    omarchy-shell shell rescanPlugins
    omarchy plugin enable sinex-cloud.vexo-overlay
    omarchy-restart-shell

Vexo writes what to show in `$XDG_RUNTIME_DIR/vexo/state.json`. Without the overlay
installed, replies show as desktop popups automatically; with it, set `popups = true`
to get popups as well.

## Stop shortcut and your own rules

`vexo stop` tells the running Vexo to stop and sleep, like saying "stop". Bind it to a key
in `~/.config/hypr/bindings.lua`:

    o.bind("SUPER + ALT + V", "Stop Vexo", "/home/YOU/Projects/vexo-assistant/.venv/bin/vexo stop")

Put your own rules for Claude in `~/.config/vexo/instructions.txt` (read when Vexo starts,
up to 2000 characters), for example "My browser is Zen." or "Reply in 5 words."

## Commands

| Say (after "Hey Vexo") | It does |
|---|---|
| "open browser / terminal / files / an app name" | opens or focuses it |
| "workspace three", "move this to workspace five" | workspaces |
| "close this", "fullscreen", "focus left" | windows |
| "close the browser", "close Chromium" | closes that app's window, no questions asked |
| "go back", "go forward", "reload" | browser page |
| "new tab", "close tab", "next tab", "previous tab" | browser tabs |
| "new tab and search for ...", "Google ..." | searches the web in a browser |
| "scroll down", "scroll up" | scrolls |
| "press enter", "press control T" | keys |
| "type ..." | types the rest of the sentence |
| "volume up", "mute", "pause" | sound and media |
| "stop listening", "start listening" | ignore commands, or listen again |
| "stop", "thank you", "that's all" | stops what Claude is doing and puts it to sleep (no "Hey Vexo" needed) |
| "Hey Vexo, no, do it differently" | while Claude works, a new request replaces the old one; Claude is told what it was doing |
| anything else | Claude does it |

For 20 seconds after a command or an answer you can speak without "Vexo". The V goes dim
when that ends. When Claude asks something, answer "yes" or "no".

It waits for you to go on: 4 seconds after a sentence that stops mid-way ("search
for ..."), and 1 second after a complete sentence meant for Claude. Fast commands
run at once.

## Turn it off

    systemctl --user stop vexo          # now
    systemctl --user disable --now vexo # and at login

## Settings

`~/.config/vexo/config.toml`, all optional:

    wake = "hey vexo"
    window = 20.0            # seconds awake without the wake phrase
    ask_window = 10.0        # seconds it waits for your answer to a question from Claude
    silence = 0.3            # pause that ends a sentence
    speech_model = "auto"    # small.en on a GPU or on battery, base.en on a CPU-only machine
    speech_device = "auto"   # the GPU only while plugged in ("cuda" or "cpu" to force)
    continue_wait = 4.0      # wait for the rest of a sentence that stops mid-way
    hold = 1.0               # wait for more after a sentence for Claude (0 = send at once)
    speaker_threshold = 0.4  # voice check to wake it; raise if other voices get through
    follow_up_threshold = 0.3  # voice check while awake
    popups = false           # also send replies as desktop popups (the V already shows them)
    show_heard = false       # a popup with what it heard after every command
    provider = "claude"      # the AI model: "claude" (your Claude plan) or "openai" (see below)
    claude_model = "sonnet"

A mistake in this file never stops Vexo: the bad line is skipped, a warning is
logged, and `vexo config` and `vexo doctor` show it. Your own rules for Claude go in
`~/.config/vexo/instructions.txt`, one per line.

## Choose the AI model

Claude through your Claude plan is the default and the only one tested on a real desktop. Any
OpenAI-compatible service works too: OpenAI, OpenRouter (it has free models), Ollama and LM Studio
(local), vLLM. **This adapter is new: so far it is tested only against a fake server, not yet against
a real service.** Set it in `~/.config/vexo/config.toml`:

    provider = "openai"
    openai_base_url = "https://openrouter.ai/api/v1"   # Ollama: http://localhost:11434/v1
    openai_model = "your/model-name"
    openai_key_env = "OPENROUTER_API_KEY"               # the NAME of the variable that holds your key
    openai_vision = true                                 # false for models that cannot read images

The key is read from that environment variable and is never written to a file by Vexo. For the
service, put it in the unit with `systemctl --user edit vexo` (`[Service]` then `Environment=...`).
Models that cannot read screenshots, or that call tools badly, will click less accurately than Claude.
`vexo doctor` checks the model and the key. Free models allow few requests (OpenRouter: 20 a minute,
50 a day), enough to test, not to use all day.

## Check and debug

    vexo doctor          # is everything installed and working? says how to fix what is not
    vexo doctor --json   # the same, for scripts and bug reports
    vexo config          # the settings in use, and mistakes in your config file
    vexo run --debug     # also log what you said (normally it is never logged)

`journalctl --user -u vexo -f` shows the voice match score of each sentence and how
long Claude took. What you said is logged only with `--debug`.

## Privacy and limits

- Speech is turned into text on the laptop. No audio is saved, unless you start it
  with `vexo run --record`: then every sentence goes to `~/.local/share/vexo/recordings/`
  (audio plus the text heard), only on this laptop. Delete the folder when done.
- Fast commands stay local. Anything else sends its text, and screenshots when
  needed, to the AI model you chose (Anthropic by default).
- Claude has no shell or file tools, but it could type into an open terminal.
- "Ask before sending or deleting" is an instruction to Claude, not a guarantee.
- The voice check covers every command except "stop", but a recording of you could
  pass it. Very short answers may match less well.
- Speech to text runs on the CPU. For an NVIDIA GPU: `uv sync --extra gpu` (about
  2 GB of libraries). The GPU is much faster (0.09 s a sentence against 0.9 s on one
  laptop) but kept that laptop's GPU awake at about 27 W instead of 10 W, so it is
  only used while plugged in.
- The microphone's hardware gain is set by the volume: `wpctl set-volume
  @DEFAULT_AUDIO_SOURCE@ 0.2`. Too high and speech clips and is misheard.
  `vexo mic` shows whether it is right.

## License

MIT, see [LICENSE](LICENSE).

## Not affiliated

Vexo is an independent project. It is not made by, or connected to, Anthropic, OpenAI,
Google or GitHub. Their names are used only to say which tools Vexo can work with.
