<p align="center">
  <img src="docs/assets/banner.svg" alt="Vexo: talk to your Linux desktop, hands-free. An illustration of the overlay: a V of sound bars that listens, works and answers." width="100%">
</p>

<p align="center">
  <a href="https://github.com/sinex-cloud/Vexo/actions/workflows/ci.yml"><img src="https://github.com/sinex-cloud/Vexo/actions/workflows/ci.yml/badge.svg" alt="tests"></a>
  <img src="https://img.shields.io/badge/license-MIT-8a6bff" alt="MIT license">
  <img src="https://img.shields.io/badge/python-3.12%20%7C%203.13-35e0d0" alt="Python 3.12 and 3.13">
  <img src="https://img.shields.io/badge/Hyprland-Wayland-ff6f91" alt="Hyprland on Wayland">
  <img src="https://img.shields.io/badge/status-early%20development-ffd166" alt="early development">
</p>

<p align="center">
  <a href="#quick-start"><b>Quick start</b></a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#what-you-can-say">What you can say</a> ·
  <a href="#choose-your-ai">Choose your AI</a> ·
  <a href="#faq">FAQ</a> ·
  <a href="#roadmap">Roadmap</a>
</p>

<p align="center">
  Say <b>"Hey Vexo"</b>, then what you want. Simple things happen at once on your laptop.<br>
  Everything else goes to an AI that can <b>see your screen</b> and use the mouse and keyboard.
</p>

