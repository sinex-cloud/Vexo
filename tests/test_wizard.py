"""`vexo setup`: what it asks, what it skips, and that it never goes on past a missing requirement."""

from vexo import doctor, wizard


def answers(*given):
    queue = list(given)
    return lambda prompt: queue.pop(0) if queue else ""


class Run:
    def __init__(self, *given, checks=None, enrolled=False, models=None):
        self.said, self.calls = [], []
        self.code = wizard.run(
            answers(*given), self.said.append, mic=lambda: self.calls.append("mic"), enroll=lambda: self.calls.append("enroll"),
            enrolled=lambda: enrolled, install=lambda: self.calls.append("install") or "service installed",
            checks=lambda: checks if checks is not None else [doctor.Check("python", doctor.OK, "3.12")], models=models)

    @property
    def text(self):
        return "\n".join(self.said)


def test_the_happy_path_asks_four_things_and_does_them():
    r = Run("y", "y", "claude", "y")
    assert r.code == 0 and r.calls == ["mic", "enroll", "install"] and "service installed" in r.text


def test_enter_alone_takes_the_defaults():
    r = Run()  # every answer is empty: yes, yes, claude, yes
    assert r.calls == ["mic", "enroll", "install"] and "Nothing to set up" in r.text


def test_everything_can_be_skipped():
    r = Run("n", "n", "claude", "n")
    assert r.calls == [] and "anyone can wake it" in r.text


def test_a_known_voice_is_not_recorded_again():
    r = Run("n", "claude", "n", enrolled=True)
    assert "enroll" not in r.calls and "your voice is enrolled" in r.text


def test_a_missing_requirement_stops_it_before_anything_is_changed():
    r = Run(checks=[doctor.Check("grim", doctor.FAIL, "not found", "sudo pacman -S grim"),
                    doctor.Check("x", doctor.WARN, "slow")])
    assert r.code == 1 and r.calls == [] and "sudo pacman -S grim" in r.text and "run `vexo setup` again" in r.text


def test_each_ai_gets_its_advice_and_a_typo_is_explained():
    assert 'provider = "openrouter"' in Run("n", "n", "OpenRouter", "n").text
    assert "GEMINI_API_KEY" in Run("n", "n", "gemini", "n").text
    assert "unknown choice 'gpt'" in Run("n", "n", "gpt", "n").text


def test_declined_models_stop_setup_before_anything_else():
    r = Run(models=lambda ask, say: False)
    assert r.code == 1 and r.calls == [] and "cannot listen without them" in r.text


def test_models_are_asked_about_after_the_system_check():
    asked = []
    r = Run("y", "y", "claude", "y", models=lambda ask, say: asked.append(1) or True)
    assert asked == [1] and r.code == 0
