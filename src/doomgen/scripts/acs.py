"""Pythonic ACS (Action Code Script) generation."""

from __future__ import annotations

import itertools
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from textwrap import indent
from typing import Any, TypeAlias

from doomgen.engine.source import Token, tokens, without_comments


class ScriptType(StrEnum):
    """When a script runs, by ACC's names for the engine's `SCRIPT_EVENTS`."""

    OPEN = "OPEN"  # The map opens
    ENTER = "ENTER"  # A player enters
    RESPAWN = "RESPAWN"  # A player respawns
    DEATH = "DEATH"  # A player dies
    LIGHTNING = "LIGHTNING"  # Lightning strikes
    UNLOADING = "UNLOADING"  # The map ends
    DISCONNECT = "DISCONNECT"  # A player leaves; takes one argument
    RETURN = "RETURN"  # A player returns to the map
    VOID = "VOID"  # Only when it is called


Scalar: TypeAlias = bool | int | float | str
Constant: TypeAlias = Scalar | tuple[Scalar, ...]

_ESCAPES = str.maketrans({"\\": r"\\", '"': r"\"", "\n": r"\n", "\r": r"\r"})
"""How quoted text stores what it cannot contain."""


class VariableScope(StrEnum):
    """How long a variable keeps its value."""

    MAP = "map"
    WORLD = "world"  # Until the hub is left
    GLOBAL = "global"  # Across all maps


@dataclass(frozen=True)
class ACSVariable:
    """A variable outside of scripts; those that outlive the map have an index."""

    name: str
    var_type: str
    scope: VariableScope
    initial: Any = None
    index: int | None = None

    def __post_init__(self) -> None:
        if self.scope is VariableScope.MAP:
            return
        if self.index is None:
            raise ValueError(f"{self.scope} variable {self.name!r} must have an index")
        if self.initial is not None:
            raise ValueError(
                f"{self.scope} variable {self.name!r} cannot have an initial value"
            )

    def to_code(self) -> str:
        if self.scope is not VariableScope.MAP:
            return f"{self.scope} {self.var_type} {self.index}:{self.name};"
        if self.initial is None:
            return f"{self.var_type} {self.name};"
        is_code = self.var_type != "str" and isinstance(self.initial, str)
        value = self.initial if is_code else _literal(self.initial)
        return f"{self.var_type} {self.name} = {value};"


@dataclass(frozen=True)
class ACSScript:
    """A script; actions start it by its number."""

    number: int | None
    """Free ones get numbers when the code is put together."""
    script_type: ScriptType
    body: str
    args: Sequence[str] = ()

    def to_code(self, number: int) -> str:
        header = f"script {number}"
        if self.args or self.script_type is ScriptType.VOID:
            header += f" ({', '.join(f'int {name}' for name in self.args) or 'void'})"
        if self.script_type is not ScriptType.VOID:
            header += f" {self.script_type}"
        return f"{header}\n{{\n{indent(self.body.strip(), '    ')}\n}}"


