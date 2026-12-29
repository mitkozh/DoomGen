# DoomGen

<p align="center">
  <a href="https://lmbored.github.io/comrad_site/"><img src="https://img.shields.io/badge/%F0%9F%A7%AC%20Originally%20in-COMRAD-6b74ff?style=for-the-badge" alt="Originally in COMRAD" height="39"></a>
</p>

<p align="center">
  <a href="https://pypi.org/project/doomgen/"><img src="https://img.shields.io/pypi/v/doomgen" alt="PyPI"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-blue" alt="Python 3.11 or newer">
  <a href="https://github.com/mitkozh/DoomGen/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT license"></a>
  <a href="https://github.com/mitkozh/DoomGen/actions/workflows/ci.yml"><img src="https://github.com/mitkozh/DoomGen/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
</p>

DoomGen makes Doom maps from Python code. You say which rooms there are, how they are joined and what is in them. DoomGen checks that the map can be played and writes a finished WAD.

It is made for people who train agents, for language models that write maps, and for everyone who wants to make a Doom map without an editor.

<table align="center">
  <tr>
    <td align="center"><img src="https://raw.githubusercontent.com/mitkozh/DoomGen/main/assets/dandelion.png" alt="A generated dandelion layout" width="430"></td>
    <td align="center"><img src="https://raw.githubusercontent.com/mitkozh/DoomGen/main/assets/dandelion_ingame.png" alt="The same dandelion in-game" width="430"></td>
  </tr>
</table>

