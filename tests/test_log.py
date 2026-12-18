"""The one logger."""

from vexo import log


def test_log_writes_to_the_current_stderr(capsys):
    log.log.info("hello")
    assert capsys.readouterr().err == "vexo: hello\n"


def test_debug_is_off_by_default_and_toggles():
    assert not log.debug_on()
    log.set_debug(True)
    try:
        assert log.debug_on()
    finally:
        log.set_debug(False)
    assert not log.debug_on()
