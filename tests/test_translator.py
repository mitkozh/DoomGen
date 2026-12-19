"""Map translation: area polygons become sectors, shared edges become linedefs."""

from __future__ import annotations

from doomgen.abstraction.layout import ConnectionType
from doomgen.doom.specials import DoorAction, LinedefFlags

from .helpers import two_room_builder


def blocking(lines: list[dict]) -> list[dict]:
    return [ld for ld in lines if ld["flags"] & LinedefFlags.BLOCKING]


def two_sided(lines: list[dict]) -> list[dict]:
    return [ld for ld in lines if ld["flags"] & LinedefFlags.TWO_SIDED]


class TestTranslation:
    def test_open_join_produces_two_sided_portals(self, tmp_path):
        builder = two_room_builder()
        builder.connect_adjacent("room_a", "room_b", ConnectionType.OPEN)
        built = builder.build(str(tmp_path / "open.wad"))

        portals = two_sided(built.linedefs)
        assert portals, "no two-sided portal between joined rooms"
        assert all(ld["back_sidedef"] != -1 for ld in portals)

    def test_map_edge_produces_blocking_walls(self, tmp_path):
        builder = two_room_builder()
        built = builder.build(str(tmp_path / "walls.wad"))

        walls = blocking(built.linedefs)
        assert walls, "no blocking walls around the map"
        assert all(ld["back_sidedef"] == -1 for ld in walls)

    def test_door_sector_gets_manual_door_action(self, tmp_path):
        builder = two_room_builder()
        builder.add_boundary(
            "room_a",
            "room_b",
            name="door",
            floor_height=0,
            ceiling_height=0,
            connection_type=ConnectionType.DOOR,
        )
        built = builder.build(str(tmp_path / "door.wad"))

        assert any(
            ld["special"] == DoorAction.DR_OPEN_WAIT_CLOSE for ld in built.linedefs
        )

    def test_window_join_uses_grate_mid_texture(self, tmp_path):
        builder = two_room_builder()
        builder.connect_adjacent("room_a", "room_b", ConnectionType.WINDOW)
        built = builder.build(str(tmp_path / "window.wad"))

        assert any(sd.get("middle_texture") == "MIDGRATE" for sd in built.sidedefs)

    def test_area_heights_land_in_sectors(self, tmp_path):
        builder = two_room_builder()
        builder.graph.get_area(builder.name_to_id["room_b"]).config.floor_height = 64
        built = builder.build(str(tmp_path / "heights.wad"))

        assert [s["floor_height"] for s in built.sectors] == [0, 64]

    def test_unknown_wall_owner_and_preflight_atomicity(self):
        import pytest
        from shapely.geometry import LineString

        from doomgen.abstraction.layout import Area, AreaConfig, LayoutGraph, Transform
        from doomgen.doom.translator import MapTranslator
        from doomgen.doom.wad import DoomMapData

        graph = LayoutGraph()
        room_id = graph.add_area(Area("room", Transform(), AreaConfig()))

        valid_edge = {
            "line": LineString([(0, 0), (0, 128)]),
            "front_area": room_id,
            "back_area": "VOID",
            "type": "void_wall",
            "connection": None,
        }
        bad_cases = [
            (
                [
                    {
                        "line": LineString([(0, 0), (0, 128)]),
                        "front_area": "typo",
                        "back_area": "VOID",
                        "type": "void_wall",
                        "connection": None,
                    }
                ],
                "unknown front area",
            ),
            (
                [
                    {
                        "line": LineString([(0, 0), (0, 128)]),
                        "front_area": room_id,
                        "back_area": "typo",
                        "type": "void_wall",
                        "connection": None,
                    }
                ],
                "back_area='VOID'",
            ),
            (
                [
                    valid_edge,
                    {
                        "line": LineString([(0, 0), (0, 128)]),
                        "front_area": room_id,
                        "back_area": "VOID",
                        "type": "bogus",
                        "connection": None,
                    },
                ],
                "Unknown edge type",
            ),
            (
                [
                    {
                        "line": LineString([(0, 0), (0.1, 0.1)]),
                        "front_area": room_id,
                        "back_area": "VOID",
                        "type": "bogus",
                        "connection": None,
                    }
                ],
                "Unknown edge type",
            ),
        ]
        for edges, match in bad_cases:
            md = DoomMapData("MAP01")
            with pytest.raises(ValueError, match=match):
                MapTranslator(md).translate(edges, graph)
            assert md.sectors == []
            assert md.vertices == []
            assert md.sidedefs == []
            assert md.linedefs == []

    def test_door_flags_apply_even_with_explicit_connection_args(self):
        from shapely.geometry import LineString

        from doomgen.abstraction.layout import (
            Area,
            AreaConfig,
            Connection,
            LayoutGraph,
            Transform,
        )
        from doomgen.doom.translator import MapTranslator
        from doomgen.doom.wad import DoomMapData

        graph = LayoutGraph()
        room_id = graph.add_area(
            Area("room", Transform(), AreaConfig(floor_height=0, ceiling_height=128))
        )
        door_id = graph.add_area(
            Area(
                "door",
                Transform(),
                AreaConfig(
                    floor_height=0,
                    ceiling_height=0,
                    linedef_special=13,
                    linedef_flags=0x600,
                ),
            )
        )
        conn = Connection(
            room_id, door_id, ConnectionType.DOOR, {"args": [0, 16, 150, 1, 0]}
        )
        edge = {
            "line": LineString([(0, 0), (0, 128)]),
            "front_area": room_id,
            "back_area": door_id,
            "type": "portal",
            "connection": conn,
        }
        md = DoomMapData("MAP01")
        MapTranslator(md, use_hexen_format=True).translate([edge], graph)

        assert len(md.linedefs) == 1
        ld = md.linedefs[0]
        assert ld["special"] == 13
        assert ld["flags"] & 0x600 == 0x600
        assert [ld[f"arg{i}"] for i in range(5)] == [0, 16, 150, 1, 0]
