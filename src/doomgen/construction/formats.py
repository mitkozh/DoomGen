"""Which map format can store a map."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from functools import lru_cache
from typing import TYPE_CHECKING

from doomgen.engine import Engine
from doomgen.engine.actions import Action, Trigger
from doomgen.engine.specials import LinedefFlags
from doomgen.wad.formats import BOOM, DOOM, HEXEN, UDMF, MapFormat
from doomgen.wad.mapdata import Linedef

if TYPE_CHECKING:
    from doomgen.construction.finished import FinishedSite


FORMATS: dict[Engine, tuple[MapFormat, ...]] = {
    Engine.VIZDOOM: (DOOM, HEXEN, UDMF, BOOM),
    Engine.GZDOOM: (DOOM, HEXEN, UDMF, BOOM),
    Engine.BOOM: (BOOM, DOOM),
    Engine.VANILLA: (DOOM,),
}
"""What each engine reads, starting with the first choice for a map."""


def choose_format(site: FinishedSite) -> MapFormat:
    """The simplest format that stores everything and that the engine reads."""
    formats = FORMATS[site.engine]
    if site.engine.limits:
        return formats[0]
    fitting = (format for format in formats if not any(find_losses(site, format)))
    return next(fitting, UDMF)


def find_losses(site: FinishedSite, format: MapFormat) -> Iterator[tuple[object, str]]:
    """What a format cannot store, with the part that needs it."""
    if not site.scripts.is_empty and not format.has_scripts:
        yield "Scripts", f"{format.name} format has no scripts"
    yield from _find_lost_actions(site, format)
    yield from _find_lost_things(site, format)
    for name, owner in site.owners.items():
        if not format.has_text_fields and (fields := site.plan.config(name).fields()):
            yield owner, _describe(fields)
    for link in site.plan.borders:
        if not format.has_text_fields and link.border.extra:
            yield link.owner, _describe(link.border.extra)
        if not format.has_text_fields and link.border.line_id and link.border.action:
            yield link.owner, "only UDMF has ids of lines with an action"
        if lost := link.border.flags & ~format.line_flags:
            flags = LinedefFlags(lost).name
            yield link.owner, f"{format.name} format has no line flag {flags}"


def _find_lost_things(
    site: FinishedSite, format: MapFormat
) -> Iterator[tuple[object, str]]:
    for thing in site.things:
        if not format.has_thing_actions and thing.has_action_fields:
            yield (
                thing.owner,
                f"{format.name} format has no ids, heights and actions of things",
            )
        try:
            format.thing_flags(thing.flags)
        except ValueError as error:
            yield thing.owner, str(error)
        if not format.has_text_fields and thing.extra:
            yield thing.owner, _describe(thing.extra)
    if not format.has_thing_actions:
        for block in site.polyobjects:
            yield block.owner, f"{format.name} format has no moving walls"


def _find_lost_actions(
    site: FinishedSite, format: MapFormat
) -> Iterator[tuple[object, str]]:
    for owner, action, trigger in site.line_actions:
        try:
            write_action(format, site.number_action(action), trigger)
        except ValueError as error:
            yield owner, str(error)
    for owner, action in site.actions:
        highest = max(site.number_action(action).numbers, default=0)
        if highest > format.highest_argument:
            limit = format.highest_argument
            yield owner, f"{format.name} format has no arguments above {limit}"


@lru_cache(maxsize=1024)
def write_action(format: MapFormat, action: Action, trigger: Trigger) -> Linedef:
    """A line with this action. Raises `ValueError` if the format has none."""
    line = Linedef(0, 0, 0, -1, 0, 0, 0, ())
    format.set_action(line, action, trigger)
    return line


def needs_tag(format: MapFormat, action: Action, trigger: Trigger) -> bool:
    """Whether the format only has a line type for tagged areas."""
    if action.tag or action.tag_position is None:
        return False
    action = action.with_numbers(lambda kind, name: 1)
    try:
        without, tagged = (
            write_action(format, choice, trigger).special
            for choice in (action, action.with_tag(1))
        )
    except ValueError:
        return False
    return without == tagged


def _describe(fields: Iterable[str]) -> str:
    return f"only UDMF has {', '.join(sorted(fields))}"
