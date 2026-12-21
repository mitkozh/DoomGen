"""Reading the size and behavior of actors from `DECORATE` and `ZSCRIPT`."""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from itertools import takewhile
from typing import Any, NoReturn

from doomgen.engine.source import Token, tokens

NO_COLLISION = frozenset({"noblockmap", "noclip", "nointeraction", "thruactors"})
HANGING = "spawnceiling"
FLAGS_READ = NO_COLLISION | {HANGING, "ismonster", "solid"}
"""Out of hundreds of flags, those that decide where something fits."""
COMBINATIONS = {
    "monster": frozenset({"ismonster", "solid"}),
    "projectile": frozenset({"noblockmap"}),
}
"""Words that set several flags, from the engine's `thingdef_properties.cpp`."""
PROPERTIES = {
    "radius": "radius",
    "height": "height",
    "maxstepheight": "step_height",
    "health": "health",
    "speed": "speed",
}
"""The setting of an `Actor` for every property that is read."""
DECLARATIONS = frozenset({"action", "const", "native", "var"})
"""Words that begin a statement up to the next semicolon."""


@dataclass(frozen=True)
class Actor:
    """A kind of thing; sizes are in map units.

    `item` is the kind of item, such as `Key` or `Weapon`, or empty.
    """

    name: str
    parent: str = ""
    item: str = ""
    radius: float = 20
    height: float = 16
    step_height: float = 24
    health: int = 1000
    speed: float = 0
    flags: frozenset[str] = field(default=frozenset())

    @property
    def is_solid(self) -> bool:
        """Whether it stands in the way of players."""
        return "solid" in self.flags and not self.flags & {*NO_COLLISION, HANGING}

    @property
    def is_monster(self) -> bool:
        return "ismonster" in self.flags

    @property
    def group(self) -> str:
        """`Monster`, the kind of item, or empty for everything else."""
        return "Monster" if self.is_monster else self.item


@dataclass(frozen=True)
class Definition:
    """An actor as it is written in `DECORATE` or `ZSCRIPT`."""

    name: str
    parent: str
    replaces: str
    number: int | None
    body: tuple[Token, ...]
    """Its settings, without its states and functions."""


class ActorReader:
    """Works out what actors inherit from each other and from `known` ones."""

    def __init__(
        self, text: str, known: Mapping[str, Actor] | None = None, zscript: str = ""
    ):
        """`text` is that of `DECORATE`."""
        self.definitions = {
            definition.name.lower(): definition for definition in _definitions(text)
        }
        self.definitions |= self._find_actors(_classes(zscript), known or {})
        self._unread = dict(self.definitions)
        self._actors = {name.lower(): actor for name, actor in (known or {}).items()}

    def actors(self) -> dict[str, Actor]:
        """The actors in the text, by name."""
        found = map(self.actor, self.definitions)
        return {actor.name: actor for actor in found}

    def actor(self, name: str) -> Actor:
        """Raises `ValueError` if it or a parent is unknown or cannot be read."""
        key = name.lower()
        if definition := self._unread.pop(key, None):
            self._actors[key] = self._read(definition)
        if key not in self._actors:
            is_loop = key in self.definitions
            reason = "inherits from itself" if is_loop else "is unknown"
            raise ValueError(f"the actor {name!r} {reason}")
        return self._actors[key]

    def _find_actors(
        self, classes: Iterable[Definition], known: Mapping[str, Actor]
    ) -> dict[str, Definition]:
        """Those of the classes that inherit from an actor, by name."""
        others = {found.name.lower(): found for found in classes}
        actors = {"actor", *self.definitions, *map(str.lower, known)}
        while more := {
            name for name in others.keys() - actors if others[name].parent in actors
        }:
            actors |= more
        return {name: found for name, found in others.items() if name in actors}

    def _read(self, definition: Definition) -> Actor:
        is_root = definition.name.lower() == "actor"
        parent = Actor("Actor") if is_root else self.actor(definition.parent)
        actor = replace(
            parent,
            name=definition.name,
            parent="" if is_root else parent.name,
            item=definition.name if parent.name == "Inventory" else parent.item,
        )
        body = iter(definition.body)
        for token in body:
            if token.is_sign("+", "-"):
                flag = FLAGS_READ & {next(body, token).value.lower()}
                flags = actor.flags | flag if token.value == "+" else actor.flags - flag
                actor = replace(actor, flags=flags)
            elif token.kind == "word":
                actor = self._apply(actor, token.value.lower(), body)
        return actor

    def _apply(self, actor: Actor, word: str, following: Iterator[Token]) -> Actor:
        """The actor after a word; what belongs to it comes next."""
        if word in DECLARATIONS:
            deque(takewhile(lambda token: not token.is_sign(";"), following), maxlen=0)
            return actor
        if word in PROPERTIES:
            value = _read_number(actor.name, word, following)
            changes: dict[str, Any] = {PROPERTIES[word]: value}
            return replace(actor, **changes)
        if word == "skip_super":
            origin = self.actor("Actor")
            return replace(
                origin, name=actor.name, parent=actor.parent, item=actor.item
            )
        if word == "clearflags":
            return replace(actor, flags=frozenset())
        return replace(actor, flags=actor.flags | COMBINATIONS.get(word, frozenset()))


