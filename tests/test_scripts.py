"""Scripts as parts of a map."""

from __future__ import annotations

import re
from dataclasses import replace

import pytest
from shapely.geometry import box

from doomgen import (
    Action,
    Area,
    Door,
    Exit,
    InvalidValue,
    Map,
    Opening,
    ScatteredThings,
    Script,
    ScriptCode,
    ScriptType,
    ScriptVariable,
    SpawnSpots,
    Thing,
    VariableScope,
)
from doomgen.engine import SCRIPT_EVENTS
from doomgen.tools.acc import Acc
from tests.helpers import acc_runs

from .test_map import DEPOT, HALL, START, make

requires_acc = pytest.mark.skipif(not acc_runs(), reason="acc does not run here")

COUNTER = ScriptVariable("counter", initial=3)
REWARD = ScriptVariable("reward", scope=VariableScope.GLOBAL, index=0)
SCRIPTS = (
    Script(ScriptType.ENTER, "count(1);\nreward = counter * 1.0;"),
    ScriptCode("function void count(int more) { counter += more; }"),
    COUNTER,
    REWARD,
)


def problems(*parts) -> list[str]:
    return [str(problem) for problem in make(HALL, START, *parts).problems()]


@requires_acc
def test_map_contains_the_compiled_scripts():
    data = make(HALL, START, *SCRIPTS).build().data

    assert data.behavior and data.behavior[:3] == b"ACS"
    for line in ("int counter = 3;", "global int 0:reward;", "script 1 ENTER"):
        assert line in data.scripts


@requires_acc
def test_scripted_maps_have_all_actions():
    locked = Door("hall", "depot", action=Action("Door_LockedRaise", lock=2))

    data = make(HALL, DEPOT, START, locked, *SCRIPTS).build().data

    numbers = {line.special for line in data.linedefs}
    assert Action("Door_LockedRaise").number in numbers


def test_scripts_can_start_at_every_event_of_zdoom():
    """The others are for capture the flag in Skulltag."""
    others = {"CLOSED", "PICKUP", "BLUERETURN", "REDRETURN", "WHITERETURN"}
    events = {name.upper() for name in SCRIPT_EVENTS}

    assert set(ScriptType) - {ScriptType.VOID} == events - others


def test_scripts_survive_saving():
    scripted = make(HALL, START, *SCRIPTS)

    assert Map.from_json(scripted.to_json()) == scripted


def test_maps_without_scripts_do_not_need_acc(monkeypatch):
    monkeypatch.setattr(Acc, "find", lambda self: pytest.fail("acc was used"))

    assert make(HALL, START).build().data.behavior is None


@requires_acc
def test_mistakes_in_scripts_are_problems():
    [problem] = problems(Script(ScriptType.OPEN, "scroe = 1;"))

    assert problem.startswith("Scripts: acc failed: script.acs:5: scroe")
    assert ">     scroe =" in problem


@pytest.mark.parametrize(
    "parts, message",
    [
        (
            [Script(ScriptType.OPEN, "", 7), Script(ScriptType.ENTER, "", 7)],
            "Script 7 ENTER: there is already a script 7.",
        ),
        (
            [ScriptVariable("reward", scope=VariableScope.GLOBAL)],
            "ScriptVariable reward: global variable 'reward' must have an index.",
        ),
        (
            [ScriptVariable("wave", "int", 5, VariableScope.WORLD, 1)],
            "ScriptVariable wave: world variable 'wave' cannot have an initial value.",
        ),
    ],
)
def test_impossible_scripts(monkeypatch, parts, message):
    monkeypatch.setattr(Acc, "compile", lambda *_, **__: b"ACS")

    assert problems(*parts) == [message]


def test_missing_acc_is_a_problem(monkeypatch):
    monkeypatch.setattr(Acc, "own_copy", None)
    monkeypatch.setenv("PATH", "")

    [problem] = problems(Script(ScriptType.OPEN, "// needs acc"))

    assert problem.startswith("Scripts: acc is not available")
    assert "doomgen.tools install acc" in problem


