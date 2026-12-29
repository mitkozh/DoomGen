# Moving from 0.1 to 0.2

In 0.1 you called methods of a builder. In 0.2 you list the parts of a map.

```python
from doomgen import Area, Door, Map, Thing, rect

example = Map(
    (
        Area("hall", rect(0, 0, 512, 512)),
        Area("depot", rect(448, 0, 384, 384)),
        Door("hall", "depot"),
        Thing("PLAYER1_START", 0, 0),
    ),
    seed=7,
)
example.build().save("map.wad")
```

If you prefer to go step by step, `ProceduralMapBuilder` is still there. It now has one method to add parts, called `add`.

Outlines are exact now. If you want the irregular walls of 0.1 back, use `Map(parts, geometry=Voronoi())`.

## Nodes

Maps for `Engine.BOOM` and `Engine.VANILLA` need nodes. When ZDBSP cannot build them, `save`, `to_bytes` and `write_wad` raise `CompilerError` and keep an existing file as it was, instead of writing a map that these engines cannot load. The wheels on PyPI bring their own ZDBSP. If you install DoomGen from source on another platform, put `zdbsp` on your `PATH`. Pass `nodes=False` if you add the nodes yourself later. Maps for ViZDoom and GZDoom are still saved without nodes, with a warning.

## Names

| Before | Now |
|---|---|
| `add_area` | `Area` |
| `set_void` | `Void` |
| `connect_adjacent` | `Opening`, or `Openings` for all areas that touch |
| `add_boundary` | `Door`, `Window` or `Doorway` |
| `add_corridor`, `add_stairs` | `Corridor`, `Stairs`, `Ramp`, `Lift`, or `AutoPassage` to let the heights decide |
| `add_thing` | `Thing` |
| `get_random_point_in_area` | `ScatteredThings`, or `Map.plan().spots` |
| `linedef_special=12, linedef_args=[7, 16, 150]` | `action=Action("Door_Raise", tag=7, speed=16, delay=150)` |
| `ACSBuilder` | `Script`, `ScriptVariable` and `ScriptCode` |
| `builder.build(path)` | `Map.build().save(path)` |
| `visualize_mesh` | `Map.to_svg()` |
| `Scenario`, `BatchGenerator` | `Batch` |

Widths of corridors and stairs are in map units now.

## Modules

Almost everything can be imported from `doomgen`. The rest has moved.

| Before | Now |
|---|---|
| `doomgen.doom.things`, `doomgen.doom.specials` | `doomgen.engine` |
| `doomgen.doom.wad` | `doomgen.wad` |
| `doomgen.logic.acs_builder` | `doomgen.scripts` |
| `doomgen.utils.constants` | `doomgen.defaults` |
| `doomgen.utils.validation` | `doomgen.wad` |
