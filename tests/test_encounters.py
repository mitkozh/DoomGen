"""Monsters get stronger on the way, and players find enough against them."""

from __future__ import annotations

from collections import defaultdict
from itertools import pairwise

import pytest

from doomgen import (
    Area,
    Door,
    Encounters,
    EnoughAmmo,
    Exit,
    Key,
    Map,
    Opening,
    Part,
    Prim,
    Rooms,
    ScatteredThings,
    Thing,
    ThingFlags,
    ThingType,
    rect,
)
from doomgen.engine.tables import SUPPLIES, WEAPONS
from doomgen.engine.things import ALL_SKILLS, ENGINE_THINGS
from doomgen.parts.encounters import HEALTH_ITEMS
from doomgen.placement.arsenal import Arsenal

ROOMS = tuple(
    Area(name, rect(640 * number, 0, 640, 640))
    for number, name in enumerate(("start", "hall", "vault", "end"))
)
START = Thing("PLAYER1_START", -200, 0)
WAYS = tuple(Opening(a.name, b.name) for a, b in pairwise(ROOMS))


def make(*parts: Part, ways: tuple[Part, ...] = WAYS, seed: int = 0) -> Map:
    return Map((*ROOMS, *ways, START, Exit("end"), *parts), seed=seed)


def names_by_room(found: Map) -> dict[str, list[str]]:
    built = found.build()
    names = defaultdict(list)
    for thing in built.data.things:
        area = built.plan.area_at(thing.x, thing.y)
        names[area or ""].append(ENGINE_THINGS.actor(thing.type).name)
    return names


def health(names: list[str]) -> float:
    actors = [ENGINE_THINGS.find(name) for name in names]
    found = [actor.health for actor in actors if actor.is_monster]
    return sum(found) / max(len(found), 1)


def test_monsters_get_stronger_on_the_way():
    monsters = ("ZOMBIEMAN", "IMP", "DEMON", "BARON_OF_HELL")

    rooms = names_by_room(make(Encounters(30, monsters)))

    assert health(rooms["start"]) == 0
    assert 0 < health(rooms["hall"]) < health(rooms["vault"]) < health(rooms["end"])


def test_the_goal_can_be_another_room():
    rooms = names_by_room(make(Encounters(30, goal="hall")))

    assert health(rooms["hall"]) > health(rooms["end"])


def test_the_first_weapon_is_at_the_start():
    encounters = Encounters(10, weapons=("SHOTGUN", "CHAINGUN"))

    rooms = names_by_room(make(encounters))

    assert "Shotgun" in rooms["start"]
    assert "Chaingun" in rooms["hall"]


def test_supplies_are_on_the_way_and_not_in_another_branch():
    west = Area("west", rect(-640, 0, 640, 640))
    ways = Opening("start", "hall"), Opening("start", "west")
    demons = ScatteredThings("DEMON", "west", 8)

    rooms = names_by_room(
        Map((*ROOMS[:2], west, *ways, START, demons, Encounters(1, areas="hall")))
    )

    assert {*SUPPLIES, *WEAPONS}.isdisjoint({*rooms["hall"]} - {*HEALTH_ITEMS})


@pytest.mark.parametrize("seed", range(6))
def test_there_is_enough_ammo_before_every_door(seed):
    level = Map(
        (
            Rooms(rect(0, 0, 2048, 2048), links=Prim(), gap=64, locks=("RED", "BLUE")),
            ScatteredThings("PLAYER1_START", "room 0"),
            Encounters(25),
            EnoughAmmo(1.9),
            Exit("room 5"),
        ),
        seed=seed,
    )

    assert level.problems() == ()


def test_there_is_health_for_the_monsters():
    rooms = names_by_room(make(Encounters(20, healing=0.5)))

    names = [name for found in rooms.values() for name in found]
    actors = [ENGINE_THINGS.find(name) for name in names]
    needed = sum(actor.health for actor in actors if actor.is_monster) / 2
    healing = sum(
        SUPPLIES[name].amount
        for name in names
        if name in SUPPLIES and SUPPLIES[name].kind == "Health"
    )
    assert needed - SUPPLIES["Stimpack"].amount < healing <= needed


