# DoomGen examples

Self-contained generators covering the main geometry, placement and ViZDoom
scenario patterns. Every script accepts `--output <path.wad>` (defaulting to
`examples/output/<name>.wad`, git-ignored).

| File | Patterns demonstrated |
|---|---|
| `dandelion.py` | The README figures: round areas, an `overwrite` inner sector, radial filaments and stairs built from `add_area` + `connect_adjacent`, seeded thing placement, optional `--render` and `--strip` PNGs drawn as a colored mosaic with Doom sprites (needs `--iwad`) |
| `geometry_and_placement.py` | Exact shapes (`rect`, `circle`), damaging floor, `connect_adjacent`, `add_corridor`, `add_stairs`, `ConnectionType.DOOR`, Voronoi `scatter_obstacles`, `nav_graph`, `pick_spawn_pairs`, `get_spots`, `clearance_spots`, optional `--plot` |
| `key_maze.py` | Seedable grid maze (`random.Random`), reachability-checked key placement, locked door (`Door_LockedRaise`), compiled ACS with fixed-point `global int 0:reward` |

From the repository root:

```sh
python examples/key_maze.py --output /tmp/key_maze.wad
```

`key_maze.py` compiles ACS, so install ACC first with `python -m doomgen.tools install acc`.
