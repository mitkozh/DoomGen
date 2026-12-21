"""Thing catalog: IDs and groupings the generators place on maps."""

from __future__ import annotations

import pytest

from doomgen.engine import ACTORS, FLATS, LOCKS, SKILLS, TEXTURES, THINGS, Texture
from doomgen.engine.names import actors, textures
from doomgen.engine.things import (
    BOSS_ENEMIES,
    EASY_ENEMIES,
    ENGINE_THINGS,
    HARD_ENEMIES,
    MEDIUM_ENEMIES,
    PLAYER_STARTS,
    ThingType,
)


class TestThingIds:
    def test_player_starts_are_1_to_4(self):
        assert [t.value for t in PLAYER_STARTS[:4]] == [1, 2, 3, 4]

    def test_numbers_are_those_of_doom(self):
        assert ThingType.SHOTGUN.value == 2001
        assert ThingType.ZOMBIEMAN.value == 3004
        assert ThingType.IMP.value == 3001
        assert ThingType.CYBERDEMON.value == 16

    def test_icon_of_sin_is_the_boss_not_its_spawner(self):
        assert ThingType.ICON_OF_SIN.value == 88
        assert ThingType.MONSTER_SPAWNER.value == 89

    def test_map_spot_for_acs_spawns(self):
        assert ThingType.MAP_SPOT.value == 9001


class TestGroupings:
    def test_difficulty_ladder_covers_distinct_sets(self):
        assert ThingType.IMP in EASY_ENEMIES
        assert ThingType.DEMON in MEDIUM_ENEMIES
        assert ThingType.REVENANT in HARD_ENEMIES
        assert ThingType.CYBERDEMON in BOSS_ENEMIES

    def test_every_monster_has_one_difficulty(self):
        graded = [*EASY_ENEMIES, *MEDIUM_ENEMIES, *HARD_ENEMIES, *BOSS_ENEMIES]
        monsters = {
            thing for thing in ThingType if ENGINE_THINGS.actor(thing).is_monster
        }
        assert len(graded) == len(monsters) and set(graded) == monsters


class TestEngineFacts:
    def test_things_can_be_named_by_class(self):
        assert ENGINE_THINGS.number("DoomImp") == ENGINE_THINGS.number("IMP") == 3001
        assert ENGINE_THINGS.number("ExplosiveBarrel") == 2035

    def test_monsters(self):
        imp = ACTORS["DoomImp"]
        assert (imp.health, imp.speed, imp.is_monster) == (60, 8, True)
        assert not ACTORS["DeadDoomImp"].is_monster

    def test_locks_name_keys_that_can_be_placed(self):
        assert LOCKS[1] == (("RedCard",),)
        assert LOCKS[130] == (("BlueCard", "BlueSkull"),)
        assert len(LOCKS[229]) == 3
        keys = {key for groups in LOCKS.values() for keys in groups for key in keys}
        assert {ThingType(THINGS[key]).name for key in keys} == {*actors("Key")}

    def test_skills(self):
        assert list(SKILLS) == [1, 2, 3, 4, 5]
        assert SKILLS[1].damage == 0.5
        assert SKILLS[5].has_fast_monsters and SKILLS[5].has_respawning_monsters

    def test_step_textures_exist_as_wall_and_as_flat(self):
        assert TEXTURES["BIGDOOR2"] == Texture(128, 128)
        assert TEXTURES["STEP1"] == Texture(32, 16)
        assert "STEP1" in FLATS


def test_names_can_be_listed():
    assert "LAVA1" in textures("floor") and "STARTAN3" in textures("wall")
    assert {"IMP", "CYBERDEMON"} <= {*actors("Monster")}
    assert "RED_KEYCARD" in actors("Key")
    with pytest.raises(ValueError, match="unknown group 'Monsters'; there are Ammo"):
        actors("Monsters")
