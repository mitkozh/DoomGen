"""The title, the music and the sky of a map."""

from __future__ import annotations

from dataclasses import dataclass

from doomgen.engine.limits import LumpName
from doomgen.storage import Storable


@dataclass(frozen=True)
class MapInfo(Storable):
    """Title, music and sky of a map, and what comes after it."""

    title: str = ""
    music: LumpName | None = None
    """A lump such as `D_RUNNIN`, from the game or from the resources."""
    sky: LumpName | None = None
    """A texture such as `SKY3`."""
    next_map: LumpName | None = None
    """Without one, the game ends after the map."""

    def to_code(self, name: str) -> str:
        """The entry for a map in the `MAPINFO` lump."""
        settings = {"music": self.music, "sky1": self.sky, "next": self.next_map}
        lines = [f'    {key} = "{value}"\n' for key, value in settings.items() if value]
        title = self.title.replace("\\", "\\\\").replace('"', '\\"') or name
        return f'map {name} "{title}"\n{{\n{"".join(lines)}}}\n'