def _read_number(actor: str, name: str, following: Iterator[Token]) -> float:
    token = next(following, None)
    sign = -1 if token and token.is_sign("-") else 1
    if sign < 0:
        token = next(following, None)
    try:
        value = sign * float(token.value if token else "")
    except ValueError:
        found = repr(token.value) if token else "nothing"
        message = f"{name} of the actor {actor!r} has to be a number, not {found}"
        raise ValueError(message) from None
    if value.is_integer():
        return int(value)
    if name == "health":
        raise ValueError(f"health of the actor {actor!r} has to be a whole number")
    return value


def _definitions(code: str) -> Iterator[Definition]:
    """The actors in the code; everything else at the top level is left out."""
    found = tokens(code)
    for token in found:
        if token.is_sign("{"):
            _skip_block(found)
        elif token.kind == "word" and token.value.lower() == "actor":
            yield _read_definition(found)


def _classes(code: str) -> Iterator[Definition]:
    """The classes in ZScript, whether they are actors or not."""
    found = tokens(code)
    previous = ""
    for token in found:
        word = token.value.lower() if token.kind == "word" else ""
        if token.is_sign("{"):
            _skip_block(found)
        elif word == "class" and previous not in ("extend", "mixin"):
            yield _read_class(found)
        previous = word


def _read_class(found: Iterator[Token]) -> Definition:
    name = _next(found).value
    parent, replaces = "", ""
    for token in iter(lambda: _next(found, name), Token("sign", "{")):
        if token.is_sign(":"):
            parent = _next(found, name).value.lower()
        elif token.value.lower() == "replaces":
            replaces = _next(found, name).value
    return Definition(name, parent, replaces, None, tuple(_read_defaults(found, name)))


def _read_defaults(found: Iterator[Token], name: str) -> Iterator[Token]:
    """The tokens in the `Default` block of a class, up to the end of the class."""
    previous = ""
    for token in iter(lambda: _next(found, name), Token("sign", "}")):
        if token.is_sign("{") and previous == "default":
            yield from _read_body(found, name)
        elif token.is_sign("{"):
            _skip_block(found)
        previous = token.value.lower()


def _read_definition(found: Iterator[Token]) -> Definition:
    name = _next(found).value
    parent, replaces, number = "Actor", "", None
    for token in iter(lambda: _next(found, name), Token("sign", "{")):
        if token.is_sign(":"):
            parent = _next(found, name).value
        elif token.value.lower() == "replaces":
            replaces = _next(found, name).value
        elif token.value.isdigit():
            number = int(token.value)
    return Definition(name, parent, replaces, number, tuple(_read_body(found, name)))


def _read_body(found: Iterator[Token], name: str) -> Iterator[Token]:
    """The tokens up to the end of an actor, without blocks such as its states."""
    for token in iter(lambda: _next(found, name), Token("sign", "}")):
        if token.is_sign("{"):
            _skip_block(found)
        else:
            yield token


def _skip_block(found: Iterator[Token]) -> None:
    """Go on to the end of a block, whose opening brace is already read."""
    depth = 1
    while depth:
        token = _next(found)
        depth += token.is_sign("{") - token.is_sign("}")


def _next(found: Iterator[Token], actor: str = "") -> Token:
    return next(found, None) or _report_end(actor)


def _report_end(actor: str) -> NoReturn:
    place = f"the actor {actor!r}" if actor else "a definition"
    raise ValueError(f"{place} has no end")
