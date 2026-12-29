"""Only whole shots count towards the damage players can do."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from doomgen.engine.tables import SUPPLIES, WEAPONS
from doomgen.parts.encounters import _choose_ammo
from doomgen.placement.arsenal import Arsenal


def test_zero_pickups_do_not_unlock_a_weapon():
    arsenal = Arsenal(["Shell"])
    arsenal.add("Shotgun", 0)

    assert arsenal.damage == Arsenal().damage
    assert "Shell" not in arsenal.useful_ammo()


def test_cells_only_help_when_they_complete_a_shot():
    arsenal = Arsenal(["BFG9000"])
    shot = WEAPONS["BFG9000"].damage

    assert arsenal.damage == Arsenal().damage + shot
    assert dict(arsenal.useful_ammo()["Cell"]) == {"CellPack": 2 * shot, "Cell": 0}

    arsenal.add("Cell")
    assert arsenal.damage == Arsenal().damage + shot
    assert dict(arsenal.useful_ammo()["Cell"]) == {"CellPack": 3 * shot, "Cell": shot}

    arsenal.add("Cell")
    assert arsenal.damage == Arsenal().damage + 2 * shot


def test_plasma_rifle_makes_better_use_of_all_the_cells():
    arsenal = Arsenal(["BFG9000", "Cell", "PlasmaRifle"])

    assert arsenal.damage == Arsenal().damage + 100 * WEAPONS["PlasmaRifle"].damage


def test_shared_shells_can_be_split_between_weapons(monkeypatch):
    monkeypatch.setitem(SUPPLIES, "Shell", replace(SUPPLIES["Shell"], amount=1))
    arsenal = Arsenal(["Shotgun", "SuperShotgun", "Shell"])

    assert arsenal.damage == Arsenal().damage + 8 * 200 + 70
    assert dict(arsenal.useful_ammo()["Shell"])["Shell"] == 200 - 70


@pytest.mark.parametrize("seed", range(6))
def test_planned_pickups_cover_the_target_without_changing_the_arsenal(seed):
    for cells in range(2):
        for extra in (0, 1, 225, 450, 901, 2250):
            arsenal = Arsenal(["BFG9000"])
            arsenal.add("Cell", cells)
            before = arsenal.damage
            needed = before + extra

            chosen = _choose_ammo(arsenal, needed, np.random.default_rng(seed))

            assert arsenal.damage == before
            assert bool(chosen) == bool(extra)
            for item, count in chosen.items():
                arsenal.add(item, count)
            units = 40 + (cells + chosen["Cell"]) * 20 + chosen["CellPack"] * 100
            bullets = 50 + chosen["Clip"] * 10 + chosen["ClipBox"] * 50
            assert arsenal.damage == (units // 40) * 450 + bullets * 10
            assert arsenal.damage >= needed
