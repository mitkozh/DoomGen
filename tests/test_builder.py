"""Builder pipeline: areas, connections, things, placement, and WAD output."""

from __future__ import annotations

import warnings

import pytest
from shapely.geometry import Point, box

from doomgen.abstraction.layout import ConnectionType
from doomgen.builder import ProceduralMapBuilder
from doomgen.utils.validation import validate_wad

from .helpers import build_wad, make_builder, map_lumps, two_room_builder, zdbsp_runs


def region(builder: ProceduralMapBuilder, area_id: str):
    return builder.get_area_region(area_id)


class TestAreas:
    def test_add_area_keeps_exact_shape(self):
        builder = make_builder()
        area_id = builder.add_area("hall", (0, 0, 256, 256))

        assert area_id == builder.name_to_id["hall"]
        assert region(builder, area_id).equals(box(-128, -128, 128, 128))

    def test_add_area_outside_bounds_warns(self):
        builder = make_builder()
        with pytest.warns(UserWarning, match="empty shape"):
            area_id = builder.add_area("void", (5000, 5000, 10, 10))

        assert region(builder, area_id).is_empty

    def test_claim_void_does_not_steal_space(self):
        builder = make_builder()
        first = builder.add_area("a", (0, 0, 256, 256))
        before = region(builder, first).area

        second = builder.add_area("b", (0, 0, 256, 256))

        assert region(builder, second).is_empty
        assert region(builder, first).area == before

    def test_overwrite_reclaims_space(self):
        builder = make_builder()
        first = builder.add_area("a", (0, 0, 256, 256))
        second = builder.add_area("b", (0, 0, 128, 128), mode="overwrite")

        assert region(builder, second).area == pytest.approx(128 * 128)
        assert region(builder, first).area == pytest.approx(256 * 256 - 128 * 128)

    def test_set_void_releases_space(self):
        builder = make_builder()
        area_id = builder.add_area("hall", (0, 0, 256, 256))
        builder.set_void((0, 0, 256, 256))

        assert region(builder, area_id).is_empty
        assert builder.get_random_point_in_area("hall") is None


class TestConnections:
    def test_corridor_links_distant_rooms(self):
        builder = make_builder()
        id_a = builder.add_area("a", (-300, 0, 128, 128))
        id_b = builder.add_area("b", (300, 0, 128, 128))

        corridor_id = builder.add_corridor("a", "b")

        assert corridor_id
        assert not region(builder, corridor_id).is_empty
        links = {(c.area_a_id, c.area_b_id) for c in builder.graph.connections}
        assert (id_a, corridor_id) in links
        assert (corridor_id, id_b) in links

    def test_corridor_missing_room_warns(self):
        builder = make_builder()
        with pytest.warns(UserWarning, match="no region"):
            assert builder.add_corridor("nope", "also-nope") == ""

    def test_boundary_needs_shared_edge(self):
        builder = make_builder()
        builder.add_area("a", (-300, 0, 128, 128))
        builder.add_area("b", (300, 0, 128, 128))

        with pytest.warns(UserWarning, match="No boundary"):
            assert builder.add_boundary("a", "b") == ""

    def test_boundary_creates_door_area(self):
        builder = two_room_builder()
        door_id = builder.add_boundary(
            "room_a", "room_b", name="door", connection_type=ConnectionType.DOOR
        )

        assert door_id == builder.name_to_id["door"]
        assert not region(builder, door_id).is_empty
        types = [c.type for c in builder.graph.connections]
        assert ConnectionType.DOOR in types

    def test_connect_adjacent_warns_when_separate(self):
        builder = make_builder()
        builder.add_area("a", (-300, 0, 128, 128))
        builder.add_area("b", (300, 0, 128, 128))

        with pytest.warns(UserWarning, match="not adjacent"):
            builder.connect_adjacent("a", "b")

    def test_connect_adjacent_silent(self):
        builder = make_builder()
        builder.add_area("a", (-300, 0, 128, 128))
        builder.add_area("b", (300, 0, 128, 128))

        with warnings.catch_warnings():
            warnings.simplefilter("error")
            builder.connect_adjacent("a", "b", silent=True)


