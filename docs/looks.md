---
view: game
---

# Looks

This page is about textures, light and decoration. A texture is the picture on a wall, a floor or a ceiling.

For every map, you see the plan and what the player sees at the start. The textures are from [Freedoom](https://freedoom.github.io), a free version of the files of Doom.

## Themes

A theme picks fitting textures and light for the whole map. There are three ready ones, `TECH_BASE`, `HELL` and `CAVES`. You just add one to the parts of your map.

```python
from doomgen import CAVES, HELL, TECH_BASE, Area, Map, Obstacles, Thing, rect


def make(theme):
    hall = Area("hall", rect(0, 0, 768, 640), ceiling=160)
    start = Thing("PLAYER1_START", -340, 0)
    return Map((theme, hall, Obstacles("hall", 3), start), seed=2)


examples = {"TECH_BASE": make(TECH_BASE), "HELL": make(HELL), "CAVES": make(CAVES)}
```

You can also make a `Theme` of your own from the names of textures. With `ThemeRegions`, a map has several themes. Rooms that are close to each other get the same one, so it feels like walking from one place into another.

```python
from doomgen import CAVES, Map, RoomGrid, ScatteredThings, Theme, ThemeRegions

BRICKS = Theme(floors=("FLOOR0_1",), walls=("BRICK1", "BRICK7"), light=(160, 192))

grid = RoomGrid(4, 3, 384, frames=1)
example = Map(
    (
        ThemeRegions((BRICKS, CAVES)),
        grid,
        ScatteredThings("PLAYER1_START", grid.room(1, 1)),
    ),
    seed=1,
)
```

## Room details

Empty rooms all look the same. `RoomDetails` puts something into the middle or along a wall of each room. This can be a window in the ceiling, a lamp, a small stage, a pit, columns or a balcony.

```python
from doomgen import BSP, TECH_BASE, Map, RoomDetails, Rooms, ScatteredThings, rect

example = Map(
    (
        TECH_BASE,
        Rooms(rect(0, 0, 2200, 1600), BSP(6), frames=1, height=192),
        RoomDetails(share=1),
        ScatteredThings("PLAYER1_START", "room 2"),
    ),
    seed=3,
)
```

If you want to decide on your own, add these parts to a room. An `Inset` moves the floor or the ceiling in the middle of the room, `Columns` puts up four pillars, and a `Balcony` is a higher floor along a wall with steps that lead up.

```python
from doomgen import Area, Balcony, Columns, Inset, Map, Thing, rect


def make(*details):
    hall = Area("hall", rect(0, 0, 768, 640), ceiling=192)
    return Map((hall, *details, Thing("PLAYER1_START", -350, 0)), seed=1)


examples = {
    "Inset": make(Inset("hall", floor=-24, ceiling=32)),
    "Columns": make(Columns("hall")),
    "Balcony": make(Balcony("hall", near=(384, 0))),
}
```

## Styles

Every `Area` can have a `Style` with its own textures and light. The light goes from 0, which is black, to 255. This pool is bright, green and has walls of brick.

```python
from doomgen import Area, Map, Openings, Style, Thing, rect

example = Map(
    (
        Area("hall", rect(0, 0, 512, 512), ceiling=160),
        Area(
            "pool",
            rect(384, 0, 256, 256),
            floor=-16,
            ceiling=160,
            style=Style(floor_texture="NUKAGE1", wall_texture="BRICK7", light_level=224),
        ),
        Openings(),
        Thing("PLAYER1_START", -200, 0),
    )
)
```

## Terrain

`Terrain` gives a room uneven ground. The ground is made of low steps that players can always walk up. If the ceiling is called `F_SKY1`, players see the sky.

```python
from doomgen import Area, Map, Style, Terrain, Thing, circle

valley = Style("GRASS1", "F_SKY1", "ROCK1", light_level=208)
example = Map(
    (
        Area("valley", circle(0, 0, 900), ceiling=384, style=valley),
        Terrain("valley", levels=6, rise=16),
        Thing("PLAYER1_START", -760, 0),
    ),
    seed=4,
)
```

## Water and bridges

`Water` fills a room up to a height that you choose, and players can swim in it. A `Bridge` is a floor above another floor. Players can walk over it and also below it.

```python
from doomgen import Area, Bridge, Map, Openings, Thing, Water, rect

example = Map(
    (
        Area("bank", rect(-448, 0, 256, 512), ceiling=192),
        Area("lake", rect(0, 0, 640, 512), floor=-96, ceiling=192),
        Area("shore", rect(448, 0, 256, 512), ceiling=192),
        Openings(),
        Water("lake", surface=-24),
        Bridge("lake", rect(0, 0, 640, 96), floor=0),
        Thing("PLAYER1_START", -540, 100, angle=-10),
    )
)
```

## Walls and mirrors

A `Wall` changes the texture of a piece of a wall. Here it is a computer. Players can see themselves in a `Mirror`.

```python
from doomgen import Area, Map, Mirror, Thing, Wall, rect

example = Map(
    (
        Area("hall", rect(0, 0, 512, 512)),
        Wall("hall", (256, 128), 128, "COMPSTA1"),
        Mirror("hall", (256, -96), 128),
        Thing("PLAYER1_START", -128, 0),
    )
)
```

## Horizons and skyboxes

With a `Horizon`, the ground seems to go on forever behind a wall. A `Skybox` shows a room of the map as if it were far away outside. Players see it, but never get there. You can use it for a city or mountains.

```python
from doomgen import Area, Horizon, Map, Skybox, Style, Thing, circle, rect

OUTSIDE = Style("GRASS1", "F_SKY1", "ROCK1", light_level=208)


def make(*parts):
    yard = Area("yard", rect(0, 0, 768, 512), ceiling=128, style=OUTSIDE)
    return Map((yard, *parts, Thing("PLAYER1_START", -320, 0)))


city = Area("city", circle(0, 1200, 384), ceiling=384, must_reach=False)
examples = {
    "Horizon": make(Horizon("yard", (384, 0), 512)),
    "Skybox": make(city, Skybox("city")),
}
```
