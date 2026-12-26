"""Many maps at once, such as those that agents train on."""

from __future__ import annotations

import json
import pickle
import random
from collections.abc import Callable, Iterator, Mapping
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from itertools import repeat
from pathlib import Path
from typing import Any, NamedTuple, TypeAlias

from doomgen.map.map import Map
from doomgen.map.search import Rule, is_valid

MANIFEST = "manifest.json"

Sample: TypeAlias = Callable[[random.Random, int], Mapping[str, Any]]


class Draw(NamedTuple):
    """A map and the parameters it was made with."""

    parameters: dict[str, Any]
    map: Map


@dataclass(frozen=True)
class Batch:
    """Maps from one function, with parameters that are drawn for each of them.

    The same batch always gives the same maps.
    """

    make_map: Callable[..., Map]
    """Gets the parameters and a `seed` by name."""
    sample: Sample
    """Gets a random generator and the number of the map, which starts at 0."""
    count: int
    rules: tuple[Rule, ...] = ()
    """Maps with errors, or that break one of these, are drawn again."""
    seed: int = 0
    tries: int = 100
    config: Mapping[str, Any] | None = None
    """Settings of ViZDoom; with them, every map gets a config."""
    nodes: bool = True
    """Without them, saving is much faster and only ViZDoom, ZDoom and GZDoom play."""
    details: bool = True
    """Without them, large maps save faster and the manifest has no `sightlines`,
    `distances` or `walkable_size`."""

    def __post_init__(self) -> None:
        if self.tries < 1:
            raise ValueError("a batch needs at least one of its `tries`")

    def __iter__(self) -> Iterator[Draw]:
        return map(self.draw, range(self.count))

    def draw(self, number: int) -> Draw:
        """One of the maps. Raises `ValueError` if too many break the rules."""
        for attempt in range(self.tries):
            rng = random.Random(f"{self.seed} {number} {attempt}")
            parameters = {"seed": rng.getrandbits(31), **self.sample(rng, number)}
            found = self.make_map(**parameters)
            if is_valid(found, self.rules):
                return Draw(parameters, found)
        reasons = "; ".join(str(one) for one in found.problems() if one.is_error)
        raise ValueError(
            f"map {number}: none of {self.tries} draws is good enough; "
            f"the last one {'has errors: ' + reasons if reasons else 'breaks a rule'}"
        )

    def save(self, folder: str | Path, workers: int = 1) -> list[dict[str, Any]]:
        """Write a WAD for every map, and a manifest that says what is in them.

        Several `workers` are processes, which find functions only at the top
        level of a module.
        """
        folder = Path(folder)
        if workers == 1:
            manifest = [self._save(folder, number) for number in range(self.count)]
        else:
            self._check_functions()
            with ProcessPoolExecutor(workers) as pool:
                numbers = range(self.count)
                manifest = [*pool.map(self._save, repeat(folder), numbers)]
        folder.mkdir(parents=True, exist_ok=True)
        text = json.dumps(manifest, indent=1)
        (folder / MANIFEST).write_text(text, encoding="utf-8")
        return manifest

    def _save(self, folder: Path, number: int) -> dict[str, Any]:
        """Write one map; returns its entry in the manifest."""
        parameters, found = self.draw(number)
        path = folder / f"{number:0{len(str(self.count - 1))}}.wad"
        built = found.build()
        built.save(path, self.nodes)
        if self.config is not None:
            built.save_config(path.with_suffix(".cfg"), **self.config)
        return {
            "file": path.name,
            "parameters": parameters,
            "description": built.plan.describe(details=self.details),
        }

    def _check_functions(self) -> None:
        try:
            pickle.dumps(self)
        except (pickle.PicklingError, AttributeError, TypeError) as error:
            raise ValueError(
                "several workers need functions at the top level of a module, "
                f"not a lambda or a function in another one ({error})"
            ) from error
