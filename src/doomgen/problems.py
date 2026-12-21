"""Errors and warnings found while building a map."""

from __future__ import annotations

import warnings
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from difflib import get_close_matches


class Owner:
    """Something on a map, which problems name by its text."""


@dataclass(frozen=True)
class Problem:
    """An error or warning about one part. Only errors stop `Map.build`."""

    part: str
    message: str
    hint: str = ""
    is_error: bool = True

    def __str__(self) -> str:
        return f"{self.part}: {self.message}. {self.hint}".strip()


class MapWarning(UserWarning):
    """Issued by `Map.build` for every problem that is not an error."""


class MapBuildError(ValueError):
    """Raised by `Map.build` with all errors in `problems`."""

    def __init__(self, problems: Iterable[Problem]):
        self.problems = tuple(problems)
        super().__init__("\n".join(map(str, self.problems)))


def report(problems: Iterable[Problem]) -> None:
    """Raise `MapBuildError` on errors and issue a `MapWarning` per warning."""
    problems = tuple(problems)
    errors = [problem for problem in problems if problem.is_error]
    if errors:
        raise MapBuildError(errors)
    for problem in problems:
        warnings.warn(str(problem), MapWarning, stacklevel=4)


def did_you_mean(name: str, options: Iterable[str]) -> str:
    matches = get_close_matches(name, options, n=1)
    return f"Did you mean {matches[0]!r}?" if matches else ""


class UnknownName(ValueError):
    """A name that does not exist, with the most similar one as a hint."""

    def __init__(self, what: str, name: object, options: Iterable[str]):
        self.message = f"unknown {what} {name!r}"
        self.hint = did_you_mean(str(name), options)
        super().__init__(f"{self.message}. {self.hint}".strip())


class ProblemLog:
    """Collects problems, each of them once."""

    def __init__(self) -> None:
        self._problems: dict[Problem, object] = {}

    def __iter__(self) -> Iterator[Problem]:
        return iter(self._problems)

    def error(self, source: object, message: str, hint: str = "") -> None:
        self._add(Problem(str(source), message, hint), source)

    def warn(self, source: object, message: str, hint: str = "") -> None:
        self._add(Problem(str(source), message, hint, is_error=False), source)

    def source(self, problem: Problem) -> object:
        """What was given as the source of a problem."""
        return self._problems[problem]

    def _add(self, problem: Problem, source: object) -> None:
        self._problems.setdefault(problem, source)
