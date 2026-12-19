"""End-to-end smoke test: every example generates a structurally valid WAD."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from doomgen.utils.constants import MAP_MAX_COORD, MAP_MIN_COORD
from doomgen.utils.validation import validate_wad

from .helpers import acc_runs

requires_acc = pytest.mark.skipif(
    not acc_runs(),
    reason="no runnable acc compiler found (run `python -m doomgen.tools install acc` or install acc on PATH)",
)

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def check_wad_structure(path: Path) -> None:
    """Assert Doom-level invariants on the first map of a WAD."""
    from omg import WAD, MapEditor

    ok, issues = validate_wad(path)
    assert ok, issues

    wad = WAD(str(path))
    name = next(iter(wad.maps))
    editor = MapEditor(wad.maps[name])

    assert editor.linedefs, "map has no linedefs"
    for v in editor.vertexes:
        assert MAP_MIN_COORD <= v.x <= MAP_MAX_COORD
        assert MAP_MIN_COORD <= v.y <= MAP_MAX_COORD

    n_sides = len(editor.sidedefs)
    for ld in editor.linedefs:
        a, b = editor.vertexes[ld.vx_a], editor.vertexes[ld.vx_b]
        assert (a.x, a.y) != (b.x, b.y), "zero-length linedef"
        assert 0 <= ld.front < n_sides, "linedef without a front sidedef"
        assert ld.back == 0xFFFF or ld.back == -1 or 0 <= ld.back < n_sides

    referenced = {sd.sector for sd in editor.sidedefs}
    assert referenced == set(range(len(editor.sectors))), "unreferenced sector"


def test_geometry_and_placement_example(tmp_path: Path) -> None:
    from examples.geometry_and_placement import build_geometry_and_placement

    out = tmp_path / "geometry_and_placement.wad"
    build_geometry_and_placement(out)
    check_wad_structure(out)


@requires_acc
def test_key_maze_example_generates_valid_wad(tmp_path: Path) -> None:
    from examples.key_maze import KeyMazeScenario

    out = tmp_path / "key_maze.wad"
    KeyMazeScenario({}).generate(str(out))
    assert out.exists()
    check_wad_structure(out)


@requires_acc
def test_key_maze_small_cell_exit_radius_stays_inside_room(tmp_path: Path) -> None:
    import re

    from omg import WAD

    from doomgen.utils.constants import PLAYER_RADIUS
    from examples.key_maze import KeyMazeScenario

    cell_size = 128
    door_depth = 16
    out = tmp_path / "key_maze_128.wad"
    KeyMazeScenario({"cell_size": cell_size}).generate(str(out))
    assert out.exists()
    check_wad_structure(out)
    scripts = WAD(str(out)).maps["MAP01"]["SCRIPTS"].data.decode("utf-8")
    match = re.search(r"dx \* dx \+ dy \* dy <= (\d+) \* (\d+)", scripts)
    assert match is not None and match.group(1) == match.group(2)
    radius = int(match.group(1))
    # A player standing outside the closed exit door is at least
    # cell_size / 2 + door_depth / 2 + PLAYER_RADIUS away from the room centre.
    assert 0 < radius <= cell_size / 2 - door_depth / 2 - PLAYER_RADIUS


def test_dandelion_example_generates_valid_wad(tmp_path: Path) -> None:
    from examples.dandelion import build_dandelion

    out = tmp_path / "dandelion.wad"
    build_dandelion(7).build(str(out))
    assert out.exists()
    check_wad_structure(out)
