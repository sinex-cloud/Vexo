# Security

Vexo listens to a microphone and can control a desktop, so please report problems privately.

## Report
Use GitHub's "Report a vulnerability" (private security advisory) on this repository. Do not open a public issue for a vulnerability.

## Scope and known limits
- Speech is turned into text on your machine. Only the text of requests Claude must handle (and screenshots it asks for) goes to Anthropic through your own `claude` login.
- The voice check is a convenience lock, not strong authentication: a recording of your voice could pass it.
- Text on the screen is untrusted. Claude is told to treat it as data, but a malicious page could still try to steer it. Keep Vexo awake only when you use it.
- Vexo never stores your voice, only a numeric voice print at `~/.local/share/vexo/voice.npy` and, if you use `--record`, the recordings you asked for.
