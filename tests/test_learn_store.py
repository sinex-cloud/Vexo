"""Routines: which steps may be saved, saving, finding, forgetting."""

import pytest

from vexo.learn.store import Routines, normalize, steps_to_save


def step(tool, **args):
    return {"tool": tool, "args": args}


def test_stable_steps_are_kept_and_looking_is_dropped():
    steps, problem = steps_to_save([step("list_windows"), step("open_app", name="firefox"), step("screenshot"),
                                    step("press_keys", keys="ctrl+l"), step("type_text", text="github.com"),
                                    step("press_keys", keys="Return")])
    assert problem == "" and [s["tool"] for s in steps] == ["open_app", "press_keys", "type_text", "press_keys"]


@pytest.mark.parametrize("tool,args,word", [("click", {"x": 1, "y": 2}, "clicks"), ("close_window", {}, "closing"),
                                              ("focus_window", {"address": "0x1"}, "address"),
                                              ("press_keys", {"keys": "alt+F4"}, "close or delete"),
                                              ("teleport", {}, "teleport")])
def test_unstable_or_risky_steps_are_refused_with_a_reason(tool, args, word):
    steps, problem = steps_to_save([step("open_app", name="x"), step(tool, **args)])
    assert steps == [] and word in problem


def test_looking_only_is_nothing_to_remember():
    assert steps_to_save([step("screenshot")]) == ([], "That did not do anything I can remember.")


def test_save_find_forget(tmp_path):
    routines = Routines(tmp_path / "r.json")
    steps = [step("open_app", name="firefox")]
    assert routines.find("morning setup") is None
    routines.add("Morning setup", ["open my morning things"], steps)
    assert routines.find("morning setup") == steps
    assert routines.find("Open my morning things!") == steps  # the original sentence works too
    assert routines.find("morning set up") == steps  # close enough
    assert routines.find("evening setup") is None
    assert routines.forget("morning setup") is True and routines.find("morning setup") is None
    assert routines.forget("morning setup") is False


def test_a_one_word_name_must_match_exactly(tmp_path):
    routines = Routines(tmp_path / "r.json")
    routines.add("focus", [], [step("fullscreen")])
    assert routines.find("focus") and routines.find("focuss") is None


def test_saving_again_replaces(tmp_path):
    routines = Routines(tmp_path / "r.json")
    routines.add("work mode", [], [step("focus_workspace", number=1)])
    routines.add("Work Mode", [], [step("focus_workspace", number=2)])
    assert len(routines.all()) == 1 and routines.find("work mode")[0]["args"]["number"] == 2


@pytest.mark.parametrize("content", ["", "{not json", '{"routines": "x"}', '{"routines": [1, {"name": "a"}]}', '{"other": 1}'])
def test_a_damaged_file_means_no_routines_not_a_crash(tmp_path, content):
    path = tmp_path / "r.json"
    path.write_text(content)
    routines = Routines(path)
    assert routines.all() == [] and routines.find("anything") is None
    routines.add("work mode", [], [step("fullscreen")])  # and it can be written again
    assert routines.find("work mode")


def test_normalize():
    assert normalize("  Morning, SET-up!! ") == "morning set up"


def test_a_window_address_is_saved_as_the_app_it_belongs_to():
    from vexo.learn import store

    """Addresses change every time a window opens; the app (class) does not."""
    steps = [{"tool": "focus_window", "args": {"address": "0xab"}}, {"tool": "press_keys", "args": {"keys": "ctrl+t"}},
             {"tool": "focus_window", "args": {"address": "0xgone"}}]
    named = store.with_app_names(steps, [{"address": "0xab", "class": "brave-browser"}])
    assert named[0] == {"tool": "focus_app", "args": {"app": "brave-browser"}}
    assert named[1] == steps[1] and named[2] == steps[2]  # an address nobody knows stays as it is
    assert store.steps_to_save(named[:2]) == (named[:2], "")
    assert "address" in store.steps_to_save(named[2:])[1]
