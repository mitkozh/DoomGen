"""Monsters, textures and other files that a map brings along."""

from __future__ import annotations

import struct

import pytest

from doomgen import Area, Map, Resources, Style, Thing, write_wad
from doomgen.wad.file import WadFile
from tests.helpers import make_wad
from tests.test_map import HALL, START, make

RABBIT = """
// Something to hunt
actor Rabbit : DoomImp 30001
{
    Radius 12
    Height 40
    Health 10
    +NOCLIP
    States { Spawn: TROO A 10 A_Look loop }
}
actor FastRabbit : Rabbit replaces Demon { Speed 20 -NOCLIP }
"""


def png(width: int, height: int) -> bytes:
    """The start of an image, which holds its size."""
    header = struct.pack(">I4sII", 13, b"IHDR", width, height)
    return b"\x89PNG\r\n\x1a\n" + header


@pytest.fixture
def rabbits() -> Resources:
    return Resources(decorate=RABBIT)


def test_things_can_be_of_a_new_kind(rabbits):
    built = make(HALL, START, Thing("Rabbit", 0, 0), resources=rabbits).build()

    assert built.data.things[1].type == 30001


def test_new_kinds_inherit_what_they_do_not_change(rabbits):
    actor = rabbits.things.actor(rabbits.things.number("Rabbit"))

    assert (actor.radius, actor.height, actor.health) == (12, 40, 10)
    assert actor.is_monster and not actor.is_solid


def test_replaced_kinds_are_the_new_ones(rabbits):
    actor = rabbits.things.actor(rabbits.things.number("DEMON"))

    assert (actor.name, actor.speed, actor.radius) == ("FastRabbit", 20, 12)
    assert actor.is_solid


def test_unknown_parents_are_reported():
    with pytest.raises(ValueError, match="decorate: the actor 'Phantom' is unknown"):
        Resources(decorate="actor Ghost : Phantom 30002 {}")


def test_new_textures_are_known():
    resources = Resources(textures={"GRASS": png(64, 32)})
    style = Style("GRASS", "GRASS", "GRASS")

    meadow = Map(
        (Area("meadow", HALL.outline, style=style), START), resources=resources
    )

    assert meadow.problems() == ()


def test_everything_is_in_the_file(tmp_path, rabbits):
    resources = Resources(RABBIT, {"GRASS": png(64, 64)}, {"README": "Hunt rabbits."})

    make(HALL, START, resources=resources).build().save(tmp_path / "map.wad")

    lumps = WadFile.read(tmp_path / "map.wad").lumps
    names = [name for name, _ in lumps[:5]]
    assert names == ["README", "DECORATE", "TX_START", "GRASS", "TX_END"]
    assert dict(lumps)["DECORATE"].decode() == RABBIT


def test_resources_are_saved_with_the_map():
    resources = Resources(RABBIT, {"GRASS": png(8, 8)}, {"INFO": b"\xff\x00"})
    hunt = make(HALL, START, resources=resources)

    assert Map.from_json(hunt.to_json()) == hunt


def test_packs_are_copied_without_their_maps(tmp_path):
    listed = struct.pack("<ii", 1, 8) + b"MOSS\0\0\0\0"
    pack = {
        "TEXTURE1": listed,
        "F_START": b"",
        "MUD": b"flat",
        "F_END": b"",
        "DECORATE": RABBIT.encode(),
        "MAP01": b"",
        "THINGS": b"",
    }
    (tmp_path / "pack.wad").write_bytes(make_wad(pack))
    resources = Resources.from_wad(tmp_path / "pack.wad")
    swamp = Area("swamp", HALL.outline, style=Style("MUD", "MUD", "MOSS"))

    wild = Map((swamp, START, Thing("Rabbit", 0, 0)), resources=resources)

    assert wild.problems() == ()
    wild.build().save(tmp_path / "map.wad", nodes=False)
    names = [name for name, _ in WadFile.read(tmp_path / "map.wad").others]
    assert names == ["TEXTURE1", "F_START", "MUD", "F_END", "DECORATE", "DOOMGEN"]


