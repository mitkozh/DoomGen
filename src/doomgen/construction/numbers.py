"""Numbers for tags and ids that were given as names."""

from __future__ import annotations

import itertools
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping

from doomgen.construction.areas import Tag

_NUMBERED = re.compile(r"(?P<name>.*\w)\W+(?P<number>0|[1-9]\d*)")


class Numbers:
    """Gives every name a number that nothing else uses.

    Numbers up to 255 come first, as actions in Hexen format take no higher ones.
    """

    def __init__(
        self, prefix: str, used: Iterable[Tag], counts: Mapping[Tag, int] | None = None
    ):
        """`prefix` is that of the constants in scripts.

        Names with a count stand for that many numbers in a row.
        """
        used = tuple(used)
        self._prefix = prefix
        self._counts = counts or {}
        self._numbers: dict[str, int] = {}
        taken = {
            number
            for tag in used
            if isinstance(tag, int)
            for number in range(tag, tag + self._counts.get(tag, 1))
        }
        for tag in used:
            if isinstance(tag, str) and tag not in self._numbers:
                numbers = _find_free(taken, self._counts.get(tag, 1))
                self._numbers[tag] = numbers[0]
                taken.update(numbers)

    def __getitem__(self, tag: Tag) -> int:
        """The first number for a name."""
        return self._numbers[tag] if isinstance(tag, str) else tag

    @property
    def names(self) -> dict[str, int]:
        """The first number for every name."""
        return dict(self._numbers)

    @property
    def constants(self) -> dict[str, int]:
        """What scripts can use, such as `TAG_GATE_1`, or `TID_SPOTS_COUNT`."""
        return dict(self._constants())

    @property
    def rows(self) -> dict[str, tuple[int, ...]]:
        """What scripts can count through, such as `TAG_GATE[1]` for `gate 1`.

        There is one for all names that only differ in the number at their end, if
        these go from 0 up.
        """
        found: defaultdict[str, dict[int, int]] = defaultdict(dict)
        for name, value in self._numbers.items():
            if match := _NUMBERED.fullmatch(name):
                found[self.constant(match["name"])][int(match["number"])] = value
        return {
            constant: tuple(values[number] for number in range(len(values)))
            for constant, values in found.items()
            if values.keys() == {*range(len(values))} and constant not in self.constants
        }

    def words(self, tag: str) -> set[str]:
        """What scripts may use for a name: its constant, or that of its row."""
        match = _NUMBERED.fullmatch(tag)
        row = {self.constant(match["name"])} if match else set()
        return {self.constant(tag)} | (row & self.rows.keys())

    @property
    def collisions(self) -> list[str]:
        """Constants that stand for more than one name."""
        counts = Counter(name for name, _ in self._constants())
        return [constant for constant, count in counts.items() if count > 1]

    def constant(self, tag: str) -> str:
        """What scripts call a name, such as `TAG_NORTH_GATE`."""
        return script_constant(self._prefix, tag)

    def _constants(self) -> list[tuple[str, int]]:
        return [
            (self.constant(name), number) for name, number in self._numbers.items()
        ] + [
            (f"{self.constant(tag)}_COUNT", count)
            for tag, count in self._counts.items()
            if isinstance(tag, str)
        ]


def script_constant(prefix: str, name: str) -> str:
    """What scripts call a name, with the prefix of its `IdKind`."""
    return f"{prefix}_{re.sub(r'[^0-9A-Za-z]+', '_', name).upper()}"


def _find_free(taken: set[int], count: int) -> range:
    """The first `count` numbers in a row that are not taken."""
    starts = itertools.chain(range(256 - count, 0, -1), itertools.count(256))
    rows = (range(start, start + count) for start in starts)
    return next(row for row in rows if taken.isdisjoint(row))
