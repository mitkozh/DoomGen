"""Random numbers that can be repeated."""

from __future__ import annotations

import zlib
from collections.abc import Sequence
from typing import TypeVar

import numpy as np

T = TypeVar("T")


def stable_rng(seed: int, *parts: object) -> np.random.Generator:
    """Random numbers that only depend on the seed and a key."""
    keys = [zlib.crc32(str(part).encode("utf-8")) for part in parts]
    return np.random.default_rng([int(seed) & 0xFFFFFFFF, *keys])


def pick(items: Sequence[T], rng: np.random.Generator) -> T:
    return items[int(rng.integers(len(items)))]
