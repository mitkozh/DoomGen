# Parts

A map is a list of parts. An `Area` is a room, a `Door` is a door, and a `Thing` is anything that stands in a room, such as a monster or a weapon. This page shows what else there is.

All sizes are in the units of Doom. A player is 32 wide and 56 tall, and a normal door is about 128 wide. The point `(0, 0)` can be anywhere, `x` goes to the right and `y` goes up.

The pictures show the maps from above. Lighter rooms are higher than darker ones. Black lines are walls, and players can walk over thin grey ones. The dots are things. Green is where the player starts, purple are monsters, orange are keys, and everything else is blue.

## Areas

Every room is an `Area` with a name and an outline. The name is how other parts find the room. These functions make outlines.

- `rect(0, 0, 640, 640)` is a rectangle with its middle at `(0, 0)`. The other two numbers are its width and height.
- `circle` and `ring` are round, and `regular_polygon` has as many sides as you want.
- `next_to` puts a rectangle right beside another outline.

Rooms have walls all around them, even where they touch. `Openings` removes the walls between all rooms that touch. `Void` is the opposite of a room. Here it is a pillar in the middle.

```python
from doomgen import Area, Map, Openings, Thing, Void, next_to, rect, regular_polygon, ring

hall = rect(0, 0, 640, 640)
example = Map(
    (
        Area("hall", hall),
        Void(regular_polygon(0, 0, 96, 6)),
        Area("side", next_to(hall, "right", 256, 384)),
        Area("round", ring(-784, 0, 200, 480), floor=16),
        Openings(),
        Thing("PLAYER1_START", -240, 0),
    )
)
```

If you often need the same rooms, give them a name together with `AreaGroup`. Here `sides` stands for both outer rooms, and the six imps are spread over them.

```python
from doomgen import Area, AreaGroup, Map, Openings, ScatteredThings, rect

example = Map(
    (
        Area("west", rect(0, 0, 384, 384)),
        Area("middle", rect(384, 0, 384, 384)),
        Area("east", rect(768, 0, 384, 384)),
        AreaGroup("sides", ("west", "east")),
        Openings(),
        ScatteredThings("PLAYER1_START", "middle"),
        ScatteredThings("IMP", "sides", 6),
    )
)
```

## Passages between touching areas

You connect two rooms by their names. This map has a hall in the middle, and every room around it is connected in another way.

- With an `Opening`, the whole wall between two rooms is gone.
- A `Doorway` is a door frame without a door.
- A `Window` is a hole that players can look through, but not walk through.
- A `Door` opens when players use it. This one needs the blue key.
- A `Lift` takes players up to a higher room.
- A `Grate` hangs bars into an opening. Players can walk through these, because `is_blocking` is off.
- A `SwingingDoor` turns on a hinge like a door at home. Normal doors in Doom go up into the ceiling.

```python
from doomgen import (
    Area, Door, Doorway, Grate, Key, Lift, Map, Opening, SwingingDoor, Thing, Window, rect
)

example = Map(
    (
        Area("hall", rect(0, 0, 1024, 384), ceiling=256),
        Area("open", rect(-352, 320, 256, 256)),
        Area("framed", rect(-96, 320, 256, 256)),
        Area("locked", rect(352, 320, 256, 256)),
        Area("high", rect(-352, -320, 256, 256), floor=96, ceiling=256),
        Area("barred", rect(0, -320, 256, 256)),
        Area("hinged", rect(352, -320, 256, 256)),
        Opening("hall", "open"),
        Doorway("hall", "framed"),
        Window("framed", "open"),
        Door("hall", "locked", lock="BLUE"),
        Lift("hall", "high"),
        Opening("hall", "barred"),
        Grate("hall", "barred", is_blocking=False),
        SwingingDoor("hall", "hinged"),
        Key("BLUE", areas="high"),
        Thing("PLAYER1_START", 0, 0),
    )
)
```

## Passages between distant areas

Rooms do not have to touch. These parts build the way between them, and they go around other rooms if they have to.

- A `Corridor` is for rooms at the same height.
- `Stairs` and a `Ramp` are for rooms at different heights.
- `AutoPassage` looks at both rooms and picks what fits.
- A `Teleporter` has a pad in both rooms. Players who step on one of them appear on the other.

