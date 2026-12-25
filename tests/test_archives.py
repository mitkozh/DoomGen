"""Archives (`.pk3`) and what only GZDoom reads."""

from __future__ import annotations

import io
from zipfile import ZipFile

import pytest

from doomgen import Engine, Map, MapInfo, Resources, Thing, read_map, write_wad
from doomgen.engine.mapinfo import read_numbers
from doomgen.wad.file import InvalidWad, WadFile
from tests.helpers import make_wad
from tests.test_map import DEPOT, HALL, START, make
from tests.test_resources import png

RABBIT = """
version "4.0"
class Carrots : EventHandler { override void WorldTick() { } }
class Rabbit : DoomImp
{
    int hunger;
    Default { Radius 12; Health 10; +NOCLIP; }
    States { Spawn: TROO A 10 A_Look(); loop; }
    void Eat() { hunger = 0; }
}
class FastRabbit : Rabbit replaces Demon { Default { Speed 20; -NOCLIP; } }
extend class Rabbit { int age; }
"""
NUMBERS = "DoomEdNums { 30001 = Rabbit // brown\n }"


@pytest.fixture
def rabbits() -> Resources:
    lumps = {"MAPINFO": NUMBERS, "NOISE": b"\0\1"}
    return Resources(zscript=RABBIT, lumps=lumps, textures={"GRASS": png(64, 32)})


def files_in(path) -> set[str]:
    with ZipFile(path) as archive:
        return {*archive.namelist()}


def test_every_file_has_its_folder(tmp_path, rabbits):
    built = make(HALL, START, engine=Engine.GZDOOM, resources=rabbits).build()
    built.save(tmp_path / "map.pk3")

    assert files_in(tmp_path / "map.pk3") == {
        "maps/MAP01.wad",
        "textures/GRASS.png",
        "ZSCRIPT.lmp",
        "MAPINFO.lmp",
        "NOISE.lmp",
        "DOOMGEN.lmp",
    }


def test_titles_go_with_other_entries(tmp_path, rabbits):
    parts, info = (HALL, START), MapInfo(title="Burrow")
    plan = make(*parts, engine=Engine.GZDOOM, resources=rabbits, info=info)
    plan.build().save(tmp_path / "map.pk3")

    with ZipFile(tmp_path / "map.pk3") as archive:
        entries = archive.read("MAPINFO.lmp").decode()
    assert "30001 = Rabbit" in entries
    assert 'map MAP01 "Burrow"' in entries
    assert Map.from_wad(tmp_path / "map.pk3") == plan


def test_nothing_is_lost_on_the_way(tmp_path, rabbits):
    first = make(HALL, START, engine=Engine.GZDOOM, resources=rabbits)
    second = make(DEPOT, HALL, START, engine=Engine.GZDOOM, name="MAP02")
    assert write_wad(tmp_path / "both.pk3", [first.build(), second.build()])

    archive = WadFile.read(tmp_path / "both.pk3")
    assert Map.from_wad(tmp_path / "both.pk3") == first
    assert read_map(tmp_path / "both.pk3", "MAP02").sectors
    assert "ZNODES" in archive.maps["MAP02"] or "NODES" in archive.maps["MAP02"]
    assert WadFile.from_bytes(archive.to_archive()) == archive


def test_names_can_repeat(tmp_path):
    lumps = ("DECORATE", b"actor A {}"), ("DECORATE", b"actor B {}")
    wad = WadFile(lumps)
    wad.save(tmp_path / "actors.pk3")

    assert files_in(tmp_path / "actors.pk3") == {"resources.wad"}
    assert WadFile.read(tmp_path / "actors.pk3") == wad


def test_sprites_keep_their_names():
    wad = WadFile((("S_START", b""), ("VILE\\1", b"\0"), ("S_END", b"")))

    assert WadFile.from_bytes(wad.to_archive()) == wad


def test_archives_of_others():
    data = io.BytesIO()
    with ZipFile(data, "w") as archive:
        archive.writestr("Textures/Walls/Moss.png", png(8, 8))
        archive.writestr("docs/readme.txt", b"hello")
        archive.writestr("maps/map07.wad", make_wad({"MAP01": b"", "THINGS": b""}))
    resources = Resources(wads=(data.getvalue(),))

    assert resources.texture_names == {"MOSS"}
    assert [*WadFile.from_bytes(data.getvalue()).maps] == ["MAP07"]


def test_damaged_archives():
    with pytest.raises(InvalidWad, match="is not a whole archive"):
        WadFile.from_bytes(b"PK\3\4 and so on")


@pytest.mark.parametrize("engine", [Engine.BOOM, Engine.VANILLA])
def test_older_engines_need_a_wad(engine, tmp_path):
    built = make(HALL, START, engine=engine).build()

    with pytest.raises(ValueError, match="cannot read"):
        built.save(tmp_path / "map.pk3")


class TestZScript:
    def test_things_can_be_of_a_new_kind(self, rabbits):
        things = rabbits.things
        rabbit = things.actor(things.number("Rabbit"))

        assert things.number("Rabbit") == 30001
        assert (rabbit.radius, rabbit.health) == (12, 10)
        assert rabbit.is_monster and not rabbit.is_solid

    def test_numbers_may_share_a_line(self):
        entries = "DoomEdNums { 30001 = Ape, 1, 2 30002 = Bee -30003 = Cat }"

        assert read_numbers(entries) == [(30001, "Ape"), (30002, "Bee")]

    def test_other_classes_are_left_out(self, rabbits):
        assert {*rabbits.things.own} == {"Rabbit", "FastRabbit"}
        assert rabbits.things.find("Demon").name == "FastRabbit"

    def test_only_gzdoom_has_it(self, rabbits):
        parts = HALL, START, Thing("Rabbit", 0, 0)
        assert make(*parts, resources=rabbits, engine=Engine.GZDOOM).problems() == ()
        [problem] = make(*parts, resources=rabbits).problems()

        assert problem.message == "only GZDoom has ZScript"