class TestStairs:
    def test_stairs_interpolate_floor_heights(self):
        builder = make_builder()
        builder.add_area("low", (-300, 0, 128, 128), floor_height=0)
        builder.add_area("high", (300, 0, 128, 128), floor_height=128)

        step_ids = builder.add_stairs("low", "high", num_steps=4)

        assert len(step_ids) == 4
        heights = [builder.graph.get_area(s).config.floor_height for s in step_ids]
        assert heights == [26, 51, 77, 102]
        assert all(not region(builder, s).is_empty for s in step_ids)

    def test_stairs_missing_room_returns_empty(self):
        builder = make_builder()
        builder.add_area("low", (-300, 0, 128, 128))
        with pytest.warns(UserWarning, match="no region"):
            assert builder.add_stairs("low", "ghost") == []


class TestThings:
    def test_add_thing_defaults(self):
        builder = make_builder()
        builder.add_thing("PLAYER1_START", 10, 20)

        (thing,) = builder.things_to_add
        assert (thing["type"], thing["x"], thing["y"]) == ("PLAYER1_START", 10, 20)
        assert thing.get("angle", 0) == 0
        assert thing.get("flags", 7) == 7

    def test_build_resolves_thing_names(self, tmp_path):
        builder = make_builder()
        builder.add_area("hall", (0, 0, 256, 256))
        builder.add_thing("PLAYER1_START", 0, 0)
        builder.add_thing(2001, 10, 10)
        builder.add_thing("2001", 20, 20)
        built = builder.build(str(tmp_path / "things.wad"))

        assert [t["type"] for t in built.things] == [1, 2001, 2001]
        assert builder.map_data.things == []

    def test_unknown_thing_raises(self, tmp_path):
        builder = make_builder()
        builder.add_area("hall", (0, 0, 256, 256))
        builder.add_thing("NOT_A_THING", 0, 0)

        with pytest.raises(ValueError, match="Unknown thing type"):
            build_wad(builder, tmp_path / "thing.wad")


class TestPlacement:
    def test_random_point_lies_inside_area(self):
        builder = two_room_builder()
        point = builder.get_random_point_in_area("room_a")

        assert point is not None
        assert box(-256, -128, 0, 128).contains(Point(*point))

    def test_random_point_unknown_area_is_none(self):
        assert make_builder().get_random_point_in_area("ghost") is None

    def test_random_points_avoid_immediate_reuse(self):
        builder = make_builder()
        builder.add_area("hall", (0, 0, 512, 512))

        first = builder.get_random_point_in_area("hall")
        second = builder.get_random_point_in_area("hall")

        assert first is not None and second is not None
        assert first != second

    def test_centroid_near_room_center(self):
        builder = two_room_builder()
        x, y = builder.get_area_centroid("room_a")

        assert abs(x - -128) < 60
        assert abs(y - 0) < 60

    def test_centroid_unknown_area_is_none(self):
        assert make_builder().get_area_centroid("ghost") is None


class TestBuild:
    @pytest.mark.skipif(not zdbsp_runs(), reason="bundled ZDBSP cannot run here")
    def test_build_writes_valid_wad_with_nodes(self, tmp_path):
        builder = two_room_builder()
        builder.connect_adjacent("room_a", "room_b")
        builder.add_thing("PLAYER1_START", -128, 0)
        wad = build_wad(builder, tmp_path / "map.wad")

        assert wad.is_file()
        valid, issues = validate_wad(wad)
        assert valid, issues
        for lump in ("VERTEXES", "LINEDEFS", "SIDEDEFS", "SECTORS", "THINGS", "NODES"):
            assert lump in map_lumps(wad)

    def test_sector_count_matches_areas(self, tmp_path):
        builder = two_room_builder()
        built = builder.build(str(tmp_path / "map.wad"))

        assert len(built.sectors) == len(builder.graph.areas) == 2

    def test_build_is_deterministic(self, tmp_path):
        def build(seed: int) -> bytes:
            builder = make_builder(seed=seed)
            builder.add_area("hall", (0, 0, 256, 256))
            # Walls are exact, so only placement depends on the seed.
            builder.add_thing(
                "PLAYER1_START", *builder.get_random_point_in_area("hall")
            )
            return build_wad(builder, tmp_path / f"map_{seed}.wad").read_bytes()

        assert build(7) == build(7)
        assert build(7) != build(8)

    def test_build_without_zdbsp_warns_but_writes(self, tmp_path):
        builder = make_builder()
        builder.add_area("hall", (0, 0, 256, 256))

        with pytest.warns(UserWarning, match="ZDBSP not available"):
            builder.build(
                str(tmp_path / "nonodes.wad"), zdbsp_path="/nonexistent/zdbsp"
            )

        assert (tmp_path / "nonodes.wad").is_file()