```python
from doomgen import Area, AutoPassage, Corridor, Map, Ramp, Stairs, Teleporter, Thing, rect

example = Map(
    (
        Area("hall", rect(0, 0, 512, 512), ceiling=256),
        Area("east", rect(800, 0, 384, 384)),
        Area("north", rect(0, 800, 384, 384), floor=96, ceiling=256),
        Area("west", rect(-800, 0, 384, 384), floor=48, ceiling=256),
        Area("south", rect(0, -800, 384, 384), floor=-48),
        Area("island", rect(800, 800, 384, 384)),
        Corridor("hall", "east"),
        Stairs("hall", "north"),
        Ramp("hall", "west"),
        AutoPassage("hall", "south"),
        Teleporter("east", "island"),
        Thing("PLAYER1_START", 0, 0),
    )
)
```

## Storeys

The original Doom cannot have one room above another. GZDoom can, so this map only works there. That is what `engine="gzdoom"` is for.

In the picture, both floors of the building are beside each other. In the game, the attic is on top of the cellar. An `Elevator` goes up and down, and a `Shaft` is a hole in the floor that players can fall through.

```python
from doomgen import Area, Elevator, Map, Shaft, Thing, rect

example = Map(
    (
        Area("cellar", rect(0, 0, 640, 512)),
        Area("attic", rect(1024, 0, 640, 512), floor=256, ceiling=384),
        Elevator("cellar", "attic", (-160, 0), (864, 0)),
        Shaft("cellar", "attic", (160, 0), (1184, 0)),
        Thing("PLAYER1_START", 0, -160, angle=90),
    ),
    engine="gzdoom",
)
```

## Things

A `Thing` stands exactly where you put it. Every map needs at least a `PLAYER1_START`, which is where the player begins. For everything else, you can let DoomGen find a good place.

- `ScatteredThings` spreads several of the same kind over a room. They can stay `near` something or `far_from` it.
- A `Key` hides where players can get to before they need it.
- A `Patrol` is a monster that walks from point to point until it sees a player.
- `SpawnSpots` are invisible. They mark places where a script can make things appear later.

```python
from doomgen import Area, Door, Key, Map, Patrol, ScatteredThings, SpawnSpots, Thing, rect

example = Map(
    (
        Area("hall", rect(0, 0, 1024, 768)),
        Area("vault", rect(640, 0, 256, 384)),
        Door("hall", "vault", lock="RED"),
        Key("RED", far_from="PLAYER1_START", distance=512),
        ScatteredThings("STIMPACK", "hall", 4, near="PLAYER1_START"),
        SpawnSpots("hall", 5, tid="wave", spacing=128),
        Patrol("Demon", ((200, 250), (400, 250), (400, -250), (200, -250))),
        ScatteredThings("Shotgun", "vault"),
        Thing("PLAYER1_START", -400, 0),
    ),
    seed=2,
)
```

## Encounters

`Encounters` fills a map with monsters, weapons, ammo and health. The rooms near the start are easier than those near the exit. There is always enough ammo to win.

If you place monsters on your own, add `EnoughAmmo`. DoomGen then tells you if players run out of ammo.

```python
from doomgen import BSP, Encounters, EnoughAmmo, Exit, Map, Rooms, ScatteredThings, rect

example = Map(
    (
        Rooms(rect(0, 0, 2400, 1800), BSP(8), doors=0.3),
        ScatteredThings("PLAYER1_START", "room 0"),
        Exit("room 7"),
        Encounters(12),
        EnoughAmmo(),
    ),
    seed=1,
)
```

## Switches, zones and tripwires

An `Action` is something that the map does, such as opening a door. You decide what starts it. A `Switch` does when a player uses it, a `Zone` when a player walks into it, and a `Tripwire` when a player crosses the line.

The action has to know what to change. For that, the door has a `tag`, here `"gate"`, and the action of the switch has the same one. The door has no action of its own, so the switch is the only way to open it. The zone makes the hall darker, and the tripwire makes it bright again.

