"""Turning pieces of areas into areas of their own."""

from __future__ import annotations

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
