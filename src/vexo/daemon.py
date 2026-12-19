"""What happens to each sentence that is heard."""

import re
import threading
import time
from collections.abc import Callable

from vexo import desktop, fastlane, safety
from vexo.config import settings
from vexo.log import log
from vexo.wake import is_name_only, strip_wake


class AgentError(Exception):
    pass


def is_question(reply: str) -> bool:
    """A reply that ends in a question waits for an answer; one that only quotes a "?" does not."""
    return re.search(r"\?(?:\s*\([^)]*\))?\s*$", reply) is not None


def _with_done(request: str, done: list[str]) -> str:
    """What the AI is asked when Vexo already did the first part: the request, and what it must not repeat."""
    return f"{request} (Vexo already did: {', '.join(done)}.)" if done else request


def _in_background(job: Callable[[], None]) -> None:
    threading.Thread(target=job, daemon=True).start()


ANSWER_WORDS = 8  # while a question waits, longer speech without "Vexo" is not an answer


class Daemon:
    def __init__(self, agent, execute=fastlane.execute, notify=desktop.notify,
                 submit=_in_background, clock=time.monotonic, timer=threading.Timer, verbose=False,
                 publish=None, note=desktop.note, watch_windows=None, tell=None):
        self.agent, self.execute, self.notify = agent, execute, notify
        self.watch_windows = watch_windows  # called before an open in a chain; what it returns waits for the new window
        self.submit, self.clock, self.timer, self._timer = submit, clock, timer, None
        self.note = note  # a line for the terminal log; popups are for replies, questions and errors
        self.publish = publish  # publish(mode, seconds_left) shows the state, e.g. on the bar
        self.tell = tell  # tell(words): what Vexo just did itself, shown for a moment; the AI's own work is not told here
        self.verbose = verbose  # show speech that was ignored for lack of the wake phrase
        self._ended_at = None  # when the sentence being handled stopped, for the timing log
        self.question = ""  # the last question the AI asked: a yes unlocks something only if it named a risky action
        self.muted = self.busy = self.pending = False
        self.gen = 0  # which request is current; an older one that finishes late is dropped
        self.current = ""  # what Claude is working on
        self.open_until = float("-inf")  # until then no wake phrase is needed
        self.asked_at = float("-inf")

    def _keep_open(self, seconds: float | None = None) -> None:
        seconds = settings["window"] if seconds is None else seconds
        self.open_until = self.clock() + seconds
        self._cancel_timer()
        self._timer = self.timer(seconds, self._sleep)
        self._timer.daemon = True
        self._timer.start()

    def _cancel_timer(self) -> None:
        if self._timer:
            self._timer.cancel()
            self._timer = None

    def _sleep(self) -> None:
        """Tell the user when it stops listening without the wake word."""
        if not (self.busy or self.muted) and self.clock() >= self.open_until:
            self.note('Sleeping. Say "Hey Vexo" to wake me.')
        self._publish()

    def is_open(self) -> bool:
        return self.clock() <= self.open_until

    def mode(self) -> str:
        if self.muted:
            return "muted"
        if self.busy:
            return "working"
        if self.is_open():
            return "asking" if self.pending else "listening"
        return "sleeping"

    def _publish(self) -> None:
        if self.publish:
            mode = self.mode()
            self.publish(mode, max(0.0, self.open_until - self.clock()) if mode in ("listening", "asking") else 0.0)

    def hear(self, text: str, owner: Callable[[bool], bool], spoken_at: float | None = None,
             ended_at: float | None = None) -> None:
        try:
            self._hear(text, owner, spoken_at, ended_at)
        finally:
            self._publish()

    def _hear(self, text: str, owner: Callable[[bool], bool], spoken_at: float | None,
              ended_at: float | None) -> None:
        self._ended_at = ended_at
        spoken_at = self.clock() if spoken_at is None else spoken_at
        command = strip_wake(text)
        follow_up = spoken_at <= self.open_until  # once awake, your voice already opened the window
        if self.busy:  # "stop" always; otherwise only fast commands, with the phrase
            action = fastlane.match(text if command is None else command)
            if action and action.name == "stop":
                self._stop()
            elif command and owner(follow_up):
                self._handle(command)
            return
        if self.pending:
            if spoken_at < self.asked_at:  # said before the question was shown
                return
            if spoken_at > self.open_until:  # question never answered
                self.pending = False
                self.agent.reset()
        if command is None:
            if spoken_at > self.open_until:
                if self.verbose:
                    log.info(f"not for me: {text!r}")
                return
            command = text
            if self.pending and len(text.split()) > ANSWER_WORDS:  # an answer is short; this is a conversation
                if self.verbose:
                    log.info(f"not an answer: {text!r}")
                return
        if is_name_only(command):
            command = ""  # "Vexo, Vexo": calling it, not asking it
        # a short "stop" matches a voice poorly, and anyone saying it only puts it to sleep
        if self.is_open() and (a := fastlane.match(command)) and a.name == "stop":
            self._stop()
            return
        if not owner(follow_up):
            return
        if command:
            self._handle(command)
        else:
            self._keep_open()
            self.note("Listening")

    def _stop(self) -> None:
        self.gen += 1
        self.busy = False
        self._cancel_timer()
        self.pending = False
        self.open_until = float("-inf")
        self.agent.stop()
        safety.revoke()
        self.note("Stopped")

    def wake_now(self) -> None:
        """The wake shortcut: listen as if you had said "Vexo". Your voice is still checked."""
        if not self.muted:
            self._keep_open()
            self.note("Listening")
        self._publish()

    def stop_now(self) -> None:
        """The stop shortcut: same as saying stop."""
        self._stop()
        self._publish()

    def _handle(self, command: str) -> None:
        action = fastlane.match(command)
        name = action.name if action else None
        if self.muted and name != "unmute":
            return
        self._keep_open()
        if name == "stop":
            self._stop()
            return
        if name in ("mute", "unmute"):
            self.muted = name == "mute"
            self.note("Not listening" if self.muted else "Listening")
            return
        self.note(command)
        if settings["show_heard"]:
            self.notify(command)
        if action is None and (chain := fastlane.match_all(command)):
            command = self._run_chain(chain)
            if command is None:
                return
        if action:
            try:
                done = self.execute(action)
                if done:
                    if isinstance(done, str):  # a local answer, such as the time
                        self.notify(done)
                    else:
                        self._tell(action)
                    self._log_delay("done")
                    return
            except Exception as e:  # a failed command must not end the service
                self.notify(f"That failed: {e}")
                return
        if self.pending and safety.is_yes(command) and safety.question_unlocks(self.question):  # unlocks an irreversible action
            safety.approve(window=desktop.active_address(), question=self.question)
        asked = command
        if self.busy:  # steering: drop the old request, but tell Claude what it was
            asked = f'You were working on "{self.current}". The user interrupted and now says: {command}'
            self.agent.stop()
        self.gen += 1
        gen, self.current, self.busy = self.gen, command, True
        self._publish()
        ended_at = self._ended_at
        self.submit(lambda: self._ask(asked, ended_at, gen))

    def _run_chain(self, chain) -> str | None:
        """Runs the fast commands a sentence starts with, one after another. None when that was all of it; otherwise
        what the AI takes from here: the step that did not work and everything after it, or what was left over. The
        AI is told what was already done, so it never repeats it."""
        done_words = []
        for i, (action, words) in enumerate(chain.steps):
            more = i < len(chain.steps) - 1 or bool(chain.rest)  # something follows that needs what an open made
            try:
                wait = self.watch_windows() if action.name in ("open", "web") and more and self.watch_windows else None
                done = self.execute(action)
            except Exception as e:  # a failed command must not end the service
                self.notify(f"That failed: {e}")
                return None
            if not done:
                left = " and ".join([w for _, w in chain.steps[i:]] + ([chain.rest] if chain.rest else []))
                return _with_done(left, done_words)
            done_words.append(words.strip(" .!?,"))
            if isinstance(done, str):
                self.notify(done)
            else:
                self._tell(action)
            if wait:  # the next step, or the AI, needs what was just opened
                wait()
        if chain.rest:
            return _with_done(chain.rest, done_words)
        self._log_delay("done")
        return None

    def _tell(self, action) -> None:
        if self.tell:
            try:
                self.tell(fastlane.describe(action))
            except Exception as e:  # noqa: BLE001 - what is shown on screen must never break a command
                log.debug(f"could not show {action}: {e}")

    def _log_delay(self, what: str, ended_at: float | None = None) -> None:
        ended_at = self._ended_at if ended_at is None else ended_at
        if ended_at is not None:
            log.info(f"{what} {self.clock() - ended_at:.1f}s after you stopped")

    def _ask(self, command: str, ended_at: float | None, gen: int) -> None:
        ignored = False
        try:
            started = self.clock()
            reply = self.agent.ask(command)
            since = "" if ended_at is None else f" ({self.clock() - ended_at:.1f}s since you stopped)"
            log.info(f"the AI took {self.clock() - started:.1f}s{since}")
            if gen != self.gen:  # stopped or steered meanwhile
                return
            if reply.strip(" .!").upper() == "IGNORE":  # chatter: say nothing, keep waiting
                ignored = True
                return
            self.pending = is_question(reply)
            self.question = reply if self.pending else ""
            self.asked_at = self.clock()
            self.notify(reply)
        except AgentError as e:
            if gen == self.gen:
                self.notify(f"The assistant is unavailable: {e}")
        finally:
            if gen == self.gen:
                if not ignored:
                    self._keep_open(settings["ask_window"] if self.pending else None)
                self.busy = False
                self._publish()