*One map from above and in the game. It has round rooms, stairs, monsters and two players, and [one script](https://github.com/mitkozh/DoomGen/blob/main/examples/dandelion.py) makes all of it.*

## Install

```bash
pip install doomgen
```

Everything you need to build a map is included. Only maps with scripts need one more tool, the ACC compiler.

```bash
python -m doomgen.tools install acc
```

To run the [training examples](#training-agents), install ViZDoom separately:

```bash
pip install "vizdoom>=1.3.0"
```

## Quick start

A map is a list of parts.

```python
from doomgen import (
    Area, Door, Exit, Key, Map, Obstacles, ScatteredThings, Stairs, Thing, circle, rect
)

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

<p align="center">
  <img src="https://raw.githubusercontent.com/mitkozh/DoomGen/main/assets/quick_start.svg" alt="The map of the quick start from above" width="380">
</p>

You see this picture when you type `example` in a notebook. The same seed always gives the same map, and another seed moves the crates, the imps and the key.

If you have GZDoom and the free game data of [Freedoom](https://freedoom.github.io), you can play it right away.

```bash
doomgen play map.wad --iwad freedoom2.wad
```

## Mistakes are explained

DoomGen finds what is wrong before anyone has to start the game. It knows how far players can climb, which doors are locked, and where the keys are.

```python
from doomgen import Area, Door, Map, Thing, rect

broken = Map(
    (
        Area("hall", rect(0, 0, 512, 512)),
        Area("vault", rect(1000, 0, 256, 256)),
        Door("hall", "vault"),
        Thing("PLAYER1_START", 0, 0),
    )
)
for problem in broken.problems():
    print(problem)
```

```text
Door hall-vault: the areas do not touch. Use a Corridor or Stairs.
Area vault: cannot be reached by a player.
```

`repair` can fix some mistakes on its own. It gives a corridor another width, for example, or leaves out a shortcut that does not fit.

## What you can use


| For | Parts |
|---|---|
| Rooms | `Area`, `Void`, `Obstacles`, `Terrain`, `Water`, `Bridge` |
| Ways | `Opening`, `Door`, `Corridor`, `Stairs`, `Ramp`, `Lift`, `Teleporter`, `Window`, `Grate`, `Shaft`, `Elevator` |
| Things | `Thing`, `ScatteredThings`, `SpawnSpots`, `Patrol`, `Key`, `Encounters` |
| Traps and puzzles | `Switch`, `Zone`, `Tripwire`, `Crusher`, `Conveyor`, `MovingWall`, `SwingingDoor` |
| Whole layouts | `Rooms`, `Maze`, `RoomGrid`, `HubAndSpokes`, `MissionGraph`, `WaveFunctionCollapse`, `SegmentChain`, `Symmetric`, `Prefab` |
| Looks | `Style`, `Theme`, `ThemeRegions`, `TECH_BASE`, `HELL`, `CAVES`, `RoomDetails`, `Inset`, `Columns`, `Balcony`, `Wall`, `Mirror`, `Horizon`, `Skybox` |
| Rules | `Exit`, `Reaches`, `EnoughAmmo`, `Script`, `ScriptVariable`, `ScriptCode` |

Rooms can have any shape. Walls are exact by default, and `geometry` changes that for a map or for a single area.

If something is missing, you can [write your own part](https://github.com/mitkozh/DoomGen/blob/main/examples/README.md#your-own-parts).

Maps are for ViZDoom unless you say otherwise. With `engine="gzdoom"`, `"boom"` or `"vanilla"`, DoomGen picks the right format and tells you what the engine cannot do. For example, `Shaft` and `Elevator` only work in GZDoom.

## Algorithms

The well-known algorithms for generating levels are here under their usual names. Any of them works with any other.

```python
from doomgen import BSP, CellularAutomaton, Map, PoissonDisk, Prim, Rooms, ScatteredThings, rect

caves = Map(
    (
        Rooms(rect(0, 0, 2048, 2048), BSP(8), links=Prim(), gap=96, locks=("RED",)),
        ScatteredThings("PLAYER1_START", "room 0"),
        ScatteredThings("IMP", "room 1", 5, sampling=PoissonDisk()),
    ),
    geometry=CellularAutomaton(),
    seed=1,
)
caves.build().save("caves.wad")
```

| To | Pick one of | And use it in |
|---|---|---|
| Find rooms | `BSP`, `Grid`, `RandomRooms`, `Voronoi` | `Rooms` |
| Link rooms | `RecursiveBacktracker`, `HuntAndKill`, `GrowingTree`, `Prim`, `Kruskal`, `Wilson`, `AldousBroder`, `RecursiveDivision`, `MinimumSpanningTree` | `links` of `Rooms`, `Maze` and `RoomGrid` |
| Shape walls | `Exact`, `CutCorners`, `Voronoi`, `CellularAutomaton`, `DrunkardsWalk`, `DiffusionLimitedAggregation`, `NoiseThreshold`, `MidpointDisplacement`, `LSystem` | `geometry` |
| Make noise | `PerlinNoise`, `SimplexNoise`, `WorleyNoise`, `DiamondSquare` | `Terrain`, `NoiseThreshold` |
| Spread things | `DartThrowing`, `PoissonDisk`, `LloydRelaxation`, `Halton`, `UniformRandom` | `sampling` of things |
| Grow a mission | A graph grammar of `RewriteRule`s, such as `MISSION_RULES` | `MissionGraph` |
| Fit tiles | `WaveFunctionCollapse` | A map |
| Order pieces | `MarkovChain` | `SegmentChain` |
| Search for the best map | `map_elites`, `evolve` | Your own score |

[`examples/algorithms.py`](https://github.com/mitkozh/DoomGen/blob/main/examples/algorithms.py) lets you try the combinations.

## Training agents

Agents need many maps, and every seed gives a new one. These are the dandelion from the top of the page with the seeds 7, 8 and 9.

<p align="center">
  <img src="https://raw.githubusercontent.com/mitkozh/DoomGen/main/assets/dandelion_seeds.png" alt="The same dandelion at seeds 7, 8, and 9" width="900">
</p>

A `Batch` saves as many maps as you want, and can make them harder one by one. It leaves out every map that cannot be played.

```python
from doomgen import Batch, Exit, Map, Maze, ScatteredThings


def make_maze(seed, size):
    maze = Maze(size, size)
    return Map(
        (
            maze,
            ScatteredThings("PLAYER1_START", maze.room(0, 0)),
            ScatteredThings("IMP", maze.rooms, size, far_from=maze.room(0, 0), distance=256),
            Exit(maze.room(-1, -1)),
        ),
        seed=seed,
    )


def get_harder(rng, number):
    return {"size": 3 + number // 4}


batch = Batch(make_maze, get_harder, count=8, config={"map_exit_reward": 1})
batch.save("mazes")
```

Every map gets a config, and `manifest.json` says how each map was made. With [ViZDoom installed](#install), you can load the first map:

```python
import vizdoom

game = vizdoom.DoomGame()
game.load_config("mazes/0.cfg")
game.set_window_visible(False)
game.init()
```

An agent can also get the maps one by one while other processes make the next ones in the background. The workers are processes, so they need the functions at the top level of a module, and the script has to start the stream under `if __name__ == "__main__":`. This is a whole script:

```python
import vizdoom

from doomgen import Batch, Exit, Map, Maze, ScatteredThings


def make_maze(seed, size):
    maze = Maze(size, size)
    return Map(
        (
            maze,
            ScatteredThings("PLAYER1_START", maze.room(0, 0)),
            ScatteredThings("IMP", maze.rooms, size, far_from=maze.room(0, 0), distance=256),
            Exit(maze.room(-1, -1)),
        ),
        seed=seed,
    )


def get_harder(rng, number):
    return {"size": 3 + number // 4}


if __name__ == "__main__":
    batch = Batch(make_maze, get_harder, count=8, config={"map_exit_reward": 1})
    for path, parameters in batch.stream("training", workers=2):
        game = vizdoom.DoomGame()
        game.load_config(str(path.with_suffix(".cfg")))
        game.set_window_visible(False)
        game.init()
        print(f"{path.name}: a maze of {parameters['size']} by {parameters['size']}")
        game.close()
```

```text
0.wad: a maze of 3 by 3
1.wad: a maze of 3 by 3
2.wad: a maze of 3 by 3
3.wad: a maze of 3 by 3
4.wad: a maze of 4 by 4
5.wad: a maze of 4 by 4
6.wad: a maze of 4 by 4
7.wad: a maze of 4 by 4
```

An agent would play an episode where this script prints. Each map is deleted when the loop asks for the next one, unless you pass `keep=True`. If you stop the script early, the last map stays, and you can run it again in the same folder. Streaming never replaces or deletes files that were already there: it stops with a `FileExistsError` if one has the name of a map or config but other contents. Give each batch a folder of its own. [`examples/endless_maps.py`](https://github.com/mitkozh/DoomGen/blob/main/examples/endless_maps.py) shows a training loop with a new map in every episode.

From a checkout, `uv` can install ViZDoom and run the example in one command:

```bash
uv run --group engine python examples/endless_maps.py --episodes 20 --workers 2
```

## Language models

Language models can make maps too. They do not have to write Python for that. They write a map as JSON, and DoomGen turns it into a real one.

First, give the model a JSON schema. It says what a map can look like. Then load the answer of the model and ask DoomGen for the problems.

```python
from doomgen import Area, Door, Map, Thing

# Send this to the model.
schema = Map.json_schema([Area, Door, Thing])

# This is what the model could answer.
answer = """{"type": "Map", "parts": [
    {"type": "Area", "name": "hall",
     "outline": {"type": "rect", "cx": 0, "cy": 0, "w": 512, "h": 512}},
    {"type": "Thing", "kind": "PLAYER1_START", "x": 0, "y": 0}
]}"""

# Send this back to the model if it is not empty.
found = Map.from_json(answer)
feedback = "\n".join(map(str, found.problems()))
```

The feedback is in plain English and often says how to fix a mistake. The model can read it and try again until the map works. [`examples/language_model.py`](https://github.com/mitkozh/DoomGen/blob/main/examples/language_model.py) does all of this for you.

This schema only has three parts, which keeps it short. `Map.json_schema()` has all of them. If you do not use Python, you can get it with the command `doomgen schema`.

## Learn more

- [Docs](https://mitkozh.github.io/DoomGen/) with a picture of every part, layout and algorithm
- [More examples](https://github.com/mitkozh/DoomGen/blob/main/examples/README.md)
- [What is new](https://github.com/mitkozh/DoomGen/blob/main/CHANGELOG.md)
- [Moving from 0.1](https://github.com/mitkozh/DoomGen/blob/main/MIGRATION.md)

## Contributing

Did you find a bug, or do you miss something? Feel free to open an issue or to fix it yourself.

You need Git and [uv](https://docs.astral.sh/uv/). These commands download DoomGen and install everything else.

```bash
git clone https://github.com/mitkozh/DoomGen.git
cd DoomGen
uv sync --group dev --group engine
```

Please run the tests and the code checks before you open a pull request.

```bash
uv run pytest -n auto
uv run ruff format src examples tests scripts setup.py
uv run ruff check src examples tests scripts docs setup.py
uv run mypy src/doomgen
```

Most new features are new parts. They go into `src/doomgen/parts`. If your part makes many rooms at once, like a maze, it goes into `src/doomgen/layouts`.

DoomGen has the [MIT license](https://github.com/mitkozh/DoomGen/blob/main/LICENSE).
