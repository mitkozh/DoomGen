"""Changing the parts of a map that do not work."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import replace
from typing import Any

from doomgen.map.map import Map
from doomgen.parts.base import Part
from doomgen.parts.passages import Passage
from doomgen.storage import Role

TRIES = 20


def repair(broken: Map, tries: int = TRIES) -> Map:
    """The same map with other parts in place of those with errors.

    Corridors get another width, for example, and shortcuts are left out. This is for
    maps that you want to keep, as another seed is usually faster. There can still be
    errors in the end, as not every part has another that can take its place.
    """
    best = broken
    while tries > 0 and best.errors():
        better = None
        for candidate in _candidates(best.expanded()):
            tries -= 1
            if _count(candidate) < _count(best):
                better = candidate
            if better or tries <= 0:
                break
        if better is None:
            break
        best = better
    return best


def _candidates(broken: Map) -> Iterator[Map]:
    """Maps with a single change to one of the parts with errors."""
    for source in broken.culprits():
        for number, part in enumerate(broken.parts):
            if part is source:
                before, after = broken.parts[:number], broken.parts[number + 1 :]
                for others in part.alternatives():
                    parts = (
                        *_update_doors(before, part, others),
                        *others,
                        *_update_doors(after, part, others),
                    )
                    candidate = replace(broken, parts=parts)
                    if others or not _is_needed(part, candidate):
                        yield candidate


def _update_doors(
    parts: Sequence[Part], replaced: Part, others: Sequence[Part]
) -> Sequence[Part]:
    """Fix the doors of a passage that is replaced or removed.

    A door at a step of old stairs moves to the corridor that replaces them. If the
    passage is removed, its doors are removed too.
    """
    if not isinstance(replaced, Passage) or type(replaced) in map(type, others):
        return parts
    steps = f"{replaced.name}/"

    def change(role: Role, value: Any) -> Any:
        is_step = role is Role.NAME and str(value).startswith(steps)
        return replaced.name if is_step else value

    changed = [part.changed(change) for part in parts]
    return [
        part
        for part in changed
        if others
        or not isinstance(part, Passage)
        or replaced.name not in (part.start, part.end)
    ]


def _is_needed(part: Part, without: Map) -> bool:
    """Whether players need this passage to get from one of its areas to the other."""
    if not isinstance(part, Passage):
        return False
    plan = without.plan()
    if not {part.start, part.end} <= {*plan.areas}:
        return True
    return part.end not in plan.reachable(part.start)


def _count(candidate: Map) -> tuple[int, int]:
    """Prefer fewer errors, then fewer warnings."""
    errors = len(candidate.errors())
    return errors, len(candidate.problems()) - errors
