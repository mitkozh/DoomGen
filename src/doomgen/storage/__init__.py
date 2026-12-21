"""Settings that are checked when they are given and can be saved as JSON."""

from doomgen.storage.annotations import (
    AtLeast,
    Between,
    Change,
    InvalidValue,
    Known,
    Matches,
    Role,
)

__all__ = [
    "InvalidValue",
    "AtLeast",
    "Role",
    "Change",
    "Between",
    "Known",
    "Matches",
]
