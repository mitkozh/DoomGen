"""Parts that are defined outside of the library."""

from __future__ import annotations

from dataclasses import dataclass, replace

import pytest
from shapely.geometry import Point

from doomgen import Area, Map, Opening, Part, Passage, Style, rect
from doomgen.construction.areas import AreaConfig
from doomgen.construction.movement import Movement
from doomgen.construction.site import Site
from tests.test_map import DEPOT, HALL, START, make


@dataclass(frozen=True)
class Alarm(Part):
    """A red area behind a trigger line."""

    outside: str
    inside: str

    def shape(self, site: Site) -> None:
        site.reserve(self, "siren", Point(-300, 0).buffer(64), AreaConfig(8, 96))

    def connect(self, site: Site) -> None:
        site.link(self, self.outside, "siren")

    def check(self, site: Site, movement: Movement) -> None:
        if site.plan.config(self.inside).style.light_level > 160:
            site.warn(self, "the alarm is hard to see")

    def split(self, site: Site) -> None:
        corner = rect(-100, 200, 64, 64).intersection(site.plan.region(self.outside))
        site.inlay(self, "exit", self.outside, corner, AreaConfig(-8, 128))


def test_parts_can_use_every_hook():
    bright = replace(DEPOT, style=Style(light_level=200))
    alarmed = make(
        HALL, bright, Opening("hall", "depot"), START, Alarm("hall", "depot")
    )

    assert [problem.message for problem in alarmed.problems()] == [
        "the alarm is hard to see"
    ]
    with pytest.warns(match="hard to see"):
        data = alarmed.build().data
    assert Map.from_json(alarmed.to_json()) == alarmed
    assert {sector.floor_height for sector in data.sectors} == {0, 8, -8}


@dataclass(frozen=True)
class Slide(Passage):
    """A way down with steps that are too high to climb back up."""

    steps: int = 4

    def join(self, site: Site) -> None:
        route = site.route(self.start, self.end, 128)
        if route is None:
            site.error(self, "no way through")
            return
        left, bottom, right, top = route.polygon.bounds
        top_floor, ceiling = site.plan.config(self.start).floor, 256
        size = (right - left) / self.steps
        names = [f"{self.name}/{number}" for number in range(1, self.steps + 1)]
        for number, name in enumerate(names):
            x, y = left + size * (number + 0.5), (bottom + top) / 2
            config = AreaConfig(top_floor - 32 * number, ceiling)
            site.claim(self, name, rect(x, y, size, top - bottom), config)
        site.link(self, self.start, *names, self.end)


def test_a_new_passage_needs_no_changes_elsewhere():
    pool = Area("pool", rect(700, 0, 400, 400), floor=-128)
    tower = Area("tower", rect(-200, 0, 400, 400), floor=0)
    start = replace(START, x=-200)
    park = Map((tower, pool, Slide("tower", "pool"), start))

    assert park.problems() == ()
    assert "pool" in park.plan().reachable("tower")
    assert "tower" not in park.plan().reachable("pool")
    assert Map.from_json(park.to_json()) == park


def test_impossible_steps_of_a_new_passage_are_found():
    pool = Area("pool", rect(700, 0, 400, 400), floor=64)
    tower = Area("tower", rect(-200, 0, 400, 400), floor=0)
    broken = Map((tower, pool, Slide("tower", "pool"), replace(START, x=-200)))

    assert "a step of 160 units is too high to climb" in [
        problem.message for problem in broken.problems()
    ]
