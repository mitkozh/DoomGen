"""Numbers for all names on a site."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from typing import TYPE_CHECKING

from doomgen.construction.areas import Tag
from doomgen.construction.numbers import Numbers
from doomgen.engine.actions import Action, IdKind

if TYPE_CHECKING:
    from doomgen.construction.state import SiteState


class Numbering(Mapping[IdKind, Numbers]):
    """The numbers for the tags and ids that a site has right now."""

    def __init__(self, site: SiteState):
        self._scripts = site.scripts
        used = {
            IdKind.SECTOR: [config.tag for config in site.plan.areas.values()],
            IdKind.LINE: [line.border.line_id for line in site.plan.borders],
            IdKind.THING: [thing.tid for thing in site.things],
            IdKind.POLYOBJECT: [block.name for block in site.polyobjects],
        }
        for kind, tag in (found for _, action in site.actions for found in action.ids):
            used[kind].append(tag)
        self._numbers = {
            kind: Numbers(kind, tags, site.rows if kind is IdKind.THING else None)
            for kind, tags in used.items()
        }

    def __getitem__(self, kind: IdKind) -> Numbers:
        return self._numbers[kind]

    def __iter__(self) -> Iterator[IdKind]:
        return iter(self._numbers)

    def __len__(self) -> int:
        return len(self._numbers)

    def number_action(self, action: Action) -> Action:
        """The action with numbers in place of names."""
        return action.with_numbers(lambda kind, tag: self[kind][tag])

    def is_in_scripts(self, kind: IdKind, tag: Tag) -> bool:
        """Whether scripts may use a tag or id, which is unknown for bare numbers."""
        if self._scripts.is_empty or isinstance(tag, int):
            return not self._scripts.is_empty
        return not self[kind].words(tag).isdisjoint(self._scripts.words)
