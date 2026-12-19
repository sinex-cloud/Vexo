# Security

Vexo listens to a microphone and can control a desktop, so please report problems privately.

## Report
Use GitHub's "Report a vulnerability" (private security advisory) on this repository. Do not open a public issue for a vulnerability.

## Scope and known limits
- Speech is turned into text on your machine. Only the text of requests Claude must handle (and screenshots it asks for) goes to Anthropic through your own `claude` login.
- The voice check is a convenience lock, not strong authentication: a recording of your voice could pass it.
- Text on the screen is untrusted. Claude is told to treat it as data, but a malicious page could still try to steer it. Keep Vexo awake only when you use it.
- Vexo never stores your voice, only a numeric voice print at `~/.local/share/vexo/voice.npy` and, if you use `--record`, the recordings you asked for.
- The data folder `~/.local/share/vexo` and the voice print are readable only by your user (mode 700 and 600). Anything running as your user can still read them.

## What is enforced in code, and what is only a request to the AI
Enforced in code (the AI cannot get around these by wording):
- The Delete key (with any modifiers) needs your "yes" to a question, once per action, for 60 seconds, only for the window that was focused when you said it or that the question named (focus follows the mouse, so the AI often focuses the window after you answer), and only if the question named the action (delete, run ...).
- Web addresses that Vexo opens from your words ("go to github.com", searches) are built by the code: https only, a fixed list of endings, no paths you speak, and the query is URL-encoded. They are opened with `xdg-open`, no shell.
- Pressing Return (or ctrl+j, ctrl+m) in a terminal, or typing a newline there, needs your yes the same way (setting `confirm_terminal_commands`).
- The AI has no shell and no file tools: the Claude adapter starts `claude` with its built-in tools off and only Vexo's tools allowed. The OpenAI-compatible adapter offers the same tools and no others.
- One tool call clicks at most 3 times, scrolls 50 steps and types 2000 characters. Workspace numbers are limited to 1 to 10.
- The OpenAI-compatible adapter never sends your API key over plain `http` to another machine.

Only asked of the AI in its prompt, not enforced: not typing passwords, asking before sending, paying or installing, and treating text on the screen as data. A page that tricks the model could still try these.
