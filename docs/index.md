# DoomGen

DoomGen is a Python library that makes maps for the game Doom. You write down which rooms there are, how they are connected and what is in them. DoomGen builds the map, checks that it can be played, and saves it as a WAD, which is the file that Doom loads.

## Install

```bash
pip install doomgen
```

## Your first map

This map has a hall, a locked vault and a tower. The player has to climb the stairs to the tower, get the red key, and open the vault with it. The exit is in there.

```python
from doomgen import Area, Door, Exit, Key, Map, Obstacles, ScatteredThings, Stairs, Thing
from doomgen import circle, rect

example = Map(
    (
        Area("hall", rect(0, 0, 640, 512)),
        Area("vault", rect(512, 0, 384, 384)),
        Area("tower", circle(0, 800, 256), floor=64, ceiling=256),
        Door("hall", "vault", lock="RED"),
        Stairs("hall", "tower"),
        Key("RED", areas="tower"),
        Exit("vault"),
        Obstacles("hall", 3),
        ScatteredThings("IMP", "tower", 2),
        Thing("PLAYER1_START", -240, 0),
    ),
    seed=7,
)
example.build().save("map.wad")
```

The picture shows the map from above. The code does not say where the boxes, the imps and the key go, so DoomGen picks a place for them. That is what the `seed` is for. The same seed always gives the same map, and another number gives a different one.

If you have [GZDoom](https://zdoom.org) and [Freedoom](https://freedoom.github.io), you can play the map. The last line of the code saves it as `map.wad`.

```bash
doomgen play map.wad --iwad freedoom2.wad
```

## Where to go next

- [Parts](parts.md) are what maps are made of.
- [Looks](looks.md) is about textures, light and decoration.
- [Layouts](layouts.md) make many rooms at once, such as a maze.
- [Algorithms](algorithms.md) decide how rooms, walls and things are generated.
- [Reference](reference.md) lists every setting.

Every picture in these pages is made by the code above it, so you can copy the code and get the same map.

```{toctree}
:hidden:

parts
looks
layouts
algorithms
reference
```
