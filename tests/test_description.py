"""What agents and language models learn about a map."""

from __future__ import annotations

import json
from xml.etree import ElementTree

import pytest

from doomgen import (
    Action,
    Area,
    Corridor,
    Damage,
    Door,
    Exit,
    Key,
    Map,
    ScriptCode,
    SpawnSpots,
    Switch,
    Thing,
    rect,
)

HALL = Area("hall", rect(0, 0, 512, 512), tag="floor")
VAULT = Area("vault", rect(1024, 0, 512, 512), 16, damage=Damage(5))
PARTS = (
    HALL,
    VAULT,
    Area("goal", rect(1024, 512, 512, 512), 16),
    Corridor("hall", "vault", name="path"),
    Door("path", "vault", lock="RED"),
    Door("vault", "goal", name="gate", action=None, tag="gate"),
    Switch("vault", (1024, -128), action=Action("Door_Open", tag="gate")),
    Exit("goal"),
    Key("RED"),
    Thing("PLAYER1_START", -100, 0),
    Thing("IMP", 1100, 100, angle=90, tid="guard"),
    SpawnSpots("hall", 3, tid="spots"),
)
CODE = ScriptCode("global int 0:reward, 7:goal_x;\nglobal int 8:goal_y;")


@pytest.fixture(scope="module")
def plan():
    return Map(PARTS, seed=4).plan()


@pytest.fixture(scope="module")
def description(plan):
    return plan.describe()


def test_it_can_be_saved(description):
    assert json.loads(json.dumps(description)) == description


def test_areas(description):
    hall, vault = description["areas"]["hall"], description["areas"]["vault"]

    assert (hall["center"], hall["size"]) == ([0, 0], 512 * 512)
    assert 480 * 480 < hall["walkable_size"] < 512 * 480
    assert (vault["floors"], vault["ceiling"], vault["damage"]) == ([16], 128, 5)
    [[need]] = description["areas"]["gate"]["needs"]
    assert (need["type"], need["text"]) == ("Started", "an action for gate")
    assert need["action"]["name"] == "Door_Open"
    assert description["bounds"] == [-256, -256, 1280, 768]


def test_things(plan, description):
    start, imp, *_, key = description["things"]

    assert (start["group"], start["area"]) == ("Start", "hall")
    assert start["distances"]["goal"] == round(plan.distance("PLAYER1_START", "goal"))
    assert (imp["kind"], imp["group"], imp["angle"]) == ("IMP", "Monster", 90)
    assert imp["tid"] == description["numbers"]["thing"]["guard"]
    assert (key["kind"], key["group"]) == ("RED_KEYCARD", "Key")


def test_the_order_of_keys_and_switches(description):
    first, second, third = description["progress"]

    assert first == {"areas": ["hall", "path"], "keys": ["RedCard"], "tags": []}
    assert "vault" in second["areas"] and second["tags"] == ["gate"]
    assert "goal" in third["areas"]


def test_python_finds_the_numbers_that_scripts_use(description):
    ids = [t["tid"] for t in description["things"] if t["kind"] == "MAP_SPOT"]
    first = description["numbers"]["thing"]["spots"]

    assert ids == [first, first + 1, first + 2]
    assert description["numbers"]["sector"].keys() == {"floor", "gate"}


def test_script_variables():
    description = Map((HALL, CODE)).plan().describe()

    assert description["variables"] == {"reward": 0, "goal_x": 7, "goal_y": 8}


def test_a_summary_has_the_order(plan):
    *_, first, second, third = str(plan).splitlines()

    assert first == "1. reach hall, path; find RedCard"
    assert second == "2. reach path-vault, vault; start actions for gate"
    assert third.startswith("3. reach gate, goal")


def test_a_summary_says_what_opens_doors(plan):
    lines = str(plan).splitlines()
    [door] = [line for line in lines if line.startswith("- path-vault:")]
    [gate] = [line for line in lines if line.startswith("- gate:")]

    assert "moves with the key for RED;" in door
    assert "moves with an action for gate;" in gate


def test_the_summary_names_what_is_out_of_reach():
    island = Area("island", rect(4000, 0, 256, 256))

    assert str(Map((*PARTS, island)).plan()).endswith("\nOut of reach: island")


def test_a_picture_names_everything(plan):
    picture = ElementTree.fromstring(plan.to_svg())
    names = {title.text for title in picture.iter("{http://www.w3.org/2000/svg}title")}

    assert {*plan.areas, "IMP", "RED_KEYCARD"} <= names
