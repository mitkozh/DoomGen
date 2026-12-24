"""Playability checks on a finished site."""

from doomgen.construction.checks.areas import (
    HeightCheck,
    RangeCheck,
    ReachabilityCheck,
    SpaceCheck,
)
from doomgen.construction.checks.base import Check
from doomgen.construction.checks.engines import (
    AdditionCheck,
    EngineCheck,
    FormatCheck,
)
from doomgen.construction.checks.portals import StoreyCheck
from doomgen.construction.checks.scripts import ScriptCheck, StarterCheck
from doomgen.construction.checks.textures import TextureCheck, TextureKindCheck
from doomgen.construction.checks.things import (
    ArrivalCheck,
    KindCheck,
    OverlapCheck,
    PositionCheck,
    SizeCheck,
    StartCheck,
)
from doomgen.construction.checks.triggers import ExitCheck, TagCheck
from doomgen.construction.checks.walks import (
    BlockedCheck,
    HeadroomCheck,
    StepCheck,
    TrapCheck,
    WidthCheck,
)

CHECKS: tuple[Check, ...] = (
    FormatCheck(),
    EngineCheck(),
    AdditionCheck(),
    SpaceCheck(),
    RangeCheck(),
    HeightCheck(),
    StoreyCheck(),
    TextureCheck(),
    TextureKindCheck(),
    StepCheck(),
    HeadroomCheck(),
    WidthCheck(),
    TagCheck(),
    StarterCheck(),
    KindCheck(),
    PositionCheck(),
    SizeCheck(),
    OverlapCheck(),
    ArrivalCheck(),
    StartCheck(),
    ReachabilityCheck(),
    BlockedCheck(),
    TrapCheck(),
    ExitCheck(),
    ScriptCheck(),
)

__all__ = ["CHECKS", "Check"]