@pytest.mark.parametrize(
    "settings, message",
    [
        (
            {"lumps": {"TOOLONGNAME": b""}},
            "lumps.TOOLONGNAME: expected a name of up to",
        ),
        (
            {"textures": {"small": png(8, 8)}},
            "textures.small: expected a name of up to",
        ),
        ({"textures": {"GRASS": b"GIF89a"}}, "textures.GRASS: is not a PNG image"),
        ({"wads": (b"JUNK",)}, "wads: file 0 is not a WAD"),
    ],
)
def test_impossible_resources(settings, message):
    with pytest.raises(ValueError, match=message):
        Resources(**settings)


class TestSeveralMaps:
    @staticmethod
    def lumps(tmp_path, *resources: Resources) -> list[tuple[str, bytes]]:
        maps = [
            make(HALL, START, resources=own, name=f"MAP{number:02}").build()
            for number, own in enumerate(resources, 1)
        ]
        write_wad(tmp_path / "maps.wad", maps)
        return list(WadFile.read(tmp_path / "maps.wad").lumps)

    def test_shared_files_are_written_once(self, rabbits, tmp_path):
        fox = Resources("actor Fox : Demon 30002 {}", {"ROCK": png(64, 64)})
        lumps = self.lumps(tmp_path, rabbits, fox, rabbits)
        [definitions] = [content for name, content in lumps if name == "DECORATE"]

        assert b"Rabbit" in definitions and b"Fox" in definitions
        assert [name for name, _ in lumps].count("ROCK") == 1

    @pytest.mark.parametrize(
        "other, message",
        [
            (Resources("actor Rabbit : Demon {}"), "actor rabbit"),
            (Resources("actor RABBIT : Demon {}"), "actor rabbit"),
            (Resources("actor Fox : Demon 30001 {}"), "actor 30001"),
            (Resources("actor Fox replaces Demon {}"), "actor demon"),
            (Resources(textures={"ROCK": png(8, 8)}), "different texture ROCK"),
        ],
    )
    def test_conflicts_are_errors(self, other, message, tmp_path):
        first = Resources(RABBIT, {"ROCK": png(64, 64)})

        with pytest.raises(ValueError, match=message):
            self.lumps(tmp_path, first, other)

    def test_every_map_needs_a_name(self, tmp_path):
        room = make(HALL, START).build()

        with pytest.raises(ValueError, match="every map needs a `name` of its own"):
            write_wad(tmp_path / "maps.wad", [room, room])


@pytest.mark.parametrize("name", ['"Red Rabbit"', "Red-Rabbit", "RedRabbit"])
def test_actors_can_have_unusual_names(name):
    resources = Resources(f"actor {name} : DoomImp 30001 {{ Radius 12 }}")

    assert resources.things.actor(30001).name == name.strip('"')


def test_properties_can_follow_the_states():
    text = 'actor Rock 30001 { Obituary "\\"}{" States { Spawn: ROCK A 1 } Radius 40 }'

    assert Resources(text).things.actor(30001).radius == 40


def test_a_replacement_can_be_replaced():
    things = Resources(
        "actor Rabbit : DoomImp replaces DoomImp { Radius 12 }\n"
        "actor Hare : Rabbit replaces Rabbit { Radius 16 }"
    ).things

    assert things.actor(things.number("IMP")).name == "Hare"


@pytest.mark.parametrize(
    "decorate, message",
    [
        ("actor A : B {} actor B : A {}", "'A' inherits from itself"),
        ("actor A { Radius .. }", "radius of the actor 'A' has to be a number"),
        ("actor A { Health 1.5 }", "health of the actor 'A' has to be a whole number"),
    ],
)
def test_mistakes_in_actors_are_explained(decorate, message):
    with pytest.raises(ValueError, match=message):
        Resources(decorate)
