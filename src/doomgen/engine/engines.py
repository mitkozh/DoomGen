"""The programs that maps are made for."""

from __future__ import annotations

from enum import StrEnum

from doomgen.engine.tables import ENGINE_LIMITS, EngineLimits


class Engine(StrEnum):
    """The program that a map is played in."""

    VIZDOOM = "vizdoom"
    GZDOOM = "gzdoom"
    BOOM = "boom"
    VANILLA = "vanilla"

    @property
    def is_zdoom(self) -> bool:
        """Whether it is ZDoom or was made from it."""
        return self.limits is None

    @property
    def limits(self) -> EngineLimits | None:
        """What it knows, or None if it can use everything that parts offer."""
        return ENGINE_LIMITS.get(self.value)
