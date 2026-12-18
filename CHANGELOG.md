# Changelog

All notable changes are listed here. Format: [Keep a Changelog](https://keepachangelog.com), versions follow [SemVer](https://semver.org).

## [Unreleased]
- Vexo learns: "remember that as ..." saves what the AI did; saying it again replays it with no AI. `vexo routines`.
- A lock in code on closing windows and close/delete shortcuts: only a yes to the AI's question unlocks one action.
- AI model choice: `provider` setting, `providers/` package, OpenAI-compatible adapter (OpenAI, OpenRouter, Ollama, LM Studio, vLLM), `vexo doctor` checks it.
- Production-readiness work: config validation, `vexo doctor`, friendly errors, install-service, both Hyprland syntaxes, tests regrouped by module.
