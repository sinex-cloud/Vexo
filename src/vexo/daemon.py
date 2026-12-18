"""What happens to each sentence that is heard."""

import re
import threading
import time
from collections.abc import Callable
from typing import NamedTuple

from vexo import desktop, fastlane, safety
from vexo.config import settings
from vexo.learn.store import action_steps, steps_to_save, with_app_names
from vexo.log import log
from vexo.wake import strip_wake


class AgentError(Exception):
    pass


def is_question(reply: str) -> bool:
    """A reply that ends in a question waits for an answer; one that only quotes a "?" does not."""
    return re.search(r"\?(?:\s*\([^)]*\))?\s*$", reply) is not None


_ASKING = r"(?:(?:okay|ok|now|so|and|then|just|please|can you|could you|would you|will you|vexo|hey)\b[\s,.!]*)*"
_REMEMBER = re.compile(
    rf"^{_ASKING}(?:remember|save|learn|memorize|store) "
    r"(?P<what>all (?:of )?(?:that|this|it|these|those)|everything|the whole (?:thing|task|session)"
    r"|that|this|it|these|those|what (?:you|i) (?:just )?did)"
    r"(?: (?:task|steps?|routine|sequence|workflow))?(?: as| under| for| called| named)?\W*(?:(?:a|an|the) )?(?P<name>.*)$",
    re.I)
HISTORY_SECONDS = 900  # "remember all of this" covers what you did in the last 15 minutes


class Remember(NamedTuple):
    name: str
    everything: bool  # "all of this": every recent step, not only the last request


def remember_request(command: str) -> Remember | None:
    """"remember that as morning setup" -> Remember("morning setup", False); None for any other sentence.

    People say it in many ways ("can you remember this as a test routine"), so the request is matched loosely."""
    m = _REMEMBER.match(command.strip())
    if not m:
        return None
    what = m["what"].lower()
    return Remember(m["name"].strip(" .!?,"), what.startswith(("all", "everything", "the whole")))


def remember_name(command: str) -> str | None:
    """The name in a remember request ("" if it has none), None for any other sentence."""
    r = remember_request(command)
    return None if r is None else r.name


def _in_background(job: Callable[[], None]) -> None:
    threading.Thread(target=job, daemon=True).start()


ANSWER_WORDS = 8  # while a question waits, longer speech without "Vexo" is not an answer


class Daemon:
    def __init__(self, agent, execute=fastlane.execute, notify=desktop.notify,
                 submit=_in_background, clock=time.monotonic, timer=threading.Timer, verbose=False,
                 publish=None, note=desktop.note, routines=None, replay=None):
        self.agent, self.execute, self.notify = agent, execute, notify
        self.routines, self.replay = routines, replay  # saved tasks (Vexo learns) and how to run them: no AI
        self.history: list[tuple[float, str, list]] = []  # (when, what you asked, the steps it took): for "remember that as ..."
        self.submit, self.clock, self.timer, self._timer = submit, clock, timer, None
        self.note = note  # a line for the terminal log; popups are for replies, questions and errors
        self.publish = publish  # publish(mode, seconds_left) shows the state, e.g. on the bar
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
            self.note('Sleeping. Say "Vexo" to wake me.')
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
        if (to_remember := remember_request(command)) is not None:
            self._remember(*to_remember)
            return
        if action is None and (chain := fastlane.match_all(command)):
            command = self._run_chain(command, chain)
            if command is None:
                return
        if action:
            try:
                done = self.execute(action)
                if done:
                    if isinstance(done, str):  # a local answer, such as the time
                        self.notify(done)
                    self._record(command, action_steps(action))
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

    def _run_chain(self, request: str, chain: list) -> str | None:
        """Runs a sentence of fast commands one after another. None when all of it is done; otherwise what is left to
        do, starting at the step that did not work, which the AI then takes."""
        steps = []
        for i, (action, _) in enumerate(chain):
            try:
                done = self.execute(action)
            except Exception as e:  # a failed command must not end the service
                self.notify(f"That failed: {e}")
                return None
            if not done:
                return " and ".join(w for _, w in chain[i:])
            if isinstance(done, str):
                self.notify(done)
            steps += action_steps(action)
        self._record(request, steps)
        self._log_delay("done")
        return None

    def _record(self, request: str, steps: list) -> None:
        """Keeps what was just done, for a later "remember that as ..."."""
        now = self.clock()
        try:  # windows are known by an address that changes every time; the app they belong to stays
            steps = with_app_names(list(steps), desktop.windows()) if any(s["tool"] == "focus_window" for s in steps) else steps
        except Exception:  # noqa: BLE001 - without the window list the step is simply not remembered
            pass
        self.history = [h for h in self.history if now - h[0] <= HISTORY_SECONDS][-20:]
        self.history.append((now, request, list(steps)))

    def _remember(self, name: str, everything: bool = False) -> None:
        """"Remember that as morning setup" saves the last thing that was done; "all of this" saves the recent session."""
        if self.routines is None:
            self.notify("Vexo cannot learn tasks here.")
            return
        now = self.clock()
        recent = [h for h in self.history if now - h[0] <= HISTORY_SECONDS]
        if not recent:
            self.notify("There is nothing to remember yet.")
            return
        if not name:
            self.notify("Say a name: remember that as ...")
            return
        chosen = recent if everything else recent[-1:]
        steps, problem = steps_to_save([step for _, _, steps in chosen for step in steps])
        if problem:
            self.notify(problem)
            return
        self.routines.add(name, [] if everything else [chosen[0][1]], steps)
        self.history = []  # what was saved is not part of the next routine
        self.notify(f"Remembered as {name}. Say it and it runs, with no AI.")

    def _answer(self, command: str, gen: int) -> tuple[str, str]:
        """A saved routine runs on this laptop; anything else, or a routine that fails, goes to the AI."""
        steps = self.routines.find(command) if self.routines is not None else None
        if steps and self.replay:
            try:
                self.replay(steps, lambda: gen == self.gen)
                self._record(command, steps)
                return "Done.", "saved routine"
            except Exception as e:  # the screen is not as it was: let the AI do it
                log.warning(f"saved routine failed ({e}); asking the AI")
        reply = self.agent.ask(command)
        if gen == self.gen:
            self._record(self.current, getattr(self.agent, "steps", []))
        return reply, "the AI"

    def _log_delay(self, what: str, ended_at: float | None = None) -> None:
        ended_at = self._ended_at if ended_at is None else ended_at
        if ended_at is not None:
            log.info(f"{what} {self.clock() - ended_at:.1f}s after you stopped")

    def _ask(self, command: str, ended_at: float | None, gen: int) -> None:
        ignored = False
        try:
            started = self.clock()
            reply, how = self._answer(command, gen)
            since = "" if ended_at is None else f" ({self.clock() - ended_at:.1f}s since you stopped)"
            log.info(f"{how} took {self.clock() - started:.1f}s{since}")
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
