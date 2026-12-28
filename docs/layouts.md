# Layouts

With a layout, you do not have to place every room yourself. You add one part, such as a `Maze`, and it makes all the rooms and the doors or corridors between them.

The rooms are called `room 0`, `room 1` and so on. In grids and mazes, the name has the column and the row, such as `room 2 0`. You need these names to put something into a room. `room` alone means all of them, so `ScatteredThings("IMP", "room", 10)` spreads ten imps over the whole layout.

## Rooms

`Rooms` takes a big shape and divides it into rooms. Here a circle becomes 12 rooms. The seed decides where the walls are. Thick lines are walls, brown ones are doors, and players can walk over thin ones.

`doors=0.5` puts a door into about half of the openings between rooms. `locks=("RED",)` locks one of the doors, and hides the red key somewhere you can get to without it.

```python
from doomgen import BSP, Map, Rooms, ScatteredThings, circle

example = Map(
    (
        Rooms(circle(0, 0, 1200), BSP(12), loops=0.2, doors=0.5, locks=("RED",)),
        ScatteredThings("PLAYER1_START", "room 0"),
    ),
    seed=2,
)
```

With `climb`, the rooms are at different heights. In the picture, darker rooms are lower. If there is a `gap` between the rooms, stairs lead from one to the next. If the rooms touch, there are lifts.

`drops` only does something if the rooms touch. It opens some walls between a higher and a lower room, so that players can jump down there but not get back up.

```python
from doomgen import BSP, Map, Rooms, ScatteredThings, rect


def make(**settings):
    space = rect(0, 0, 2400, 2000)
    rooms = Rooms(space, BSP(8), climb=48, height=192, **settings)
    return Map((rooms, ScatteredThings("PLAYER1_START", "room 0")), seed=4)


examples = {"With stairs": make(gap=128), "With lifts and drops": make(drops=0.5)}
```

## Maze

A `Maze` is a grid of small rooms. Normally, there is only one route from the start to the exit, and all other paths are dead ends. `loops=0.1` opens some more walls, so that there are several routes and players can also walk in circles.

`maze.room(0, 0)` is the name of the first room and `maze.room(-1, -1)` that of the last one.

```python
from doomgen import Exit, Map, Maze, ScatteredThings

maze = Maze(8, 6, loops=0.1)
example = Map(
    (
        maze,
        ScatteredThings("PLAYER1_START", maze.room(0, 0)),
        Exit(maze.room(-1, -1)),
    ),
    seed=3,
)
```

## Room grid

A `RoomGrid` is like a maze, but every room is connected to all rooms next to it. This one has 4 columns and 3 rows. With a `gap`, there are corridors between the rooms.

```python
from doomgen import Map, RoomGrid, ScatteredThings

grid = RoomGrid(4, 3, 384, gap=96, doors=0.5)
example = Map((grid, ScatteredThings("PLAYER1_START", grid.room(0, 0))), seed=1)
```

## Hub and spokes

`HubAndSpokes` puts one big room in the middle and others around it. The big room is `room 0`. With `loops`, some of the outer rooms are also connected to each other.

```python
from doomgen import HubAndSpokes, Map, ScatteredThings

example = Map(
    (HubAndSpokes(6, doors=0.5, loops=0.3), ScatteredThings("PLAYER1_START", "room 0")),
    seed=1,
)
```

## Mission graph

With a `MissionGraph`, you decide which rooms there are and how players get from one to the next. Every `Link` connects two rooms. DoomGen finds a place for each room.

In this map, players start next to a yard. The gate is locked, so they first have to find the red key in the lab. Behind the gate, they have to use a switch to open the last door.

```python
from doomgen import Exit, Link, Map, MissionGraph, ScatteredThings

mission = MissionGraph(
    (
        Link("start", "yard"),
        Link("yard", "lab"),
        Link("yard", "gate", lock="RED", key="lab"),
        Link("gate", "goal", switch="gate"),
    )
)
example = Map((mission, ScatteredThings("PLAYER1_START", "start"), Exit("goal")), seed=5)
```

You can also start with a short mission and let DoomGen make it longer. In every step, it replaces a piece of the mission with a longer one, such as a detour to find a key. `MISSION_RULES` has the pieces that it can use.

```python
from doomgen import MISSION_RULES, Exit, Link, Map, MissionGraph, ScatteredThings

mission = MissionGraph((Link("start", "goal"),), rules=MISSION_RULES, steps=6)
example = Map((mission, ScatteredThings("PLAYER1_START", "start"), Exit("goal")), seed=2)
```

