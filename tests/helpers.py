"""Fakes shared by the tests that drive a Daemon."""

from vexo.daemon import Daemon


class DaemonRig:
    def __init__(self, reply="done", handled=True, submit=lambda f: f()):
        self.agent, self.notes, self.ran, self.now, self.timers = FakeAgent(reply), [], [], 0.0, []
        self.log = []  # lines for the terminal, not popups
        self.daemon = Daemon(self.agent, execute=lambda a: self.ran.append(a.name) or handled,
                             notify=self.notes.append, note=self.log.append, submit=submit, clock=lambda: self.now,
                             timer=lambda s, f: self.timers.append(FakeTimer(s, f)) or self.timers[-1])

    def hear(self, text, owner=True):
        self.daemon.hear(text, lambda follow_up=False: owner)


class FakeAgent:
    def __init__(self, reply="done"):
        self.reply, self.log = reply, []

    def ask(self, text):
        self.log.append(text)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply

    def stop(self):
        self.log.append("<stop>")

    def reset(self):
        self.log.append("<reset>")


class FakeTimer:
    def __init__(self, seconds, action):
        self.seconds, self.action, self.cancelled, self.daemon = seconds, action, False, False

    def start(self):
        pass

    def cancel(self):
        self.cancelled = True