class TestNumberedNames:
    CLOSE = "Door_Close(TAG_GATE[1], 16);"

    @staticmethod
    def gates(*names: str) -> list[Door]:
        """Doors one behind the other, with these tags."""
        rooms = [Area(f"r{i}", box(200 * i, 460, 200 * i + 200, 600)) for i in range(4)]
        doors = [
            Door(f"r{i}", f"r{i + 1}", action=None, tag=name)
            for i, name in enumerate(names)
        ]
        return [*rooms, *doors]

    @requires_acc
    def test_scripts_count_through_them(self):
        found = Map((*self.gates("gate 0", "gate 1"), Script("ENTER", self.CLOSE)))
        numbers = found._site.numbers["TAG"]

        assert f"int TAG_GATE[2] = {{{numbers['gate 0']}, {numbers['gate 1']}}};" in (
            found._site.script_source
        )
        assert not [str(p) for p in found.problems() if "acc" in str(p)]

    def test_gaps_give_no_row(self):
        numbers = Map(self.gates("gate 0", "gate 2"))._site.numbers["TAG"]

        assert numbers.rows == {}

    def test_other_scripts_have_no_rows(self):
        parts = *self.gates("gate 0"), Script("ENTER", "Delay(TAG_GATE_0);")

        assert "int TAG_GATE" not in Map(parts)._site.script_source

    def test_rows_have_the_order_of_the_map(self):
        names = "hgfedcba"
        areas = [
            Area(name, box(100 * i, 0, 100 * i + 100, 100), tag=f"{name} 0")
            for i, name in enumerate(names)
        ]
        uses = "".join(f"Delay(TAG_{name}[0]);" for name in names.upper())
        source = Map((*areas, Script("ENTER", uses)))._site.script_source

        assert re.findall(r"int TAG_(\w)\[", source) == [*names.upper()]

    def test_doors_of_a_row_count_as_opened(self):
        script = Script("ENTER", "Door_Open(TAG_GATE[0], 16);")
        start = Thing("PLAYER1_START", 60, 530)
        plan = Map((*self.gates("gate 0", "gate 1"), script, start)).plan()

        assert "r2" in plan.reachable("PLAYER1_START")


@requires_acc
def test_parts_that_measure_walks_can_add_new_ids():
    far = {"far_from": "PLAYER1_START", "distance": 64}
    parts = (
        Area("start", box(0, 0, 512, 512)),
        Area("goal", box(512, 0, 1024, 512), tag="goal"),
        Opening("start", "goal"),
        Thing("PLAYER1_START", 64, 64),
        Script("ENTER", "Thing_Activate(TID_SPOTS);"),
        ScatteredThings("SHOTGUN", "goal", **far),
        SpawnSpots("goal", 2, "spots", **far),
    )
    things = Map(parts).build().data.things

    assert len({thing.tid for thing in things} - {0}) == 2


def test_actions_start_scripts_that_exist():
    start = Exit("hall", action=Action("ACS_Execute", script=2))
    message = "there is no script 2 for its action"

    assert message in problems(start, Script("VOID", ""))[0]
    assert not any(message in text for text in problems(start, Script("VOID", "", 2)))


class TestFiles:
    @pytest.fixture
    def rules(self, tmp_path) -> ScriptCode:
        library = '#include "zcommon.acs"\n'
        score = "function int more(int n) { return n + STEP; }"
        (tmp_path / "score.acs").write_text(library + score)
        code = '#include "score.acs"\nscript 4 OPEN { print(i:more(1)); }'
        (tmp_path / "rules.acs").write_text(library + code)
        return ScriptCode.from_file(tmp_path / "rules.acs", {"STEP": 2})

    @requires_acc
    def test_files_can_include_others(self, rules):
        assert {*rules.files} == {"rules.acs", "score.acs"}
        assert not problems(rules)

    @requires_acc
    def test_mistakes_are_found_in_their_file(self, rules):
        files = {**rules.files, "score.acs": "\nfunction int more(int n) { retrn n; }"}

        [problem] = problems(replace(rules, files=files))

        assert problem.startswith("Scripts: acc failed: score.acs:2: ")

    def test_numbers_in_files_are_taken(self, rules):
        found = problems(rules, Script("ENTER", "", number=4))

        assert "Script 4 ENTER: there is already a script 4." in found

    def test_files_stay_in_one_folder(self):
        with pytest.raises(InvalidValue, match="files.../x: expected the name of a"):
            ScriptCode("", files={"../x": ""})
