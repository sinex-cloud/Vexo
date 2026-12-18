# Changelog

All notable changes are listed here. Format: [Keep a Changelog](https://keepachangelog.com), versions follow [SemVer](https://semver.org).

## [Unreleased]
- `install.sh`: installs the `vexo` command with `uv tool install` and lists missing system tools (never uses sudo). Dry run tested; the real install from GitHub is not yet tested on a clean machine.
- Short replies (3 words or fewer, such as "yes") get a softer voice check (`short_threshold`), because one word gives the voice model little to work on.
- `vexo run --debug` also shows speech that was ignored for lack of the wake phrase.
- Waking also works with "Okay Vexo", "OK Vexo", "Hello Vexo" and "Yo Vexo", and when Whisper hears the name as "alexo" (both found in real recordings).
- Models are downloaded only after you agree (`vexo setup`, `vexo download-models`); the service never downloads.
- `vexo install-overlay`: one command to install the V overlay; the plugin now ships inside the package.
- `vexo setup`: a guided first run (check, microphone, voice, AI choice, start at login).
- `vexo wake`: a key that makes Vexo listen without the wake phrase.
- Provider presets: `provider = "openrouter" | "gemini" | "ollama" | "openai"` with the usual address and key variable.
- Vexo learns: "remember that as ..." saves what the AI did; saying it again replays it with no AI. `vexo routines`.
- A lock in code on closing windows and close/delete shortcuts: only a yes to the AI's question unlocks one action, and only for the window that was focused when you said it.
- AI model choice: `provider` setting, `providers/` package, OpenAI-compatible adapter (OpenAI, OpenRouter, Ollama, LM Studio, vLLM), `vexo doctor` checks it.
- Production-readiness work: config validation, `vexo doctor`, friendly errors, install-service, both Hyprland syntaxes, tests regrouped by module.
