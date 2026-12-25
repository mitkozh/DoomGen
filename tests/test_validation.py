"""Wrong settings are found when a part is made or read, with their place."""

from __future__ import annotations

import copy
import json
import random
from collections.abc import Iterator
from typing import Any

import jsonschema
import pytest

from doomgen import (
    BSP,
    Area,
    Corridor,
    Door,
    Exit,
    Group,
    Key,
    Map,
    NoiseThreshold,
    Opening,
    Resources,
    Rooms,
    ScatteredThings,
    Script,
    Style,
    Thing,
    Trigger,
    rect,
)
from doomgen.storage import InvalidValue

ROOM = rect(0, 0, 256, 256)
SAVED = Map(
    (
        Area("hall", ROOM, style=Style(light_level=96)),
        Group(
            (
                Area("vault", rect(256, 0, 256, 256), floor=8),
                Door("hall", "vault", lock="RED", trigger=Trigger(repeats=True)),
            )
        ),
        Key("RED", areas=("hall",)),
        Exit("vault"),
        ScatteredThings("DEMON", "vault", 2),
        Script("OPEN", "Delay(35);"),
        Thing("PLAYER1_START", 0, 0),
    ),
    resources=Resources(lumps={"NOTES": "a text"}),
)


@pytest.mark.parametrize(
    "create, message",
    [
        (lambda: Area("hall", ROOM, floor="0"), "floor: expected a whole number"),
        (lambda: Area("hall", ROOM, floor=8.5), "floor: expected a whole number"),
        (lambda: Area("hall", ROOM, floor=40000), "floor: expected a whole number"),
        (lambda: Area("hall", [(0, 0)]), "outline: "),
        (lambda: Area(" ", ROOM), "name: expected a name"),
        (lambda: Corridor("a", "b", width=0), "width: expected a whole number"),
        (lambda: Style(light_level=300), "light_level: expected a whole number"),
        (lambda: Trigger("SMELL"), "activation: "),
        (
            lambda: Opening("a", "b", flags=0x200),
            "flags: expected a combination of LinedefFlags",
        ),
        (lambda: Thing("IMP", 0, 0, flags=-1), "flags: expected a combination"),
        (lambda: Map(("hall",)), r"parts\[0\]: expected"),
        (lambda: Map(engine="quake"), "engine: "),
    ],
)
def test_wrong_settings(create, message):
    with pytest.raises(InvalidValue, match=message):
        create()


@pytest.mark.parametrize(
    "place, value, message",
    [
        (("parts", 0), "hall", "parts[0]: expected"),
        (("parts", 1, "parts", 1, "width"), 0, "parts[1].parts[1].width: expected"),
        (("parts", 0, "colour"), 7, "parts[0].colour: unknown setting"),
        (("parts", 0, "style", "light_level"), None, "parts[0].style.light_level:"),
        (("parts", 0, "type"), "Part", "parts[0]: unknown type 'Part'"),
        (("seed",), "seven", "seed: expected a whole number"),
    ],
)
def test_mistakes_in_a_file_say_where_they_are(place, value, message):
    broken = json.loads(SAVED.to_json())
    target: Any = broken
    for step in place[:-1]:
        target = target[step]
    target[place[-1]] = value

    with pytest.raises(InvalidValue) as caught:
        Map.from_json(json.dumps(broken))

    assert str(caught.value).startswith(message)


def places(value: Any) -> Iterator[tuple[Any, Any]]:
    """Every object or list in a file, with every key that it has."""
    if isinstance(value, (dict, list)):
        for key in value if isinstance(value, dict) else range(len(value)):
            yield value, key
            yield from places(value[key])


@pytest.mark.parametrize("seed", range(8))
def test_random_mistakes_never_crash(seed):
    rng = random.Random(seed)
    junk = [None, True, -1, 0, 7.5, 1e300, "", "RED", [], [[]], {}, {"type": "Area"}]
    for _ in range(40):
        broken = copy.deepcopy(json.loads(SAVED.to_json()))
        for _ in range(rng.randint(1, 3)):
            target, key = rng.choice(list(places(broken)))
            if isinstance(target, dict) and rng.random() < 0.3:
                del target[key]
            else:
                target[key] = copy.deepcopy(rng.choice(junk))
        try:
            loaded = Map.from_json(json.dumps(broken))
        except InvalidValue as error:
            assert error.mistakes and all(message for _, message in error.mistakes)
        else:
            loaded.problems()


def test_a_schema_can_be_for_some_parts():
    schema = Map.json_schema([Area, Door])
    door = {"type": "Door", "start": "hall", "end": "vault"}
    exit = {"type": "Exit", "area": "vault"}

    assert len(json.dumps(schema)) < len(json.dumps(Map.json_schema())) / 2
    jsonschema.validate({"type": "Map", "parts": [door]}, schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"type": "Map", "parts": [exit]}, schema)


def test_a_short_schema_only_has_the_algorithms_in_it():
    with_none = Map.json_schema([Area, Thing])
    with_some = Map.json_schema([Area, Rooms, Thing, BSP, NoiseThreshold])

    assert "geometry" not in with_none["properties"]
    assert "geometry" not in with_none["$defs"]["Area"]["properties"]
    assert {"BSP", "NoiseThreshold"} <= with_some["$defs"].keys()
    assert "Voronoi" not in with_some["$defs"]
    assert "links" not in with_some["$defs"]["Rooms"]["properties"]
    assert "noise" not in with_some["$defs"]["NoiseThreshold"]["properties"]


def test_the_schema_accepts_saved_maps():
    schema = Map.json_schema()
    broken = json.loads(SAVED.to_json())
    broken["parts"][0]["style"]["light_level"] = 300

    jsonschema.validate(json.loads(SAVED.to_json()), schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(broken, schema)
