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

    def test_invalid_area_mode_does_not_mutate_builder(self):
        builder = make_builder()
        first_id = builder.add_area("a", (0, 0, 256, 256))

        with pytest.raises(ValueError, match="Unknown area mode"):
            builder.add_area("a", (0, 0, 128, 128), mode="bogus")  # type: ignore[arg-type]

        assert len(builder.graph.areas) == 1
        assert builder.name_to_id["a"] == first_id
        assert region(builder, "a").area == pytest.approx(256 * 256)

    def test_positional_seed_is_rejected(self):
        with pytest.raises(TypeError):
            ProceduralMapBuilder((-512, -512, 512, 512), 2000)  # type: ignore[misc]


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

    def test_corridor_width_at_player_diameter_is_rejected(self):
        builder = make_builder()
        builder.add_area("a", (-320, 0, 256, 256))
        builder.add_area("b", (320, 0, 256, 256))

        with pytest.raises(ValueError, match="must exceed the player diameter"):
            builder.add_corridor("a", "b", width=32)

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

        with pytest.warns(UserWarning, match="MAX_STEP_HEIGHT"):
            step_ids = builder.add_stairs("low", "high", num_steps=4)

        assert len(step_ids) == 4
        heights = [builder.graph.get_area(s).config.floor_height for s in step_ids]
        assert heights == [26, 51, 77, 102]
        assert all(not region(builder, s).is_empty for s in step_ids)

    def test_short_stairs_keep_portals_and_reduce_excessive_steps(self):
        builder = ProceduralMapBuilder(seed=1)
        builder.add_area("a", (-64, 0, 128, 128), floor_height=0)
        builder.add_area("b", (68, 0, 128, 128), floor_height=64)

        steps = builder.add_stairs("a", "b", num_steps=4)
        assert len(steps) == 4
        assert all(region(builder, s).area > 0 for s in steps)
        edges = builder.layout.edges_for_translation(builder.graph)
        assert not any(e["type"] == "solid" for e in edges)

        tight = ProceduralMapBuilder(seed=1)
        tight.add_area("a", (-64, 0, 128, 128), floor_height=0)
        tight.add_area("b", (66, 0, 128, 128), floor_height=48)
        with pytest.warns(UserWarning, match="Reducing steps"):
            reduced = tight.add_stairs("a", "b", num_steps=4)
        assert 1 <= len(reduced) < 4
        assert all(region(tight, s).area > 0 for s in reduced)
        edges_tight = tight.layout.edges_for_translation(tight.graph)
        assert not any(e["type"] == "solid" for e in edges_tight)

    def test_bent_stairs_remain_navigable_or_reduce(self):
        from doomgen.placement.nav_graph import is_navigable

        builder = ProceduralMapBuilder(seed=1)
        a = builder.add_area("a", (0, 0, 128, 128))
        z = builder.add_area(
            "b", (160, 100, 128, 128), floor_height=64, ceiling_height=192
        )
        with pytest.warns(UserWarning, match="Reducing steps"):
            steps = builder.add_stairs("a", "b", num_steps=4, width=40)
        assert 1 <= len(steps) < 4
        nav = builder.nav_graph([a, *steps, z], spacing=8, clearance=16)
        assert nav.free.geom_type == "Polygon"
        assert is_navigable(nav, [(0, 0), (160, 100)])

    def test_blocked_endpoint_stairs_are_rejected(self):
        builder = ProceduralMapBuilder(seed=1)
        builder.add_area("a", (0, 0, 128, 128))
        builder.add_area("b", (300, 0, 128, 128), floor_height=64, ceiling_height=192)
        builder.add_area("pillar", (45, 0, 16, 100), mode="overwrite")

        with pytest.warns(UserWarning, match="Could not slice"):
            assert builder.add_stairs("a", "b", num_steps=4, width=40) == []

        narrow = ProceduralMapBuilder(seed=1)
        narrow.add_area("a", (0, 0, 8, 128))
        narrow.add_area("b", (300, 0, 128, 128), floor_height=64, ceiling_height=192)
        with pytest.warns(UserWarning, match="Could not slice"):
            assert narrow.add_stairs("a", "b", num_steps=4, width=40) == []

    def test_excessive_bent_stair_search_is_subquadratic(self, monkeypatch):
        import doomgen.builder as builder_mod

        real_slice = builder_mod.slice_route
        requested_slices = 0

        def counting_slice(route, region_a, num_steps, region_b=None):
            nonlocal requested_slices
            requested_slices += int(num_steps)
            return real_slice(route, region_a, num_steps, region_b)

        monkeypatch.setattr(builder_mod, "slice_route", counting_slice)

        builder = ProceduralMapBuilder(seed=1)
        builder.add_area("a", (0, 0, 128, 128))
        builder.add_area("b", (300, 100, 128, 128), floor_height=64, ceiling_height=192)
        with pytest.warns(UserWarning, match="Reducing steps"):
            steps = builder.add_stairs("a", "b", num_steps=128, width=40)
        assert len(steps) >= 1
        assert requested_slices <= 6 * 128

    def test_large_bend_probes_nearby_counts_before_binary_search(self):
        builder = ProceduralMapBuilder(seed=1)
        builder.add_area("a", (0, 0, 400, 400), floor_height=0, ceiling_height=728)
        builder.add_area(
            "b", (1200, 900, 400, 400), floor_height=600, ceiling_height=728
        )
        builder.add_area("c", (600, 0, 100, 1200))

        with pytest.warns(UserWarning, match="Reducing steps"):
            steps = builder.add_stairs("a", "b", num_steps=120, width=64)
        assert len(steps) == 117

    def test_nearby_stair_probes_do_not_starve_climbable_rescue(self):
        builder = ProceduralMapBuilder(seed=1)
        builder.add_area("a", (0, 0, 400, 400), floor_height=0, ceiling_height=728)
        builder.add_area(
            "b", (900, 300, 400, 400), floor_height=600, ceiling_height=728
        )
        builder.add_area("c", (500, 400, 80, 600))

        with pytest.warns(UserWarning, match="Reducing steps"):
            steps = builder.add_stairs("a", "b", num_steps=160, width=64)
        assert len(steps) >= 31
        heights = [
            0,
            *(builder.graph.get_area(s).config.floor_height for s in steps),
            600,
        ]
        assert max(b - a for a, b in zip(heights, heights[1:])) <= 24

    def test_non_monotonic_bend_finds_highest_passable_step_count(self):
        builder = ProceduralMapBuilder(seed=1)
        builder.add_area("a", (0, 0, 128, 128), floor_height=0, ceiling_height=128)
        builder.add_area(
            "b", (300, 150, 128, 128), floor_height=192, ceiling_height=320
        )

        with pytest.warns(UserWarning, match="Reducing steps"):
            steps = builder.add_stairs("a", "b", num_steps=10, width=40)
        assert len(steps) == 9
        heights = [
            0,
            *(builder.graph.get_area(s).config.floor_height for s in steps),
            192,
        ]
        assert max(b - a for a, b in zip(heights, heights[1:])) <= 24

    def test_large_bend_prefers_climbable_step_count_across_budget_boundary(self):
        for requested in (22, 23):
            builder = ProceduralMapBuilder(seed=1)
            builder.add_area("a", (0, 0, 128, 128), floor_height=0, ceiling_height=128)
            builder.add_area(
                "b", (350, 375, 128, 128), floor_height=480, ceiling_height=608
            )
            with pytest.warns(UserWarning, match="Reducing steps"):
                steps = builder.add_stairs("a", "b", num_steps=requested, width=40)
            assert len(steps) == 20
            heights = [
                0,
                *(builder.graph.get_area(s).config.floor_height for s in steps),
                480,
            ]
            assert max(b - a for a, b in zip(heights, heights[1:])) <= 24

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

    def test_dunder_and_bool_thing_types_are_rejected(self, tmp_path):
        builder = make_builder()
        builder.add_area("hall", (0, 0, 256, 256))
        builder.add_thing("__class__", 0, 0)
        with pytest.raises(ValueError, match="Unknown thing type"):
            build_wad(builder, tmp_path / "dunder.wad")

        builder2 = make_builder()
        builder2.add_area("hall", (0, 0, 256, 256))
        builder2.add_thing(True, 0, 0)
        with pytest.raises(TypeError, match="int or str"):
            build_wad(builder2, tmp_path / "bool.wad")

    def test_scatter_obstacles_kwargs_validation(self):
        builder = ProceduralMapBuilder(seed=8)
        builder.add_area("arena", (0, 0, 1600, 1600))

        with pytest.raises(ValueError, match="Empty sequence"):
            builder.scatter_obstacles("arena", 3, create_areas=True, tag=[])

        with pytest.raises(ValueError, match="at least one obstacle kind"):
            builder.scatter_obstacles("arena", 3, kinds=(), create_areas=True)

        specs = builder.scatter_obstacles(
            "arena",
            3,
            footprint=(96, 96),
            spacing=96,
            create_areas=True,
            linedef_args=[0, 16, 150, 1, 0],
        )
        assert len(specs) == 3
        for spec in specs:
            assert spec.area_id is not None
            area = builder.graph.get_area(spec.area_id)
            assert area is not None
            assert area.config.linedef_args == [0, 16, 150, 1, 0]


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
            pt = builder.get_random_point_in_area("hall")
            assert pt is not None
            builder.add_thing("PLAYER1_START", *pt)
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