```python
from doomgen import (
    Action, Area, Door, Exit, Map, Switch, Thing, Tripwire, Zone, rect
)

DIM = Action("Light_Fade", tag="hall", value=80, tics=35)
BRIGHTEN = Action("Light_Fade", tag="hall", value=200, tics=35)
example = Map(
    (
        Area("hall", rect(0, 0, 768, 512), tag="hall"),
        Area("vault", rect(544, 0, 320, 320)),
        Door("hall", "vault", action=None, tag="gate"),
        Switch("hall", (-300, 180), action=Action("Door_Open", tag="gate")),
        Zone("hall", rect(0, -160, 192, 128), enter=DIM),
        Tripwire("hall", (-150, -256), (-150, 256), action=BRIGHTEN),
        Exit("vault"),
        Thing("PLAYER1_START", -300, 0),
    )
)
```

## Conveyors, crushers and moving walls

A `Conveyor` carries players along, like the belt at an airport. A `Crusher` is a ceiling that comes down on players again and again.

A `MovingWall` does nothing until a script moves it. This one goes up and down. More about scripts is at the end of the page.

```python
from doomgen import (
    Area, Conveyor, Crusher, Map, MovingWall, Script, ScriptType, Thing, rect
)

example = Map(
    (
        Area("hall", rect(0, 0, 1024, 384)),
        Conveyor("hall", 0, 4, rect(-160, 0, 320, 128)),
        Crusher("hall", rect(160, 96, 192, 128)),
        MovingWall("gate", rect(352, -96, 32, 128)),
        Script(
            ScriptType.OPEN,
            "while (true) { Polyobj_Move(POLY_GATE, 32, 64, 64); Delay(105);"
            " Polyobj_Move(POLY_GATE, 32, 192, 64); Delay(105); }",
        ),
        Thing("PLAYER1_START", -400, 0),
    )
)
```

## Obstacles

`Obstacles` puts boxes, pillars and other shapes into a room. There is always enough space to walk around them.

```python
from doomgen import Area, Map, Obstacles, Thing, rect

example = Map(
    (
        Area("hall", rect(0, 0, 1024, 768)),
        Obstacles("hall", 14, kinds=("box", "circle", "cross", "poly5"), rotate=True),
        Thing("PLAYER1_START", -400, 0),
    ),
    seed=3,
)
```

## Rules

DoomGen always checks if a map works. For example, it tells you if there is a room that nobody can get to. With `Reaches`, you can add rules of your own. Here the player has to be able to reach the goal, and must not get into the cage.

`Exit` puts a square on the floor that ends the map.

```python
from doomgen import Area, Door, Exit, Map, Opening, Reaches, Thing, Window, rect

example = Map(
    (
        Area("hall", rect(0, 0, 512, 384)),
        Area("goal", rect(448, 0, 384, 384)),
        Area("cage", rect(0, 320, 256, 256), must_reach=False),
        Opening("hall", "goal"),
        Window("hall", "cage"),
        Exit("goal"),
        Reaches("PLAYER1_START", "goal"),
        Reaches("PLAYER1_START", "cage", possible=False),
        Thing("PLAYER1_START", -160, 0),
    )
)
```

## Scripts

A script lets a map do anything that has no part yet. Scripts are written in ACS, the language that ZDoom and ViZDoom have for this. You need the ACC compiler for them, which you get with `python -m doomgen.tools install acc`.

In this map, an imp appears every ten seconds, three times in all. The spots are called `wave`, and scripts see them as `TID_WAVE`. An agent in ViZDoom can read a `ScriptVariable`.

```python
from doomgen import (
    Area, Map, Script, ScriptCode, ScriptType, ScriptVariable, SpawnSpots, Thing, rect
)

example = Map(
    (
        Area("hall", rect(0, 0, 768, 512)),
        SpawnSpots("hall", 6, tid="wave", kinds=("DoomImp",), far_from="PLAYER1_START", distance=256),
        ScriptVariable("waves"),
        ScriptCode("function void more(void) { waves++; SpawnSpotForced(\"DoomImp\", TID_WAVE, 0, 0); }"),
        Script(ScriptType.OPEN, "while (waves < 3) { more(); Delay(350); }"),
        Thing("PLAYER1_START", -300, 0),
    ),
    seed=1,
)
```
