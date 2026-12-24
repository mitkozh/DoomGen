"""Checks on the names of textures."""

from __future__ import annotations

from collections.abc import Iterable, Iterator

from doomgen.construction.borders import WallBorder, WindowBorder
from doomgen.construction.checks.base import Check
from doomgen.construction.finished import FinishedSite
from doomgen.construction.movement import Movement
from doomgen.engine import FLATS, TEXTURES
from doomgen.problems import did_you_mean


class TextureCheck(Check):
    """Reports names that neither the game nor the resources have."""

    def run(self, site: FinishedSite, movement: Movement) -> None:
        known = FLATS.union(TEXTURES, site.resources.texture_names)
        for part, texture in (*find_flats(site), *find_wall_textures(site)):
            if texture.upper() not in known:
                hint = did_you_mean(texture.upper(), sorted(known))
                site.problems.warn(part, f"unknown texture {texture!r}", hint)


class TextureKindCheck(Check):
    """Reports textures on the wrong surface for engines that tell them apart."""

    def run(self, site: FinishedSite, movement: Movement) -> None:
        if site.engine.is_zdoom:
            return
        for found, others, place in (
            (find_flats(site), TEXTURES.keys() - FLATS, "walls"),
            (find_wall_textures(site), FLATS - TEXTURES.keys(), "floors"),
        ):
            for part, texture in found:
                if texture.upper() in others:
                    message = f"{texture!r} is only for {place} in {site.engine}"
                    site.problems.error(part, message)


def find_flats(site: FinishedSite) -> Iterator[tuple[object, str]]:
    """What floors and ceilings show, with the part that wants it."""
    for name, part in site.owners.items():
        yield from _with(part, site.plan.config(name).style.flats)
    for closet in site.closets:
        yield from _with(closet.owner, closet.flats)


def find_wall_textures(site: FinishedSite) -> Iterator[tuple[object, str]]:
    """What walls and the sky show, with the part that wants it."""
    if site.info and site.info.sky:
        yield "Map", site.info.sky
    for name, part in site.owners.items():
        yield from _with(part, site.plan.config(name).style.wall_textures)
    for closet in site.closets:
        yield from _with(closet.owner, closet.wall_textures)
    for link in site.plan.borders:
        if isinstance(link.border, WindowBorder | WallBorder):
            yield from _with(link.owner, {link.border.texture or "-"} - {"-"})


def _with(part: object, textures: Iterable[str]) -> Iterator[tuple[object, str]]:
    return ((part, texture) for texture in sorted(textures))
