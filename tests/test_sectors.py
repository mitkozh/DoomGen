"""Sector types of Doom and Boom, and what ZDoom calls them."""

from __future__ import annotations

import pytest

from doomgen.engine import SectorSpecial
from doomgen.engine.sectors import (
    from_zdoom,
    is_sector_type,
    sector_damage,
    to_zdoom,
    with_secret,
)

KNOWN = [number for number in range(2**12) if is_sector_type(number)]


def test_every_type_survives_a_trip_to_zdoom():
    for number in KNOWN:
        found = from_zdoom(to_zdoom(number))

        assert found is not None
        assert to_zdoom(found) == to_zdoom(number)


@pytest.mark.parametrize(
    "number, special",
    [(0x20, 0x100), (0x80, 0x400), (0x100, 0x800), (0x200, 0x1000), (0x87, 0x447)],
)
def test_boom_bits_move(number, special):
    assert to_zdoom(number) == special


@pytest.mark.parametrize("number", [6, 31, 0x29, 0x1000])
def test_unknown_types(number):
    assert not is_sector_type(number)


def test_types_that_only_zdoom_has():
    assert from_zdoom(115) is None


def test_secrets_keep_what_else_they_do():
    assert with_secret(0) == SectorSpecial.SECRET
    assert with_secret(SectorSpecial.SECRET) == SectorSpecial.SECRET
    assert to_zdoom(with_secret(SectorSpecial.FLICKER)) == 0x400 | 81


@pytest.mark.parametrize(
    "number, damage",
    [(0, 0), (SectorSpecial.DAMAGE_5, 5), (0x40, 10), (0x60 | 7, 20), (0x100, 0)],
)
def test_damage(number, damage):
    assert sector_damage(number) == damage
