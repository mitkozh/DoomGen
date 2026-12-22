"""Lindenmayer systems: strings that grow by rules, and the drawings they stand for."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

import numpy as np
from shapely.geometry import MultiLineString

from doomgen.algorithms.randomness import pick
from doomgen.shapes import XY


def rewrite(
    axiom: str,
    rules: Mapping[str, Sequence[str]],
    iterations: int,
    rng: np.random.Generator,
    longest: int,
) -> str:
    """Replace all symbols at once, again and again.

    If a symbol has several replacements, each of them has the same chance every time.
    Raises `ValueError` if the string gets longer than `longest`.
    """
    text = axiom
    for _ in range(iterations):
        text = "".join(pick(rules[one], rng) if one in rules else one for one in text)
        if len(text) > longest:
            raise ValueError(f"grows to more than {longest} symbols")
    return text


def draw(text: str, angle: float) -> MultiLineString:
    """The lines of a turtle that follows the symbols and starts upwards.

    Capitals draw a line of length 1, except for `X`, `Y` and `Z`. `f` moves without
    one. `+` turns left, `-` right and `|` around. `[` remembers the place and `]`
    goes back there. All other symbols do nothing.
    """
    place: XY = (0.0, 0.0)
    heading = 90.0
    waiting: list[tuple[XY, float]] = []
    lines: list[tuple[XY, XY]] = []
    turns = {"+": angle, "-": -angle, "|": 180.0}
    for symbol in text:
        if symbol in turns:
            heading += turns[symbol]
        elif symbol == "[":
            waiting.append((place, heading))
        elif symbol == "]":
            if waiting:
                place, heading = waiting.pop()
        elif symbol == "f" or (symbol.isupper() and symbol not in "XYZ"):
            turn = math.radians(heading)
            following = place[0] + math.cos(turn), place[1] + math.sin(turn)
            if symbol != "f":
                lines.append((place, following))
            place = following
    return MultiLineString(lines)
