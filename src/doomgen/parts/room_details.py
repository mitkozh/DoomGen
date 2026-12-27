"""Details that the seed picks for every room."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Annotated, TypeAlias

from doomgen.algorithms.randomness import stable_rng
from doomgen.construction.areas import AreaConfig, Names, Style
from doomgen.construction.site import Site
from doomgen.defaults import (
    DETAIL_DEPTH,
    DETAIL_LIGHT,
    LAMP_TEXTURE,
    SKY_TEXTURE,
    STAGE_HEIGHT,
)
from doomgen.engine.limits import MAX_LIGHT, Share
from doomgen.parts.base import Part
from doomgen.parts.details import Balcony, Columns, Detail, Inset
from doomgen.storage import InvalidValue, Matches


def _light_from_above(texture: str) -> Callable[[str, Style], Detail]:
    """A higher ceiling with this texture and more light below."""

    def create(room: str, style: Style) -> Detail:
        light = min(style.light_level + DETAIL_LIGHT, MAX_LIGHT)
        style = replace(style, ceiling_texture=texture, light_level=light)
        return Inset(room, ceiling=DETAIL_DEPTH, style=style)

    return create


DETAILS: dict[str, Callable[[str, Style], Detail]] = {
    "skylight": _light_from_above(SKY_TEXTURE),
    "lamp": _light_from_above(LAMP_TEXTURE),
    "stage": lambda room, _: Inset(room, floor=STAGE_HEIGHT),
    "pit": lambda room, _: Inset(room, floor=-STAGE_HEIGHT),
    "columns": lambda room, _: Columns(room),
    "balcony": lambda room, _: Balcony(room),
}
"""What there is for a room, given its name and style."""

DetailKind: TypeAlias = Annotated[
    str, Matches("|".join(DETAILS), f"one of {', '.join(DETAILS)}")
]


@dataclass(frozen=True)
class RoomDetails(Part):
    """Gives rooms a skylight, a lamp, a stage, a pit, columns or a balcony.

    The seed picks one for each. Rooms that are too small or that do something
    special stay as they are.
    """

    areas: Names = ()
    """All rooms without any."""
    share: Share = 0.7
    """Of the rooms that get something."""
    kinds: tuple[DetailKind, ...] = tuple(DETAILS)

    def __post_init__(self) -> None:
        super().__post_init__()
        if not self.kinds:
            raise InvalidValue(("kinds", "needs at least one"))

    @property
    def is_decoration(self) -> bool:
        return True

    def split(self, site: Site) -> None:
        moving = {motion.area for motion in site.motions} | {*site.waiting}
        names = site.find_areas(self, self.areas)
        for room in names or [area.name for area in site.areas if not self.areas]:
            rng = stable_rng(site.seed, "details", room)
            kind = self.kinds[rng.integers(len(self.kinds))]
            config = site.plan.config(room)
            is_picked = rng.random() < self.share
            if is_picked and room not in moving and _is_plain(config):
                detail = DETAILS[kind](room, config.style)
                replace(detail, name=f"{room}-{kind}").build(site)


def _is_plain(config: AreaConfig) -> bool:
    """Whether a room does nothing that a detail could change."""
    return not (config.type or config.tag or config.damage or config.extra)