def test_monsters_from_other_parts_count_too():
    barons = ScatteredThings("BARON_OF_HELL", "vault", 3)

    assert [one.part for one in make(barons, EnoughAmmo()).problems()] == ["EnoughAmmo"]
    assert make(barons, Encounters(1), EnoughAmmo()).problems() == ()


def test_ammo_behind_a_door_does_not_help_before_it():
    ways = Opening("start", "hall"), Door("hall", "vault", lock="RED"), WAYS[2]
    demons = ScatteredThings("DEMON", "hall", 8)
    key = Key("RED", ("hall",))

    ammo = ScatteredThings("BOX_OF_BULLETS", "end", 9)
    behind = make(demons, key, ammo, EnoughAmmo(), ways=ways)
    before = make(
        demons,
        key,
        ScatteredThings("BOX_OF_BULLETS", "start", 9),
        EnoughAmmo(),
        ways=ways,
    )

    [problem] = behind.problems()
    assert "ammo for only 500 of 1200 damage" in problem.message
    assert before.problems() == ()


def test_every_skill_is_checked():
    imps = ScatteredThings("IMP", "hall", 20, flags=ThingFlags.HARD)
    easy = ScatteredThings("CLIP", "start", 20, flags=ThingFlags.EASY)
    friends = ScatteredThings(
        "CYBERDEMON", "hall", flags=ALL_SKILLS | ThingFlags.FRIENDLY
    )

    assert len(make(imps, easy, EnoughAmmo()).problems()) == 1
    assert make(friends, EnoughAmmo()).problems() == ()


@pytest.mark.parametrize("mode", [ThingFlags.COOPERATIVE, ThingFlags.DEATHMATCH])
def test_single_player_cannot_use_multiplayer_ammo(mode):
    baron = Thing("BARON_OF_HELL", 640, 0, flags=ALL_SKILLS | ThingFlags.SINGLE)
    box = Thing("BOX_OF_BULLETS", 0, 0, flags=ALL_SKILLS | mode)

    [problem] = make(baron, box, EnoughAmmo()).errors()
    assert "ammo for only 500 of 1000 damage" in problem.message
    assert not make(baron, box, Encounters(1)).errors()


def test_monsters_in_different_modes_do_not_share_a_budget():
    single = Thing("HELL_KNIGHT", 640, 0, flags=ALL_SKILLS | ThingFlags.SINGLE)
    coop = Thing("HELL_KNIGHT", 740, 0, flags=ALL_SKILLS | ThingFlags.COOPERATIVE)

    helper = Thing("PLAYER2_START", -100, 0)
    assert not make(helper, single, coop, EnoughAmmo()).errors()


def test_cooperative_games_need_their_own_ammo():
    other = Thing("PLAYER2_START", -100, 0)
    baron = Thing("BARON_OF_HELL", 640, 0, flags=ALL_SKILLS | ThingFlags.COOPERATIVE)
    box = Thing("BOX_OF_BULLETS", 0, 0, flags=ALL_SKILLS | ThingFlags.SINGLE)

    assert make(other, baron, box, EnoughAmmo()).errors()
    assert not make(other, baron, Thing("BOX_OF_BULLETS", 0, 0), EnoughAmmo()).errors()


def test_player_one_needs_ammo_if_it_is_only_in_cooperative_games():
    other = Thing("PLAYER2_START", -100, 0)
    baron = Thing("BARON_OF_HELL", 640, 0)
    box = Thing("BOX_OF_BULLETS", 0, 0, flags=ALL_SKILLS | ThingFlags.COOPERATIVE)

    [problem] = make(other, baron, box, EnoughAmmo()).errors()
    assert "ammo for only 500 of 1000 damage" in problem.message