## Wave function collapse

`WaveFunctionCollapse` works like a puzzle. You make a few square tiles, and DoomGen fills a grid with them so that all of them fit together.

Each tile has a label for its right, upper, left and lower side. Two tiles can be next to each other if the labels of the sides that meet are the same. Here `"way"` means that players can walk through that side, and an empty label means that there is a wall. The last tile has nothing in it, which leaves gaps between the rooms.

```python
from doomgen import Area, Map, Thing, Tile, WaveFunctionCollapse, rect

CORNER = rect(96, 0, 320, 128).union(rect(0, 96, 128, 320))
END = ("way", "", "", "")
tiles = (
    Tile((Area("hall", rect(0, 0, 512, 128)),), ("way", "", "way", "")),
    Tile((Area("room", rect(0, 0, 512, 512)),), ("way",) * 4),
    Tile((Area("corner", CORNER),), ("way", "way", "", "")),
    Tile((Area("end", rect(64, 0, 384, 256)),), END),
    Tile(
        (Area("start", rect(64, 0, 384, 256)), Thing("PLAYER1_START", 64, 0)),
        END,
        at=(0, 0),
    ),
    Tile(weight=3),
)
example = Map((WaveFunctionCollapse(tiles, 5, 4),), seed=18)
```

## Markov chain

A `SegmentChain` puts pieces of a map next to each other, from left to right. DoomGen picks the pieces at random, one after the other, and you set the chances.

In this map, the piece after a room is always a hall. After a hall, there are two choices. The cave has the number 2 and the room has the number 1, so a cave comes twice as often.

The chances only depend on the piece that is there now, not on those before it. Random sequences like this are called Markov chains, and that is why the part that holds the chances is a `MarkovChain`.

```python
from doomgen import (
    Area, CellularAutomaton, Map, MarkovChain, ScatteredThings, Segment, SegmentChain, rect
)

segments = {
    "room": Segment((Area("room", rect(0, 0, 512, 384)),)),
    "hall": Segment((Area("hall", rect(0, 0, 256, 128)),), 256),
    "cave": Segment(
        (Area("cave", rect(0, 0, 768, 768), geometry=CellularAutomaton()),), 768
    ),
}
order = MarkovChain(
    {"room": {"hall": 1}, "hall": {"room": 1, "cave": 2}, "cave": {"hall": 1}}, "room"
)
example = Map(
    (
        SegmentChain(segments, order, 7),
        ScatteredThings("PLAYER1_START", "segment 0 room"),
    ),
    seed=0,
)
```

## Symmetry

In a fair arena, every team needs the same base. You make one base, and `Symmetric` copies it around the middle. Here there are 4 copies. The arena is `shared`, so there is only one of it.

Every copy of `PLAYER1_START` is for the next player.

```python
from doomgen import Area, Corridor, Map, Symmetric, Thing, circle, rect

base = (
    Area("base", rect(-1000, 0, 512, 512)),
    Corridor("base", "arena"),
    Thing("PLAYER1_START", -1000, 0),
)
example = Map(
    (Area("arena", circle(0, 0, 384)), Symmetric(base, 4, shared=("arena",)))
)
```

## Prefabs

If you need the same few parts in several places, make them once and use a `Prefab` for every copy. It moves the parts to another place and can also turn them. This hall has the same booth in the east and in the north.

```python
from doomgen import Area, Door, Map, Prefab, Thing, rect

booth = Area("booth", rect(0, 0, 128, 256)), Door("hall", "booth", 64)
example = Map(
    (
        Area("hall", rect(0, 0, 512, 512)),
        Prefab("east", booth, (320, 0), shared=("hall",)),
        Prefab("north", booth, (0, 320), 90, shared=("hall",)),
        Thing("PLAYER1_START", 0, 0),
    )
)
```

## Groups

You can also write a function that makes parts. A `Group` lets it return several parts as if they were one. This function makes a room with two guards and a door to the hall.

```python
from doomgen import Area, Door, Group, Map, ScatteredThings, Thing, rect


def guard_room(name, x):
    return Group(
        (
            Area(name, rect(x, 320, 256, 256)),
            Door("hall", name),
            ScatteredThings("SHOTGUN_GUY", name, 2),
        )
    )


example = Map(
    (
        Area("hall", rect(0, 0, 1024, 384)),
        guard_room("west post", -320),
        guard_room("east post", 320),
        Thing("PLAYER1_START", 0, 0),
    )
)
```
