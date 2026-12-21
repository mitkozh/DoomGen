"""Doom maps from code: describe the parts, and get a checked, playable WAD."""

__version__ = "0.2.0"

from doomgen.problems import MapBuildError, MapWarning, Problem

__all__ = [
    "Problem",
    "MapBuildError",
    "MapWarning",
]
