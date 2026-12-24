"""Maps survive a round trip through JSON."""

from __future__ import annotations

import json
import math
from dataclasses import replace

import pytest
from shapely.geometry import Point

from doomgen import (
    UDMF,
    Action,
    Activation,
    Area,
    Corridor,
    Door,
    Exact,
    Group,
    InvalidValue,
    Map,
    ScriptCode,
    Stairs,
    Style,
    Trigger,
    Voronoi,
)
from doomgen.storage import Storable, from_json, to_json
from tests.test_map import DEPOT, HALL, START, make


@pytest.fixture
def saved() -> Map:
    return make(
        HALL,
        Group((DEPOT, Door("hall", "depot", width=96, name="gate"))),
        Area("loft", Point(0, 900).buffer(64.5), 64, geometry=Exact()),
        Corridor("hall", "loft", style=Style(light_level=96)),
        Stairs("depot", "loft", steps=3),
        START,
        geometry=Voronoi(cells=300),
        seed=7,
    )


def test_round_trip_is_lossless(saved):
    assert Map.from_json(saved.to_json()) == saved


@pytest.mark.parametrize(
    "outline, message",
    [
        ({"rect": [0, 0, 64, 64]}, "outline.type: is missing; the shapes are rect,"),
        ({"type": "square"}, "outline.type: cannot be 'square'; the shapes are"),
        ({"type": "rect", "cx": 0}, "outline: is not a shape: .* missing 3 required"),
        ({"type": "circle", "cx": 0, "cy": 0, "r": 1e300}, "outline: only takes"),
        (
            {"type": "circle", "cx": 0, "cy": 0, "r": 9, "segments": 10**400},
            "only takes",
        ),
        ({"type": "Polygon", "coordinates": [[[math.inf, 0]]]}, "outline: only takes"),
    ],
)
def test_mistakes_in_shapes_are_explained(outline, message):
    part = {"type": "Area", "name": "hall", "outline": outline}

    with pytest.raises(InvalidValue, match=message):
        Map.from_json(json.dumps({"parts": [part]}))


def test_outline_holes_survive():
    ring = Point(0, 0).buffer(200).difference(Point(0, 0).buffer(80))

    area = from_json(to_json(Area("ring", ring)))

    assert area.outline.equals_exact(ring, 1e-6)


def test_actions_survive():
    door = Door(
        "hall",
        "depot",
        action=Action("Door_LockedRaise", lock=1),
        trigger=Trigger(Activation.WALK, repeats=True),
    )

    assert from_json(to_json(door)) == door


def test_decimals_stay_decimals():
    """Scripts tell 2 from 2.0."""
    code = from_json(to_json(ScriptCode("", {"STEP": 2, "SPEED": 2.0})))

    assert [*map(type, code.constants.values())] == [int, float]


def test_unknown_settings_are_rejected():
    with pytest.raises(
        ValueError, match="stpes: unknown setting. Did you mean 'steps'"
    ):
        from_json('{"type": "Stairs", "start": "a", "end": "b", "stpes": 3}')


def test_defaults_may_be_left_out():
    text = '{"type": "Stairs", "start": "hall", "end": "loft"}'

    assert from_json(text) == Stairs("hall", "loft")


def test_unknown_type_is_rejected(saved):
    text = saved.to_json().replace('"type": "Door"', '"type": "Dor"')

    with pytest.raises(
        ValueError,
        match=r"parts\[1\].parts\[1\]: unknown type 'Dor'. Did you mean 'Door'",
    ):
        Map.from_json(text)


def test_only_maps_load_as_maps():
    with pytest.raises(ValueError, match="expected a Map, got an Area"):
        Map.from_json(to_json(HALL))


def test_type_names_are_unique_across_modules():
    with pytest.raises(TypeError, match="doomgen.parts.doorways already defines Door"):
        type("Door", (Storable,), {"__module__": "elsewhere"})


def test_fields_cannot_hide_the_type_name():
    with pytest.raises(TypeError, match="Lift.type would hide"):
        type("Lift", (Storable,), {"__annotations__": {"type": str}})


def test_the_map_format_is_saved(saved):
    text_map = replace(saved, format=UDMF)

    assert Map.from_json(text_map.to_json()) == text_map
    assert text_map != saved
