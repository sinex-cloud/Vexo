"""One logger for Vexo. Lines read "vexo: ..." so the journal looks like the terminal.

What you say is never logged at the normal level, only with `vexo run --debug`."""

import logging
import sys

log = logging.getLogger("vexo")


class _Stderr(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        print(f"vexo: {record.getMessage()}", file=sys.stderr)  # looks sys.stderr up each time: redirection works


if not log.handlers:
    log.addHandler(_Stderr())
    log.setLevel(logging.INFO)
    log.propagate = False


def set_debug(on: bool = True) -> None:
    log.setLevel(logging.DEBUG if on else logging.INFO)


def debug_on() -> bool:
    return log.isEnabledFor(logging.DEBUG)