class ACSBuilder:
    """Collects the scripts of a map."""

    def __init__(self) -> None:
        self.scripts: list[ACSScript] = []
        self.includes: list[str] = []
        self.variables: list[ACSVariable] = []
        self.global_code_blocks: list[str] = []
        self.constants: dict[str, Constant] = {}
        self.files: dict[str, str] = {}
        """The code of files by the name with which other code includes them."""

    @property
    def is_empty(self) -> bool:
        """Whether there is nothing to compile."""
        return not (self.scripts or self.variables or self.global_code_blocks)

    @property
    def words(self) -> frozenset[str]:
        """Every name and number in the code."""
        return frozenset(re.findall(r"\w+", self._all_code))

    @property
    def global_variables(self) -> dict[str, int]:
        """The index of every global variable by name."""
        return {
            name: index
            for code in (self.to_code(), *self.files.values())
            for name, index in _globals(code)
        }

    @property
    def _all_code(self) -> str:
        """The source together with all included files, without comments."""
        return "\n".join(map(without_comments, [self.to_code(), *self.files.values()]))

    def add_files(self, files: Mapping[str, str]) -> None:
        """Add files that the code includes."""
        for name, code in files.items():
            if self.files.setdefault(name, code) != code:
                raise ValueError(f"there is already another file {name}")

    def add_global_code(self, code: str) -> ACSBuilder:
        """Add a raw top-level ACS block."""
        self.global_code_blocks.append(code)
        return self

    def add_constants(self, constants: Mapping[str, Constant]) -> None:
        """Add names for numbers, for texts, and for rows of them, which get arrays."""
        for name, value in constants.items():
            if value == ():
                raise ValueError(f"the constant {name} has no values")
            # 1 and 1.0 are equal in Python, but not in ACS.
            known = self.constants.setdefault(name, value)
            if _define(name, known) != _define(name, value):
                raise ValueError(f"there is already another constant {name}")

    def add_include(self, filename: str) -> ACSBuilder:
        """Add an ACS include."""
        self.includes.append(filename)
        return self

    def add_variable(
        self,
        name: str,
        var_type: str = "int",
        scope: VariableScope = VariableScope.MAP,
        initial: Any = None,
        index: int | None = None,
    ) -> ACSBuilder:
        """Add a variable for all scripts."""
        self.variables.append(ACSVariable(name, var_type, scope, initial, index))
        return self

    def add_script(
        self,
        script_type: ScriptType,
        body: str,
        number: int | None = None,
        args: Sequence[str] = (),
    ) -> None:
        """Add a script; by default, its number is above all others in the code."""
        if number in self._given_numbers:
            raise ValueError(f"there is already a script {number}")
        self.scripts.append(ACSScript(number, script_type, body, tuple(args)))

    @property
    def numbers(self) -> frozenset[int]:
        """The numbers by which actions start scripts."""
        return frozenset(self._given_numbers.union(self._own_numbers))

    @property
    def _own_numbers(self) -> list[int]:
        """The number of every script in `scripts`."""
        free = itertools.count(max(self._given_numbers, default=0) + 1)
        return [
            next(free) if script.number is None else script.number
            for script in self.scripts
        ]

    @property
    def _given_numbers(self) -> set[int]:
        """The numbers in the code, and those of scripts that got one."""
        given = {script.number for script in self.scripts if script.number is not None}
        return given.union(
            int(number.value)
            for code in (*self.global_code_blocks, *self.files.values())
            for keyword, number in itertools.pairwise(_top_level(code))
            if keyword.kind == "word"
            and keyword.value.lower() == "script"
            and number.kind == "word"
            and number.value.isdecimal()
        )

    def to_code(self, constants: Mapping[str, Constant] | None = None) -> str:
        """The complete source, with more `constants` that all scripts can use."""
        known = {**self.constants, **(constants or {})}
        scripts = [
            script.to_code(number)
            for script, number in zip(self.scripts, self._own_numbers, strict=True)
        ]
        groups = [
            [f'#include "{name}"' for name in self.includes],
            [_define(name, value) for name, value in known.items()],
            [variable.to_code() for variable in self.variables],
            *([block] for block in self.global_code_blocks),
            *([script] for script in scripts),
        ]
        return "\n".join(line for group in groups if group for line in [*group, ""])


def _top_level(code: str) -> Iterator[Token]:
    """ACS outside script bodies, functions and array initializers."""
    depth = 0
    for token in tokens(code):
        if token.is_sign("{"):
            depth += 1
        elif token.is_sign("}"):
            depth = max(0, depth - 1)
        elif not depth:
            yield token


def _globals(code: str) -> Iterator[tuple[str, int]]:
    found = _top_level(code)
    for token in found:
        if token.kind != "word" or token.value.lower() != "global":
            continue
        _type = next(found, None)
        for index in found:
            if index.is_sign(";"):
                break
            if index.kind != "word" or not index.value.isdecimal():
                continue
            if next(found, None) != Token("sign", ":"):
                break
            name = next(found, None)
            if name and name.kind == "word":
                yield name.value.partition("[")[0], int(index.value)


def _define(name: str, value: Constant) -> str:
    if isinstance(value, (int, float, str)):
        return f"#define {name} {_literal(value)}"
    kind = "str" if any(isinstance(item, str) for item in value) else "int"
    return f"{kind} {name}[{len(value)}] = {{{', '.join(map(_literal, value))}}};"


def _literal(value: Scalar) -> str:
    if isinstance(value, str):
        return f'"{value.translate(_ESCAPES)}"'
    return f"{value:f}" if isinstance(value, float) else str(int(value))
