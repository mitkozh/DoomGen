"""Maps that have to be the same file on every system."""

from __future__ import annotations

from hashlib import sha256

import pytest

from doomgen import (
    Area,
    Corridor,
    Door,
    Exact,
    Map,
    Obstacles,
    ScatteredThings,
    Voronoi,
    circle,
    rect,
    ring,
)
from tests.helpers import zdbsp_runs

PARTS = (
    Area("hall", circle(0, 0, 500)),
    Area("walk", ring(1400, 0, 300, 520, segments=30), floor=8),
    Area("vault", rect(0, 1100, 384, 300)),
    Corridor("hall", "walk"),
    Corridor("hall", "vault", name="path"),
    Door("vault", "path"),
    Obstacles("hall", 5, rotate=True),
    ScatteredThings("PLAYER1_START", "hall"),
    ScatteredThings("IMP", "walk", 12),
)


@pytest.mark.skipif(not zdbsp_runs(), reason="bundled ZDBSP cannot run here")
@pytest.mark.parametrize(
    "walls, digest",
    [(Exact(), "2ba9495e60131f13"), (Voronoi(2000), "53b8276c4e07d067")],
)
def test_a_seed_always_gives_the_same_file(walls, digest):
    wad = Map(PARTS, geometry=walls, seed=7).build().to_bytes()

    assert sha256(wad).hexdigest()[:16] == digest
