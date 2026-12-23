"""A map on which every part is in its place."""

from __future__ import annotations

from dataclasses import fields
from functools import cached_property, lru_cache

from doomgen.construction.formats import choose_format
from doomgen.construction.numbering import Numbering
from doomgen.construction.state import SiteState
from doomgen.engine.actions import Action
from doomgen.scripts.acs import Constant
from doomgen.tools.acc import Acc
from doomgen.wad.formats import MapFormat


class FinishedSite(SiteState):
    """A site that no part changes any more, with what depends on all of them."""

    def __init__(self, site: SiteState):
        super().__init__(
            **{field.name: getattr(site, field.name) for field in fields(SiteState)}
        )

    @cached_property
    def format(self) -> MapFormat:
        """What the map is written in."""
        return self.chosen_format or choose_format(self)

    @cached_property
    def numbers(self) -> Numbering:
        """Numbers for all tags and ids."""
        return Numbering(self)

    def number_action(self, action: Action) -> Action:
        """The action with numbers in place of names."""
        return self.numbers.number_action(action)

    @property
    def script_source(self) -> str:
        """The scripts, with a constant for every named tag and id."""
        known: dict[str, Constant] = {}
        for numbers in self.numbers.values():
            rows = numbers.rows
            known |= numbers.constants
            known |= {name: rows[name] for name in rows if name in self.scripts.words}
        return self.scripts.to_code(known)

    def compile_scripts(self) -> bytes:
        """Raises `CompilerError` if there are mistakes in them."""
        return _compile(self.script_source, tuple(self.scripts.files.items()))


@lru_cache(maxsize=1)
def _compile(source: str, files: tuple[tuple[str, str], ...]) -> bytes:
    """Bytecode of the last source, which is needed to check it and to build."""
    return Acc().compile(source, files=dict(files))
