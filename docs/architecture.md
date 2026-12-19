# Architecture

Vexo listens to your microphone, decides if a sentence is for it, and either runs a fast local command or hands the sentence to an AI model that can see and control the desktop.

## The path of one sentence

    microphone (pw-record, 16 kHz)            audio.py
      -> speech detection (Silero VAD)        audio.py
      -> speech to text (faster-whisper)      speech.py     runs on this machine
      -> wake phrase + voice check            wake.py       "Hey Vexo", then your voice print
      -> Daemon decides what to do            daemon.py     wake / sleep / ask / stop / steer
           |-- fast command, no model         fastlane.py   about 0.2 s, runs through desktop.py
           '-- everything else -> the model   providers/     Claude CLI or any OpenAI-compatible API, both call tools.py
      -> what you see                         status.py     state file read by the overlay plugin

`runner.py` is the loop that connects these. `cli.py` is the `vexo` command. `__main__.py` only calls `cli.main`.

## Modules (src/vexo)

| Module | One job |
|---|---|
| `cli.py` | Parses `vexo <command>` and runs the one-shot commands (`say`, `once`, `mic`, `config`, `stop`). `build_parser()` is the one list of commands. |
| `runner.py` | The always-on loop behind `vexo run`: record a sentence, transcribe, join unfinished sentences, call the Daemon, show replies, reopen a lost microphone. |
| `daemon.py` | The state machine: muted, sleeping, listening, asking, working. Decides what is for Vexo, what is a fast command, what goes to the model, and handles stop and steering. No audio and no desktop code. |
| `wake.py` | Wake phrase matching, the voice check (sherpa-onnx speaker model), enrolling your voice. |
| `miccheck.py` | `vexo mic-check`: says how often "Hey Vexo" would wake it and why not, from your own voice scores. |
| `speech.py` | Speech to text, the noise filter, "is this sentence finished?", choosing GPU or CPU and the model. |
| `audio.py` | Microphone frames, speech detection, recording to disk with `--record`, microphone level check. |
| `fastlane.py` | Matches short commands ("scroll down", "workspace three", "open firefox") and runs them without a model. |
| `providers/` | The AI models. `base.py` is the shared prompt and the `Provider` interface; `claude_cli.py` keeps one Claude Code process running (your Claude plan); `openai_compat.py` talks to any OpenAI-compatible API and runs the tools itself; `__init__.create()` picks one from the `provider` setting. |
| `safety.py` | The lock on irreversible actions: the Daemon records your yes, the tools take it back out once to allow one delete. |
| `tools.py` | The MCP tools the model may call: screenshot, click, type, keys, windows, open app. |
| `desktop.py` | Every call that looks at or controls the desktop (`ydotool`, `wtype`, `grim`, `wpctl`). Window and workspace calls go to the compositor backend. |
| `compositor/` | One module per compositor (`hyprland.py`, `sway.py`) with the same functions: windows, focus, workspaces, close, fullscreen, cursor, and `window_op` for float, maximize, window cycling and next or previous workspace. `current()` picks one. |
| `completion.py` | `vexo completion`: bash, zsh and fish scripts written from the real parser. |
| `commands.py` | Your own voice commands from `commands.toml`: loading and checking. The fast lane matches and runs them. |
| `process.py` | The one place that runs outside programs, so tests can replace it. |
| `apps.py` | Finds apps by name from desktop entries. |
| `status.py` | Writes `$XDG_RUNTIME_DIR/vexo/state.json` for the overlay; detects whether the overlay is installed. |
| `config.py` | Settings with validation; unknown or wrong keys warn and fall back to defaults. |
| `doctor.py` | `vexo doctor`: checks tools, login, permissions, models, services. |
| `models.py` | The models Vexo downloads: which are missing, their size and source, and downloading only after you said yes. |
| `wizard.py` | `vexo setup`: the first-run guide. Logic only; the commands it runs are passed in, so it is tested without a microphone. |
| `plugin.py` | `vexo install-overlay`: copies the overlay into Omarchy's plugin folder and enables it. |
| `service.py` | `vexo install-service`: the systemd user service. |
| `log.py`, `errors.py` | One logger (what you say is logged only with `--debug`); errors that explain how to fix them. |

`src/vexo/overlay/` is the Omarchy/Quickshell plugin that draws the V (`overlay-plugin` in the repo root links to it; `plugin.py` installs it). `bench/` holds speed benchmarks. `tests/` mirrors the modules: `test_<module>.py` tests `<module>.py`; `helpers.py` holds the fakes shared by the Daemon tests.

## Rules the code follows

- **Local first.** Speech to text, the wake phrase, the voice check and fast commands run on your machine. Only requests that need a model leave it, and only to the model you chose.
- **A mistake never stops Vexo.** Bad config lines are skipped with a warning. A failed popup or overlay write is logged, not raised.
- **What you say is private.** Spoken text is logged only with `vexo run --debug`; audio is saved only with `--record`.
- **Ask before anything irreversible.** The Delete key and Return in a terminal are locked in code (`safety.py`): the tool refuses until you said yes to a question. Other risky actions (sending, paying) still rely on the model's instructions.
- **Interfaces appear with the second implementation.** The model interface (`providers/base.py`) exists since the second model was added. The desktop backend will become an interface when a second desktop is added, not before.
