"""Turning pieces of areas into areas of their own."""

from __future__ import annotations

from collections.abc import Iterable

from doomgen.construction.areas import AreaConfig
from doomgen.construction.site import Site
from doomgen.parts.base import Named, Part
from doomgen.shapes import Region, overlap


def find_piece(part: Part, site: Site, area: str, outline: Region) -> Region | None:
    """The part of an outline that is in an area; reports problems."""
    if not site.has_space(part, area):
        return None
    region = overlap(site.plan.region(area), outline)
    if region.is_empty:
        site.error(part, f"is outside of {area!r}")
        return None
    return region


def add_pieces(
    part: Named, site: Site, area: str, outlines: Iterable[Region], config: AreaConfig
) -> None:
    """Turn outlines in an area into areas that the name of the part stands for.

    They are called like the part, with `/1` for the first one, and so on.
    """
    for number, outline in enumerate(outlines, 1):
        name = f"{part.name}/{number}"
        site.join_group(part.name, name)
        site.inlay(part, name, area, outline, config)


def settle(
    part: Named, site: Site, area: str, outline: Region | None, config: AreaConfig
) -> str | None:
    """Give new settings to a piece of an area, or to all of it without an outline.

    Returns the name of the area with the settings.
    """
    if outline is None:
        site.plan.configure(area, config)
        return area
    region = find_piece(part, site, area, outline)
    if region and site.inlay(part, part.name, area, region, config):
        return part.name
    return None
