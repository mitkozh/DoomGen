"""Finished maps and the files they are saved to."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Any

from doomgen.construction.assembler import Assembly
from doomgen.map.config import BUTTONS, list_variables, write_config
from doomgen.map.plan import MapPlan
from doomgen.tools.compilers import CompilerError
from doomgen.tools.zdbsp import run_zdbsp
from doomgen.wad.file import InvalidWad, WadFile, is_archive
from doomgen.wad.mapdata import DoomMapData
from doomgen.wad.resources import merge

if TYPE_CHECKING:
    from doomgen.map.map import Map

RECIPES = "DOOMGEN"
"""The lump with the JSON of every map, by map name."""


@dataclass(frozen=True)
class BuiltMap(Assembly):
    """Finished map data, with the plan and the description it came from."""

    plan: MapPlan
    recipe: Map

    def save(self, path: str | Path, nodes: bool = True) -> None:
        """Write a WAD with this map, or an archive if the path ends in `.pk3`.

        Without `nodes`, it is much faster, but only ZDoom, GZDoom and ViZDoom load
        the map.
        """
        write_wad(path, [self], nodes)

    def to_bytes(self, nodes: bool = True) -> bytes:
        """What `save` writes, for example to send it somewhere."""
        with TemporaryDirectory() as folder:
            path = Path(folder) / "map.wad"
            self.save(path, nodes)
            return path.read_bytes()

    def _repr_svg_(self) -> str:
        """What notebooks show."""
        return self.plan.to_svg()

    def save_config(self, path: str | Path, **settings: Any) -> None:
        """Write a ViZDoom config for the WAD that has the same name.

        The `settings` are those of ViZDoom, such as `episode_timeout=2100`.
        """
        path = Path(path)
        defaults = {
            "doom_scenario_path": path.with_suffix(".wad").name,
            "doom_map": self.data.name,
            "available_buttons": BUTTONS,
            "available_game_variables": list_variables(self.plan.variables),
        }
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(write_config(defaults | settings), encoding="utf-8")


def write_wad(
    path: str | Path, maps: Sequence[BuiltMap | DoomMapData], nodes: bool = True
) -> bool:
    """Write a WAD or `.pk3` with several maps; False if it has no nodes.

    It also holds the description of every map, for `Map.from_wad`. Raises
    `ValueError` if the maps use the same name for different things, or if they
    are for an engine that cannot read the file. Raises `CompilerError` if
    requested nodes cannot be built for Vanilla or Boom.
    """
    built = [found for found in maps if isinstance(found, BuiltMap)]
    required = {
        found.recipe.engine for found in built if not found.recipe.engine.is_zdoom
    }
    if required and is_archive(path):
        raise ValueError(
            f"{', '.join(sorted(required))} cannot read {path}; save it as a .wad"
        )
    data = [found.data if isinstance(found, BuiltMap) else found for found in maps]
    names = [found.name for found in data]
    if len({*names}) < len(names):
        raise ValueError(f"every map needs a `name` of its own, not {', '.join(names)}")
    lumps = _common_lumps(built)
    for found in data:
        lumps += [(found.name, b""), *found.format.write(found).items()]
    return _save(Path(path), WadFile(tuple(lumps)), nodes, bool(required))


def _save(path: Path, wad: WadFile, nodes: bool, required: bool) -> bool:
    if not is_archive(path) and not (nodes and required):
        wad.save(path)
        return nodes and run_zdbsp(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as folder:
        inside = Path(folder) / "maps.wad"
        wad.save(inside)
        has_nodes = nodes and run_zdbsp(inside)
        if is_archive(path):
            WadFile.read(inside).save(path)
        elif has_nodes:
            inside.replace(path)
        else:
            raise CompilerError(
                f"could not build nodes for {path}; Vanilla and Boom require nodes"
            )
    return has_nodes


def read_recipe(path: str | Path, name: str | None = None) -> str:
    """The description of a map in a WAD, by default of the first one, as JSON.

    Raises `InvalidWad` if there is none.
    """
    stored = dict(WadFile.read(path).others).get(RECIPES, b"{}")
    try:
        recipes = json.loads(stored)
    except ValueError as error:
        raise InvalidWad(f"{path} has damaged recipes: {error}") from error
    if not (recipes and isinstance(recipes, dict)):
        raise InvalidWad(f"{path} has no maps with a recipe of DoomGen")
    name = name or next(iter(recipes))
    if name not in recipes:
        raise InvalidWad(f"{path} has no recipe for {name}, only {', '.join(recipes)}")
    return json.dumps(recipes[name])


def _common_lumps(maps: Sequence[BuiltMap]) -> list[tuple[str, bytes]]:
    """What comes before the maps."""
    if not maps:
        return []
    infos = [
        found.recipe.info.to_code(found.data.name)
        for found in maps
        if found.recipe.info
    ]
    resources = merge(found.recipe.resources for found in maps)
    lumps = resources.with_info("\n".join(infos)).to_lumps()
    recipes = {found.data.name: json.loads(found.recipe.to_json()) for found in maps}
    return [*lumps, (RECIPES, json.dumps(recipes).encode("utf-8"))]
