# Algorithms

You do not need this page to make a map. It is for you if you want to decide how the rooms, walls and things are generated.

These are well-known algorithms, and they are called what they are usually called. The pictures of each section show the same map with a different algorithm, so that you can compare them. You can combine all of them freely.

## Space partitioning

`Rooms` needs to know how to divide its space. These are the choices.

- `BSP` cuts the largest piece in two, again and again. The name is short for binary space partitioning.
- `Grid` makes rooms of the same size in rows and columns.
- `RandomRooms` puts rectangles at random places and leaves rock in between.
- `Voronoi` makes rooms with slanted walls, like the cells of a honeycomb that is not regular.

```python
from doomgen import BSP, Grid, Map, RandomRooms, Rooms, ScatteredThings, Voronoi, rect


def make(partition):
    rooms = Rooms(rect(0, 0, 2400, 2400), partition, gap=64)
    return Map((rooms, ScatteredThings("PLAYER1_START", "room 0")), seed=1)


partitions = BSP(9), Grid(3, 3), RandomRooms(9), Voronoi(9)
examples = {type(one).__name__: make(one) for one in partitions}
```

## Spanning trees

All rooms start with walls around them. A spanning tree is a choice of openings with which players can get to every room, without any opening that is not needed for that. These algorithms find one. Most of them are for mazes, where you can see the difference best. You pass one as `links` to any layout.

- `RecursiveBacktracker` and `HuntAndKill` make long winding paths.
- `Prim` and `Kruskal` make many short dead ends.
- `GrowingTree` can be anything in between.
- `Wilson` and `AldousBroder` pick any possible maze with the same chance.
- `RecursiveDivision` makes long straight walls.
- `MinimumSpanningTree` uses the shortest connections. It is a good choice for `Rooms`.

```python
from doomgen import (
    AldousBroder, GrowingTree, HuntAndKill, Kruskal, Map, Maze, MinimumSpanningTree,
    Prim, RecursiveBacktracker, RecursiveDivision, ScatteredThings, Wilson,
)


def make(links):
    maze = Maze(9, 9, links=links)
    return Map((maze, ScatteredThings("PLAYER1_START", maze.room(0, 0))), seed=1)


trees = (
    RecursiveBacktracker(), HuntAndKill(), GrowingTree(), Prim(), Kruskal(),
    Wilson(), AldousBroder(), RecursiveDivision(), MinimumSpanningTree(),
)
examples = {type(one).__name__: make(one) for one in trees}
```

## Geometry

Normally, walls are exactly where you put them. With another `geometry`, a square room can become a cave. You can set it for the whole map or for a single `Area`.

- `Exact` leaves the walls as they are.
- `CutCorners` cuts off the corners.
- `Voronoi` and `MidpointDisplacement` make the walls uneven.
- `CellularAutomaton` and `NoiseThreshold` make open caves.
- `DrunkardsWalk`, `DiffusionLimitedAggregation` and `LSystem` make tunnels.

```python
from doomgen import (
    Area, CellularAutomaton, CutCorners, DiffusionLimitedAggregation, DrunkardsWalk,
    Exact, LSystem, Map, MidpointDisplacement, NoiseThreshold, ScatteredThings, Voronoi,
    rect,
)


def make(geometry):
    cave = Area("cave", rect(0, 0, 1600, 1600))
    start = ScatteredThings("PLAYER1_START", "cave")
    return Map((cave, start), geometry=geometry, seed=1)


styles = (
    Exact(), CutCorners(), Voronoi(), CellularAutomaton(), DrunkardsWalk(),
    DiffusionLimitedAggregation(), NoiseThreshold(), MidpointDisplacement(), LSystem(),
)
examples = {type(one).__name__: make(one) for one in styles}
```

## Noise

Hills should look random, but their height should not jump from one spot to the next. Noise algorithms are made for that. `Terrain` uses one to give an area hills. `NoiseThreshold` from the section above uses the same ones for caves.

- `PerlinNoise` and `SimplexNoise` make smooth hills.
- `WorleyNoise` makes round bumps.
- `DiamondSquare` makes rough ground.

```python
from doomgen import (
    Area, DiamondSquare, Map, PerlinNoise, ScatteredThings, SimplexNoise, Terrain,
    WorleyNoise, rect,
)


def make(noise):
    valley = Area("valley", rect(0, 0, 1600, 1600), ceiling=384)
    start = ScatteredThings("PLAYER1_START", "valley")
    return Map((valley, Terrain("valley", noise), start), seed=1)


noises = PerlinNoise(), SimplexNoise(), WorleyNoise(), DiamondSquare()
examples = {type(one).__name__: make(one) for one in noises}
```

## Sampling

Each picture has 40 ammo clips in the same room. With `UniformRandom`, some of them end up close together and other corners stay empty. The others spread them more evenly. You pass one as `sampling` to parts such as `ScatteredThings`.

```python
from doomgen import (
    Area, DartThrowing, Halton, LloydRelaxation, Map, PoissonDisk, ScatteredThings,
    Thing, UniformRandom, rect,
)


def make(sampling):
    hall = Area("hall", rect(0, 0, 1024, 1024))
    clips = ScatteredThings("Clip", "hall", 40, sampling=sampling)
    return Map((hall, Thing("PLAYER1_START", 0, 0), clips), seed=1)


samplings = UniformRandom(), DartThrowing(), PoissonDisk(), LloydRelaxation(), Halton()
examples = {type(one).__name__: make(one) for one in samplings}
```

## Genetic algorithm

Sometimes you do not want just any map, but the best one. You write a function that gives every map a score, and DoomGen looks for a map with a high score.

`evolve` starts with a few random maps. It keeps the best ones, changes them a little, and does this again and again. In this example, the score is how far it is from the start to the exit.

```python
from doomgen import Exit, Map, Maze, ScatteredThings, evolve


def make(seed):
    maze = Maze(6, 6)
    start = ScatteredThings("PLAYER1_START", maze.room(0, 0))
    return Map((maze, start, Exit(maze.room(-1, -1))), seed=int(seed))


def way_out(seed):
    return make(seed).plan().distance("room 0 0", "room 5 5")


best = evolve(
    draw=lambda rng: rng.integers(1000),
    mutate=lambda seed, rng: rng.integers(1000),
    score=way_out,
    size=6,
    generations=3,
)
example = make(best)
```

## MAP-Elites

`map_elites` does not give you one map, but the best one of every kind. Here the kinds are maps with 4, 5 and 6 rooms.

```python
from doomgen import BSP, Map, Rooms, ScatteredThings, map_elites, rect


def make(draw):
    count, seed = map(int, draw)
    rooms = Rooms(rect(0, 0, 2000, 2000), BSP(count))
    return Map((rooms, ScatteredThings("PLAYER1_START", "room 0")), seed=seed)


def judge(draw):
    plan = make(draw).plan()
    last = f"room {draw[0] - 1}"
    return plan.distance("room 0", last), draw[0]


elites = map_elites(
    draw=lambda rng: (rng.integers(4, 7), rng.integers(1000)),
    mutate=lambda draw, rng: (draw[0], rng.integers(1000)),
    judge=judge,
    tries=20,
    first=10,
)
examples = {f"{count} rooms": make(elites[count].candidate) for count in sorted(elites)}
```
