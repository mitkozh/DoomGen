"""Adding parts that depend on earlier ones."""

from __future__ import annotations

from dataclasses import fields

from doomgen import (
    Area,
    Corridor,
    Map,
    ProceduralMapBuilder,
    Thing,
    Voronoi,
    circle,
)
from doomgen.map.builder import MapSettings


def test_parts_can_depend_on_the_map_so_far():
    builder = ProceduralMapBuilder(seed=5, geometry=Voronoi())
    builder.add(Area("hub", circle(0, 0, 300)), Thing("PLAYER1_START", 0, 0))
    for x, y in builder.plan().spots("hub", 3):
        builder.add(Thing("MEDIKIT", x, y))
    builder.add(Area("lab", circle(900, 0, 200)), Corridor("hub", "lab"))

    finished = builder.map()

    assert builder.problems() == ()
    assert finished == Map(finished.parts, seed=5, geometry=Voronoi())
    assert len(builder.build().data.things) == 4


def test_the_builder_knows_every_setting_of_a_map():
    settings = {field.name for field in fields(Map)} - {"parts"}

    assert MapSettings.__annotations__.keys() == settings
