"""Flags of lines and types of sectors."""

from __future__ import annotations

from doomgen.engine.specials import LinedefFlags, SectorSpecial


def test_flags_have_the_bits_of_doom():
    assert LinedefFlags.BLOCKING == 1
    assert LinedefFlags.TWO_SIDED == 4


def test_sector_types_have_the_numbers_of_doom():
    assert SectorSpecial.BLINK_HALF_SEC == 2
    assert SectorSpecial.DAMAGE_5 == 7
    assert SectorSpecial.SECRET == 9
    assert SectorSpecial.DAMAGE_20 == 16