> [!NOTE]
> **Early development.** Vexo works on the author's Hyprland laptop. The GitHub install and the first-run downloads were also tried from a clean folder there, but nothing has been tested on another machine yet, the install
> steps will change, and some things below are still being built (see the [roadmap](#roadmap)). Bug reports and testers are very welcome.

## Why Vexo

<table>
  <tr>
    <td width="33%" valign="top"><b>⚡ Instant basics</b><br>"Workspace three", "volume up", "new tab", "scroll down" run in about 0.2 s. No AI, no waiting, no cost.</td>
    <td width="33%" valign="top"><b>🔐 Only your voice wakes it</b><br>A voice check (on your laptop) ignores the TV, the call and the person next to you.</td>
    <td width="33%" valign="top"><b>🧠 Your choice of AI</b><br>Claude through your Claude plan, or OpenRouter, Gemini, OpenAI, or a local model with Ollama or LM Studio.</td>
  </tr>
  <tr>
    <td width="33%" valign="top"><b>👀 It sees and acts</b><br>For anything else it looks at the screen, then clicks, types and switches windows for you.</td>
    <td width="33%" valign="top"><b>🗣️ Steer it while it works</b><br>Say "Hey Vexo, no, do it differently" and the new request replaces the old one.</td>
    <td width="33%" valign="top"><b>🛡️ Speech stays home</b><br>Your audio is turned into text on your laptop. Only text for the AI leaves it. No telemetry.</td>
  </tr>
</table>

## How it works

```mermaid
flowchart TD
    mic(["🎙️ Microphone"]) --> stt["Speech to text<br><i>on your laptop</i>"]
    stt --> wake{"Wake phrase<br>and your voice?"}
    wake -- "no" --> ignored(["ignored"])
    wake -- "yes" --> brain["Daemon<br><i>wake · sleep · ask · stop · steer</i>"]
    brain --> fast["⚡ Fast commands<br><i>about 0.2 s, no AI</i>"]
    brain --> ai["🧠 AI model<br><i>Claude or OpenAI-compatible</i>"]
    ai --> tools["Tools<br><i>screenshot · click · type · keys · windows</i>"]
    fast --> desk(["🖥️ Your Hyprland desktop"])
    tools --> desk
    brain -.-> v(["the V overlay shows the state"])

    classDef local fill:#12131f,stroke:#35e0d0,color:#eceefa
    classDef model fill:#12131f,stroke:#8a6bff,color:#eceefa
    classDef out fill:#12131f,stroke:#ff6f91,color:#eceefa
    class mic,stt,wake,brain,fast,ignored local
    class ai,tools model
    class desk,v out
```

The teal boxes run on your laptop. The violet ones are the only part that may talk to the internet, and only with the AI you chose.

## The V on your screen

A small overlay under the bar, made of seven sound bars in the shape of a V. It is hidden while Vexo sleeps, appears when you wake it and shows what Vexo is doing:

<p align="center"><img src="docs/assets/overlay-live.png" alt="Real screenshots of the overlay on Omarchy: asleep (nothing shown), listening, a command Vexo ran itself (teal VEXO), the AI working (amber CLAUDE, WORKING), the AI done (green CLAUDE, DONE), asking, and the cursor that shows where the AI is about to click" width="80%"></p>

<sub>Real screenshots of the overlay on an Omarchy desktop, not mock-ups.</sub>

The pill always says who is doing it: a teal **VEXO** for a command Vexo ran itself on your laptop ("Float window", for about a second and a half), an amber **CLAUDE · WORKING** (or the name of the AI you chose) while the AI works, and a green **CLAUDE · DONE** with its answer when it has finished. So you can tell an instant command from an AI call, and the AI call is the one that costs tokens.

While the AI works, the V names the current action ("Clicking", "Opening firefox"). Replies and errors appear there too, so
there are no popups. It ignores clicks and hides when Vexo is not running. It needs Omarchy; without it replies show as desktop popups.
When the AI is about to click, a cursor arrow glides onto the spot and presses, so you always see where.

## Quick start

You need Hyprland (or Sway) on Wayland, [`uv`](https://docs.astral.sh/uv/), `grim`, `wtype`, `ydotool` and, for the default AI, [Claude Code](https://claude.com/claude-code) signed in.

```bash
git clone https://github.com/sinex-cloud/Vexo.git && cd Vexo
uv sync
uv run vexo setup       # checks everything, tests the mic, records your voice, starts Vexo at login
uv run vexo run         # or try it in a terminal. Say "Hey Vexo, open the browser". Ctrl+C quits
```

`vexo setup` asks before each step and tells you how to fix anything missing. The same steps one by one: `vexo doctor`, `vexo download-models`, `vexo mic`, `vexo enroll`, `vexo mic-check`.
The first run downloads two models after asking (the speech model, 150 to 500 MB, and the voice-check model, 26 MB). Nothing is downloaded without your yes, and the background service never downloads: it only tells you to run `vexo setup`.

<details>
<summary><b>One-time setup for <code>ydotool</code> (mouse and keyboard)</b></summary>

```bash
sudo pacman -S ydotool
echo 'KERNEL=="uinput", GROUP="input", MODE="0660"' | sudo tee /etc/udev/rules.d/60-uinput.rules
echo uinput | sudo tee /etc/modules-load.d/uinput.conf
sudo modprobe uinput && sudo udevadm control --reload && sudo udevadm trigger /dev/uinput
systemctl --user enable --now ydotool.service
```

The udev rule lets any program in the `input` group simulate input. Your user must be in that group.
</details>

<details>
<summary><b>Start at login, and the overlay</b></summary>

```bash
uv run vexo install-service --now    # starts Vexo at every login
uv run vexo uninstall-service        # removes it
```

It never replaces a service file it did not write, unless you pass `--force`. To show the V (Omarchy only):

```bash
uv run vexo install-overlay --now    # copies the plugin, enables it, restarts the Omarchy shell (the bar blinks once)
```

Vexo writes what to show in `$XDG_RUNTIME_DIR/vexo/state.json`. With the overlay installed, set `popups = true` if you also want popups.
</details>

<details>
<summary><b>Keys for stop and wake</b></summary>

`vexo status` shows whether Vexo is running and what it is doing. `vexo stop` makes the running Vexo stop and sleep, like saying "stop". `vexo wake` makes it listen right now without the wake phrase
(handy in a noisy room); your voice is still checked. Bind them in `~/.config/hypr/bindings.lua`:

```lua
o.bind("SUPER + ALT + V", "Stop Vexo", "/home/YOU/Vexo/.venv/bin/vexo stop")
o.bind("SUPER + ALT + B", "Wake Vexo", "/home/YOU/Vexo/.venv/bin/vexo wake")
```
</details>

## What you can say

Start with "Hey Vexo". For 20 seconds after a command or an answer you can go on without it.

| Say | What happens |
|---|---|
| "open the browser", "open terminal", "open files", "open the music player", any app name | opens it, or focuses it if it is open. Vexo reads the apps installed on your machine, including the kind each says it is ("Music Player", "Image Editor") |
| "workspace three", "next workspace", "move this to workspace five", "send this to the next workspace" | switches or moves. "Next" is the next number, empty or not, and workspace 10 wraps to 1 |
| "make this window float", "tile this window", "toggle floating", "maximize", "next window", "alt tab" | window layout and cycling (maximize is Hyprland only; the AI does it on Sway) |
| "lock the screen" | locks it with Omarchy's lock, else `loginctl lock-session` |
| "close this", "close the browser", "close Spotify", "fullscreen", "focus left" | window control. Closing never asks |
| "new tab", "close tab", "next tab", "go back", "reload" | browser |
| "Google cats", "new tab and search for ..." | web search |
| "scroll down", "page down", "press enter", "hit space", "press control T", "type hello", "focus the address bar" | mouse and keys (the address bar works in a browser only) |
| "volume up", "louder", "quieter", "mute", "pause", "play music", "next track", "previous song", "skip" | sound and media |
| "copy", "paste", "cut", "undo", "redo", "select all" | clipboard and editing (in a terminal only copy and paste, with the terminal keys) |
| "brightness up", "brightness down", "set brightness to 40" | screen brightness, never to black (needs `brightnessctl`) |
| "volume 40" or "set the volume to 40" | sets the volume, never above 100% |
| "zoom in", "zoom out", "reset zoom" | zoom the focused app |
| "switch to Firefox", "go to the file manager" | focus an app that is already open (never launches one) |
| "take a screenshot" | saves a PNG in `~/Pictures` and tells you where |
| "what time is it", "what's the date", "battery level" | answered on the spot, no AI |
| "go to github.com", "open example dot org", "search YouTube for lofi", "look up the weather in Tunis" | opens that page or the search results in your default browser. Only https addresses with common endings (.com, .org, .io ...) |
| "save this", "find in page", "new window", "bookmark this", "print this", "open the history", "show downloads", "developer tools", "tab 3", "last tab" | the shortcut every browser and most apps share |
| "launch firefox", "start the terminal", "quit Spotify", "could you please open the browser for me" | same as open and close: other verbs and polite words work too |
| "open YouTube", "open GitHub", "open Gmail" (16 well-known sites) | opens the site in your default browser, unless an app has that name |
| "open the terminal and files", "open firefox, spotify" | a bare app or site name after an open is another open; a name Vexo does not know goes to the AI |
| "open the terminal and go to workspace 3", "workspace 2, then fullscreen" | two to four of the commands above in one sentence, run in order with no AI. If a step fails, the AI takes over from there |
| "stop", "thank you", "that's all" | stops the AI and puts Vexo to sleep (no wake phrase needed) |
| "stop listening" / "start listening" | ignores commands / listens again |
| **anything else** ("reply to Sam and say I'm late") | the AI does it by looking at the screen |
| "Hey Vexo, no, open the other one" | while the AI works: replaces its task, and it knows what it was doing |

**When does the AI take the wheel?** Vexo drives as far as it can on your laptop, and only then hands over:

| You say | What happens |
|---|---|
| "open YouTube, then close the browser" | all fast commands: runs here in about a second, waiting for the page to open before it closes it, no AI |
| "open YouTube and play lofi" | opens YouTube here, then the AI gets only "play lofi" and is told what is already done |
| "reply to Sam and open the browser" | starts with something only the AI can do, so the AI gets the whole sentence |
| a fast command that fails ("close Spotify" when it is not open) | the AI takes over from that step, not from the start |
| "stop" | always handled here, never sent to the AI |

It waits for you to finish: 4 seconds after a sentence that stops mid-way ("search for ..."), half a second after a complete one.

## How fast is it?

| Step | Time |
|---|---|
| Speech to text on an NVIDIA GPU | about 0.05 s |
| The voice check | about 0.05 s |
| Speech to text on the CPU (`base.en` / `small.en`) | median 0.3 s / 0.9 s |
| A command Vexo runs itself, from the moment you stop talking | median **0.2 s** (130 commands) |
| A command the AI runs (Claude, sonnet), from the moment you stop talking | median **3.0 s**, slowest tenth 7.0 s (184 commands) |

One laptop (Omarchy, NVIDIA GPU), read from its own service log over three days of real use. The AI numbers include
tasks of many steps, so they are an average of easy and hard. Yours will differ: run
`journalctl --user -u vexo --no-pager | uv run python bench/latency.py` to get your own.
When the AI asks something, answer "yes" or "no". Before sending, deleting, paying or installing it asks first. Closing windows and apps never needs a question.

### Your own commands

Make a phrase run any program, instantly and with no AI. Put them in `~/.config/vexo/commands.toml`:

```toml
[commands]
"lock the screen" = "loginctl lock-session"
"night light" = ["hyprctl", "dispatch", "exec", "hyprsunset"]
```

Then say "Hey Vexo, lock the screen". The text form is split into words like a shell would, but no shell runs it (no pipes, no `&&`, no `$VARIABLES`):
use a list, or a small script, for anything more. Your commands win over the built-in ones with the same words, except "stop", "sleep" and the other ways
of telling Vexo you are done. A mistake in one entry skips that entry and shows in `vexo config` and `vexo doctor`. A file that other users can write to is refused, because these programs run as you. Check a phrase without running anything: `vexo say --dry-run lock the screen`. Restart Vexo after you edit the file.

## Choose your AI

| `provider =` | AI | Key variable | Status |
|---|---|---|---|
| `"claude"` (default) | Claude through your Claude plan and the Claude Code CLI | none, you sign in with `claude` | ✅ works, tested on a real desktop |
| `"openrouter"` | hundreds of models, some free | `OPENROUTER_API_KEY` | 🧪 new, tested against a fake server only |
| `"gemini"` | Google Gemini by API key (its OpenAI-compatible endpoint) | `GEMINI_API_KEY` | 🧪 new, address taken from Google's docs and forum, not tried live |
| `"ollama"` | a model on your own machine | none | 🧪 run for real with `qwen3-vl:4b-instruct` (`ollama pull qwen3-vl:4b-instruct`): it read the screen and answered in 1 to 2 s on an 8 GB GPU. Avoid the `qwen3-vl:4b` "thinking" build: 13 s and more per answer. Only three read-only questions were tried, not clicking |
| `"openai"` | OpenAI, or any OpenAI-compatible service (LM Studio, vLLM) with `openai_base_url` | `OPENAI_API_KEY` | 🧪 new, tested against a fake server only |
| Codex, Copilot | their own subscriptions | | 🔜 planned |

```toml
# ~/.config/vexo/config.toml
provider = "openrouter"
openai_model = "your/model-name"    # the model name your service uses
# openai_base_url = "..."           # only for a service without a preset
# openai_key_env = "MY_KEY_NAME"    # only to use another variable than the usual one
# openai_vision = false             # for models that cannot read images
```

Then `export OPENROUTER_API_KEY=...` (the variable in the table). Vexo reads the key from the environment and never writes it to a file. For
the always-on service, add it with `systemctl --user edit vexo` (`[Service]`, then `Environment=OPENROUTER_API_KEY=...`).
`vexo doctor` checks the model and the key. Models that cannot read screenshots, or call tools badly, click less accurately than Claude.
Free models allow few requests (OpenRouter: 20 a minute, 50 a day): enough to try Vexo, not to live in it.

## What leaves your laptop

| Stays on your laptop | Goes to the AI you chose |
|---|---|
| Your audio, always | The text of requests that need the AI |
| Speech to text, wake phrase, voice check | Screenshots, when the AI looks at the screen |
| Fast commands | Nothing else. No analytics, no telemetry, ever |

Audio is saved only if you start `vexo run --record` (in `~/.local/share/vexo/recordings/`, delete it when done). What you said is
logged only with `--debug`. The AI has no shell and no file tools, but it can type into an open terminal, and text on the screen could
try to trick it. Two things are locked in code (see the FAQ): the Delete key, and running a command in a terminal. Other risky actions are not yet,
so keep it away from anything you would not let a stranger type.

## What it runs on

- **Hyprland on Wayland with PipeWire.** Tested on Hyprland 0.57 with the Lua config (Omarchy 4.6). Older Hyprland is supported through a
  second command syntax chosen automatically, but only tested against a stand-in `hyprctl`.
- **Sway (new, experimental).** Window and workspace control works through `swaymsg`. It is tested against a real headless Sway in CI-style
  tests, but nobody has used it on a real Sway session yet. Vexo picks the compositor by itself; to force one, set `compositor = "sway"` in the config.
  GNOME and KDE are not supported yet.
- **CPU or NVIDIA GPU for speech.** Measured on a 20-core laptop: `base.en` about 0.3 s a sentence, `small.en` about 0.9 s on the CPU.
  Slower CPUs will be slower (not measured). AMD and Intel GPUs run in CPU mode.

## Roadmap

- [x] Fast local commands, wake phrase, voice check, stop word and stop key
- [x] The V overlay, a cursor that shows where the AI is about to click, steering a running task, your own rules in `~/.config/vexo/instructions.txt`
- [x] Claude and OpenAI-compatible AIs, `vexo doctor`, validated settings
- [x] `vexo setup` wizard and install script
- [x] A lock in code on the Delete key and on running a command in a terminal
- [x] Your own voice commands (`commands.toml`)
- [x] Sway support (built and tested on a headless Sway, not yet on a real session)
- [ ] AUR package
- [x] `vexo say --dry-run` shows what a fast command would do
- [ ] More locks (sending, paying)
- [ ] Codex, Copilot and Gemini adapters
- [ ] X11, niri, then GNOME and KDE (see [adding a compositor](docs/adding-a-compositor.md))
- [ ] A real demo video

## FAQ

**Is it always listening?** The microphone is read all the time, but only on your laptop. A sentence is turned into text locally, and
nothing goes anywhere unless it starts with the wake phrase and passes the voice check.

**Does it work offline?** The fast commands do. Anything that needs an AI needs the internet, unless you run a local model with Ollama or LM Studio.

**What does it cost?** Vexo is free and open source. The AI costs whatever your plan or API key costs; Claude through your Claude plan uses its limits.
Looking at the screen uses more of them than plain questions do.

**Why only Hyprland and Sway?** Moving windows and workspaces is different on every Wayland desktop, so each one needs its own backend.
Hyprland is done and Sway is built but new. X11 is next, then GNOME and KDE. Screenshots, typing and the AI part would already work on other desktops.

**Can it do something dangerous?** It can click and type like you can. The `Delete` key
is locked in code: they only work after you said "yes" to a question from the AI, and one yes unlocks one action, only for the window that was focused when you said it or that the question named, and only when the AI's question named the action ("Delete the draft?"). Closing a window or an app is not locked: an app asks about unsaved work itself.
The same goes for pressing Return in a terminal, so the AI can type a command but not run it without your yes (turn this off with `confirm_terminal_commands = false`). Sending, paying and installing are not locked yet:
Vexo cannot tell from a click or a key what will be sent, so for those the AI is only told to ask first.

## Settings and troubleshooting

<details>
<summary><b>All settings</b> (<code>~/.config/vexo/config.toml</code>, everything optional)</summary>

```toml
wake = "hey vexo"
window = 20.0            # seconds awake without the wake phrase
ask_window = 10.0        # seconds it waits for your answer to a question
silence = 0.3            # pause that ends a sentence
speech_model = "auto"    # small.en on a GPU or on battery, base.en on a CPU-only machine
speech_device = "auto"   # the GPU only while plugged in ("cuda" or "cpu" to force)
continue_wait = 4.0      # wait for the rest of a sentence that stops mid-way
hold = 0.5               # wait for more after a sentence for the AI (0 = send at once)
speaker_threshold = 0.35  # voice check to wake it; raise if other voices get through
short_wake_threshold = 0.3  # the same for "Hey Vexo" alone, which is a second of speech and scores lower
follow_up_threshold = 0.3  # voice check while awake
short_threshold = 0.2    # voice check for a reply of 3 words or fewer ("yes", "no"): one word embeds poorly
popups = false           # also send replies as desktop popups (the V already shows them)
show_heard = false       # a popup with what it heard after every command
provider = "claude"      # or openrouter, gemini, ollama, openai: see "Choose your AI"
claude_model = "sonnet"
show_marker = true       # draw a cursor that shows where the AI is about to click (Omarchy overlay)
attach_screen = false    # send a screenshot with each request: faster looks, more tokens
confirm_terminal_commands = true  # the AI needs your yes before it runs a command in a terminal
compositor = "auto"      # or "hyprland" or "sway", if the automatic choice is wrong
```

A mistake in this file never stops Vexo: the bad line is skipped, a warning is logged, and `vexo config` and `vexo doctor` show it.
Your own rules for the AI go in `~/.config/vexo/instructions.txt` (up to 2000 characters, and not writable by other users), for example "My browser is Zen."
</details>

<details>
<summary><b>Common problems</b></summary>

| You see | Why | Fix |
|---|---|---|
| `GPU unavailable, using the CPU` | The NVIDIA libraries are not installed. Vexo still works, a little slower (about 0.3 s with `base.en`, 0.9 s with `small.en` on a 20-core laptop). | Optional, about 2 GB: `./install.sh --gpu`, or `uv sync --extra gpu` in a clone of the repo. |
| It ignores you (`voice match 0.3x (ignored)` in the log) | Your voice scores below `speaker_threshold`, often with a different mic or a noisy room. | Run `vexo enroll` again in the same place you use it. It records normal, short and quiet speech, so quiet "Hey Vexo" scores like normal speech. Then run `vexo mic-check`: you say "Hey Vexo" ten times and it tells you how many woke it, what the speech model heard when it did not, and what to change. |
| "Hey Vexo" does nothing (`not for me: 'so snack'` in `vexo run --debug`) | The speech model wrote your "Hey Vexo" as other words, which depends on your voice and accent. | Run `vexo mic-check` and answer `y` when it asks to keep a spelling it misheard. `vexo enroll` does the same for spellings that come up twice. Your voice is still checked, so it does not open the door to others. |
| Other people can wake it | The threshold is too low. | Raise `speaker_threshold`, then `vexo enroll` again. |
| Clicks and keys do nothing | The `ydotool` daemon is not running. | `systemctl --user enable --now ydotool` (without systemd, start `ydotoold` with your init system) |
| No V on screen | The overlay is not installed or the shell has not loaded it. | `vexo install-overlay --now` (Omarchy only; elsewhere replies are desktop popups). |
| `vexo: the models are missing` | The speech or voice-check model was never downloaded (the service does not download). | `vexo download-models` |
| Mishears names (Vercel, Zsh) | The small speech models do not know rare words. | Say it as a command to the AI ("open the browser and go to vercel dot com"), or try `speech_model = "small.en"`. |

Still stuck? `vexo doctor --json` output helps a lot in a bug report.
</details>

<details>
<summary><b>Check and debug</b></summary>

```bash
vexo doctor          # is everything installed and working? says how to fix what is not
vexo mic-check       # say "Hey Vexo" 10 times: how often it wakes, why not, what to change
vexo completion bash # tab completion: bash, zsh or fish, e.g. vexo completion fish > ~/.config/fish/completions/vexo.fish
vexo doctor --json   # the same, for scripts and bug reports
vexo config          # the settings in use, and mistakes in your config file
vexo run --debug     # also log what you said (normally it is never logged)
journalctl --user -u vexo -f   # voice match score of each sentence, how long the AI took
```
</details>

## Contributing

Bug reports, testers on other setups and pull requests are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md) and
[docs/architecture.md](docs/architecture.md) (what each module does). Security problems: [SECURITY.md](SECURITY.md).

## Not affiliated

Vexo is not made by or connected to Anthropic, OpenAI, Google or GitHub. It uses their tools and APIs, which you set up with your own accounts.

## License

[MIT](LICENSE). The models Vexo downloads have their own licenses: see [THIRD_PARTY.md](THIRD_PARTY.md).
