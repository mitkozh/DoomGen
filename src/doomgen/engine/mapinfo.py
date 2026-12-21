"""Reading the numbers of things from `MAPINFO`."""

from __future__ import annotations

import re

_BLOCK = re.compile(r"DoomEdNums\s*\{(.*?)\}", re.S | re.I)
_ENTRY = re.compile(r"(?<![-\w])(\d+)\s*=\s*([^,\s]+)")


def read_numbers(text: str) -> list[tuple[int, str]]:
    """Editor number and class name of every kind of thing; without comments."""
    entries = _ENTRY.findall("\n".join(_BLOCK.findall(text)))
    return sorted(
        (int(number), name.strip('"$'))
        for number, name in entries
        if name.lower() != "none"
    )
