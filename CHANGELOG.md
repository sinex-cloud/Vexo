# Changelog

All notable changes are listed here. Format: [Keep a Changelog](https://keepachangelog.com), versions follow [SemVer](https://semver.org).

## [Unreleased]
- Fix: "open YouTube, then close the browser" went to the AI (slow) while the same two commands as separate sentences ran instantly. A sentence now runs its fast commands first and hands the AI only what is left, with a note of what was already done. After an open Vexo waits for the window or page to show before the next step, so "open ... then close ..." works in one sentence. Typing and searching right after an open still go to the AI, because the page may not be ready. Details in the README under "When does the AI take the wheel?".
- "Open the music player", "open the image editor" and similar: Vexo now also knows the kind each installed app says it is (the `GenericName` in its desktop file). If two apps share a kind, it leaves the choice to the AI.
- Only "Hey Vexo" wakes it (and the spellings of "hey" Whisper writes: hay, hei, hi). The name alone, "Okay Vexo", "Hello Vexo", "and Vexo" and "alexo" used to wake it, and did when you talked about Vexo or to someone else. A very quiet "hey" that Whisper hears as something else will not wake it: say it a little clearer, or re-run `vexo enroll`.
- Fix: saying "stop" right after a half sentence ("Hey Vexo, search for ...") cancels it. Before, the stop was joined to the sentence and sent to the AI, which started working, and you had to say stop again.
- "Close the browser", "switch to the browser" and "open the browser" now also find a site the AI opened as an app window, and "close Claude" finds a window by the app's name in its class. These used to fall through to the AI, which was slow. A window's title alone never closes anything.
- Closing a window or an app no longer needs a "yes": it was slow, and an app asks about unsaved work itself. The code lock now covers only the Delete key and Return in a terminal.
- Removed "Vexo learns" (saving a task and replaying it) before the first release. It did not work well enough to ship; the AI-free alternatives are the fast commands, chains and your own `commands.toml`. It may come back as a better design.
- Local model advice: with Ollama use `qwen3-vl:4b-instruct`, not `qwen3-vl:4b`. On an 8 GB laptop GPU the instruct build answered three read-only screen questions in 0.1 to 2.4 s; the thinking build took 13 s and more. Clicking with it was not tried.
- Faster: "open YouTube", "open GitHub", "open Gmail" and a few other well-known sites open in your default browser locally in about 0.1 s, with no AI. An app with the same name still wins. Only a fixed list of sites is known; anything else goes to the AI as before.
- Faster: a sentence of two to four fast commands, such as "open the terminal and go to workspace 3", now runs step by step on your laptop in about 0.4 s. It used to go to the AI, about 5 s. If a step fails, the AI takes over from that step. Chains never include stop, closing, or a command that acts on a window you just opened.
- Faster: "open the file manager" (also "file explorer", "web browser", "command line") now opens the default app locally in about 0.1 s. It used to go to the AI, about 4 s.
- `vexo doctor` is coloured on a terminal (green ok, yellow warn, red FAIL) and plain in a pipe or when `NO_COLOR` is set.
- The OpenAI-compatible adapter was run for real against a local model (Ollama, `qwen3-vl:4b`): tool calls and screenshots work. Answers took 9 to 16 s on an 8 GB laptop GPU, and the model misread a clock, so local small models are for trying out, not for daily use.
- `vexo status` shows whether Vexo is running, what it is doing, what it last said and which AI it uses.
- Click marker: with the Omarchy overlay, a cursor arrow in the V's colours glides onto the spot where the AI is about to click and presses, so you can see what it is doing. The real click follows 0.25 s later. Turn it off with `show_marker = false`. After updating, restart the shell once (`omarchy-restart-shell`) so it loads the new overlay.
- `./install.sh --gpu` installs the NVIDIA libraries too (about 2 GB); without it speech runs on the CPU. The install from GitHub and the first-run model download were run for real from a clean folder.
- New local commands (no AI, no tokens): "zoom in", "zoom out", "reset zoom", "volume 40", "switch to Firefox" (focuses an open app, never launches one), "take a screenshot", and instant answers to "what time is it", "what's the date" and "battery level".
- Faster: the wait after a sentence meant for the AI (`hold`) is now 0.5 s, down from 1.0 s. In real use, 1.1 s of the 3.2 s median between you stopping and the AI answering was this wait. If Vexo cuts you off in the middle of a long sentence, set `hold = 1.0`.
- Fix: a "yes" to a close question no longer needs repeating. Focus follows the mouse, so the AI focuses the window after you answer; the yes used to be good only for the window focused when you said it, so the close was refused and the question came back. A yes now also covers a window whose app or title the question named. More ways to say yes count: "close it", "delete that", "of course", "absolutely".
- `vexo say --dry-run "..."` shows what a fast command (or one of your own) would run, and runs nothing.
- Safety: a "yes" only unlocks closing, deleting or running a command when the AI's question named that action (close, delete, run ...). A yes to "Shall I continue?" no longer counts as permission for something else a moment later.
- One failed sentence (a transcription, voice-check or command error) is logged and listening goes on; only ten failures in a row stop the service, so systemd restarts it fresh.
- Your own voice commands: `~/.config/vexo/commands.toml` maps a phrase to a program, run instantly with no AI and no shell. "stop", "sleep" and the other done-phrases cannot be taken over.
- CI: read-only token, locked dependency install, a coverage floor of 88%, and Dependabot for dependencies and Actions. `SECURITY.md` now lists what is enforced in code and what is only a request to the AI.
- The systemd unit sets `NoNewPrivileges=yes` and escapes `%` and `$` in the Python path.
- Privacy: the data folder (`~/.local/share/vexo`, with your voice print and recordings) is now closed to other users of the machine (mode 700) and the voice print is mode 600. An older Vexo left the folder at 755 and the files at 644; the service fixes the folder when it starts.
- `vexo doctor` finds a ydotool daemon that was started without systemd.
- New fast commands (local, no AI): "next track", "previous song", "skip", "copy", "paste", "cut", "undo", "redo", "select all", "brightness up", "brightness down". In a terminal only copy and paste run, with the terminal keys, because ctrl+c and ctrl+z would stop the running program. Brightness never goes below 1.
- The OpenAI-compatible adapter refuses to send your API key over plain `http` to another machine (a local server is fine), and a model that sends a malformed tool call now gives a clear error instead of a crash.
- Safety: pressing Return (or ctrl+j, ctrl+m) in a terminal, or typing a newline there, needs your yes, like closing a window does. Setting: `confirm_terminal_commands` (default on).
- Safety: the closing-shortcut lock now holds whatever the order of the modifiers (`shift+ctrl+w` used to slip past it), and also covers `KP_Delete` and `ctrl+shift+Delete`.
- Tool limits: at most 3 clicks, 50 scroll steps and 2000 typed characters per call.
- Experimental Sway support: window and workspace control through `swaymsg`, chosen automatically (or set `compositor`). Tested against a real headless Sway, not yet on a real session. `vexo doctor` now reports which compositor it found and only warns when there is none.
- `install.sh`: installs the `vexo` command with `uv tool install` and lists missing system tools (never uses sudo). Dry run tested; the real install from GitHub is not yet tested on a clean machine.
- Short replies (3 words or fewer, such as "yes") get a softer voice check (`short_threshold`), because one word gives the voice model little to work on.
- `vexo run --debug` also shows speech that was ignored for lack of the wake phrase.
- `vexo enroll` now records short answers ("yes", "no", "stop") and quiet speech too. In a real test a print made only from normal speech missed 6 of 16 quiet "Hey Vexo"; with quiet samples added, the held-out quiet scores rose from a median of 0.42 to 0.57 (leave-one-out on that one session, so optimistic).
- Models are downloaded only after you agree (`vexo setup`, `vexo download-models`); the service never downloads.
- `vexo install-overlay`: one command to install the V overlay; the plugin now ships inside the package.
- `vexo setup`: a guided first run (check, microphone, voice, AI choice, start at login).
- `vexo wake`: a key that makes Vexo listen without the wake phrase.
- Provider presets: `provider = "openrouter" | "gemini" | "ollama" | "openai"` with the usual address and key variable.
- A lock in code on closing windows and close/delete shortcuts: only a yes to the AI's question unlocks one action, and only for the window that was focused when you said it.
- AI model choice: `provider` setting, `providers/` package, OpenAI-compatible adapter (OpenAI, OpenRouter, Ollama, LM Studio, vLLM), `vexo doctor` checks it.
- Production-readiness work: config validation, `vexo doctor`, friendly errors, install-service, both Hyprland syntaxes, tests regrouped by module.