@pytest.mark.parametrize(
    "kind, flags, alone",
    [
        ("CLIP", 0, False),
        ("STIMPACK", ThingFlags.SINGLE, False),
        ("GREEN_ARMOR", ThingFlags.SINGLE, False),
        ("CYBERDEMON", ThingFlags.SINGLE | ThingFlags.FRIENDLY, False),
        ("CLIP", ThingFlags.DEATHMATCH, False),
        ("CLIP", ThingFlags.SINGLE | ThingFlags.COOPERATIVE, False),
        ("BLUE_KEYCARD", ThingFlags.SINGLE, True),
        ("CHAINGUN", ThingFlags.SINGLE, True),
        ("CLIP", ThingFlags.COOPERATIVE, True),
        ("ZOMBIEMAN", ThingFlags.SINGLE, True),
    ],
)
def test_player_two_can_bring_the_ammo_unless_the_modes_differ(kind, flags, alone):
    ways = Opening("start", "hall"), Door("hall", "vault", lock="RED"), WAYS[2]
    baron = Thing("BARON_OF_HELL", 640, 0)
    other = Thing("PLAYER2_START", 1280, 0)
    box = Thing("BOX_OF_BULLETS", 1280, 100)
    key = Thing("RED_KEYCARD", 1280, -100)
    extra = Thing(kind, 0, 100, flags=ALL_SKILLS | flags)

    found = make(baron, other, box, key, extra, EnoughAmmo(), ways=ways).errors()

    assert any(problem.part == "EnoughAmmo" for problem in found) == alone


def test_deathmatch_starts_behind_a_door_need_no_ammo():
    ways = Opening("start", "hall"), Door("hall", "vault", lock="RED"), WAYS[2]
    key = Thing("RED_KEYCARD", 640, 100)
    box = Thing("BOX_OF_BULLETS", 640, -100)
    baron = Thing("BARON_OF_HELL", 1280, 0)
    start = Thing("DEATHMATCH_START", 1920, 150)

    assert not make(key, box, baron, start, EnoughAmmo(), ways=ways).errors()
    assert make(key, baron, start, EnoughAmmo(), ways=ways).errors()


@pytest.mark.parametrize("seed", range(8))
def test_deathmatch_starts_do_not_change_encounters(seed):
    ways = Opening("start", "hall"), Door("hall", "vault", lock="RED"), WAYS[2]
    parts = Key("RED", "hall"), Encounters(12)
    start = Thing("DEATHMATCH_START", 1920, 150)

    assert not make(*parts, start, ways=ways, seed=seed).errors()


def test_maps_only_for_deathmatch_need_ammo():
    start = Thing("DEATHMATCH_START", -200, 0)
    baron = Thing("BARON_OF_HELL", 640, 0)
    box = Thing("BOX_OF_BULLETS", 0, 0)
    parts = *ROOMS, *WAYS, start, Exit("end"), baron, EnoughAmmo()

    assert Map(parts).errors()
    assert not Map((*parts, box)).errors()


def test_ammo_is_checked_on_the_route_for_that_skill():
    ways = Opening("start", "hall"), Door("hall", "vault", lock="RED"), WAYS[2]
    key = Thing("RED_KEYCARD", 0, 0, flags=ThingFlags.EASY)
    baron = Thing("BARON_OF_HELL", 1280, 0, flags=ThingFlags.HARD)

    assert not make(key, baron, EnoughAmmo(), ways=ways).errors()
    easy = Thing("BARON_OF_HELL", 1280, 0, flags=ThingFlags.EASY)
    assert make(key, easy, EnoughAmmo(), ways=ways).errors()


@pytest.mark.parametrize(
    "part, message",
    [
        (Encounters(monsters=("CLIP",)), "CLIP is not a monster"),
        (Encounters(weapons=("CLIP",)), "CLIP is not a weapon with ammo"),
        (Encounters(goal="attic"), "unknown place 'attic'"),
        (Encounters(areas=("attic",)), "there is no area 'attic'"),
    ],
)
def test_mistakes_are_explained(part, message):
    assert message in [problem.message for problem in make(part).problems()]


def test_somebody_has_to_start():
    [problem, *_] = Map((*ROOMS, Encounters())).problems()

    assert problem.message == "nobody starts on the map"


def test_weapons_make_ammo_useful():
    arsenal = Arsenal(["Shell"])
    pistol_only = arsenal.damage
    arsenal.add("SuperShotgun")

    shells = SUPPLIES["Shell"].amount + WEAPONS["SuperShotgun"].given
    assert pistol_only == 500
    assert arsenal.damage == 500 + shells * 100


def test_all_supplies_can_be_placed():
    assert {*SUPPLIES} - {"MegasphereHealth"} <= {
        ENGINE_THINGS.actor(kind).name for kind in ThingType
    }
