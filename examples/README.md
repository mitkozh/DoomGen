# Examples

Every example is a script that writes a WAD to `examples/output`. Use `--output` to save it somewhere else.

```sh
python examples/key_maze.py --seed 7
```

| File | What it shows |
|---|---|
| [`key_maze.py`](key_maze.py) | A maze with a hidden key and a locked goal. Start here. |
| [`training_set.py`](training_set.py) | A batch of missions that get harder |
| [`endless_maps.py`](endless_maps.py) | An agent that plays a new map in every episode |
| [`team_arena.py`](team_arena.py) | An arena that is fair for two or four teams |
| [`language_model.py`](language_model.py) | A language model that writes maps and fixes its mistakes |
| [`algorithms.py`](algorithms.py) | A level from any mix of algorithms for rooms, ways, walls and enemies |
| [`geometry_styles.py`](geometry_styles.py) | The same map with exact, irregular and mixed walls |
| [`geometry_and_placement.py`](geometry_and_placement.py) | Players who start a long walk apart |
| [`dandelion.py`](dandelion.py) | A map in the shape of a flower, and the pictures of the README |

## Your own parts

A part can be anything that you need more than once. Usually it just stands for others.

```python
from dataclasses import dataclass

from doomgen import Area, Map, Opening, Part, ScatteredThings, Thing, rect


@dataclass(frozen=True)
class GuardRoom(Part):
    name: str
    x: int
    guards: int = 2

    def expand(self, seed):
        return (
            Area(self.name, rect(self.x, 0, 384, 384)),
            ScatteredThings("SHOTGUN_GUY", self.name, self.guards),
        )


rooms = Map(
    (
        Area("start", rect(0, 0, 384, 384)),
        GuardRoom("post", 384),
        Opening("start", "post"),
        Thing("PLAYER1_START", 0, 0),
    )
)
rooms.build().save("guards.wad")
```
