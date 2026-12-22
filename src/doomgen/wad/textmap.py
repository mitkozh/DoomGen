"""Reading the blocks and settings of text maps."""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import TypeAlias

Value: TypeAlias = bool | int | float | str
Block: TypeAlias = dict[str, Value]

_TOKEN = re.compile(
    r"""
    \s+ | //[^\n]* | /\*.*?\*/
    | "(?P<text> (?:\\.|[^"\\])* )"
    | (?P<word> [\w.+-]+ )
    | (?P<sign> . )
    """,
    re.VERBOSE | re.DOTALL | re.ASCII,
)
_WHOLE = re.compile(r"[+-]?(?:0x[0-9a-f]+|\d+)", re.IGNORECASE)
_DECIMAL = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?", re.IGNORECASE)
_ESCAPED = re.compile(r"\\(.)", re.DOTALL)
_CONTROL = {"n": "\n", "r": "\r"}


def read_blocks(source: str) -> tuple[Block, dict[str, list[Block]]]:
    """The settings of a text map, and its blocks by their kind.

    Raises `ValueError` if there is a mistake in it.
    """
    return _Reader(source).read()


class _Reader:
    def __init__(self, source: str):
        self._source = source
        self._tokens = _find_tokens(source)
        self._place = 0

    def read(self) -> tuple[Block, dict[str, list[Block]]]:
        settings: Block = {}
        blocks: dict[str, list[Block]] = {}
        while name := self._next_name(end=""):
            if self._next_sign("=", "{") == "=":
                settings[name] = self._next_value()
            else:
                blocks.setdefault(name, []).append(self._read_block())
        return settings, blocks

    def _read_block(self) -> Block:
        block: Block = {}
        while name := self._next_name(end="}"):
            self._next_sign("=")
            block[name] = self._next_value()
        return block

    def _next(self) -> tuple[str, str]:
        kind, text, self._place = next(self._tokens, ("", "", len(self._source)))
        return kind, text

    def _next_name(self, end: str) -> str:
        """The name of a setting or a block, or nothing at the `end` of them."""
        kind, text = self._next()
        if kind == "word":
            return text.lower()
        if text != end or kind == "text":
            raise self._mistake("a name", text)
        return ""

    def _next_sign(self, *signs: str) -> str:
        kind, text = self._next()
        if kind != "sign" or text not in signs:
            raise self._mistake(" or ".join(signs), text)
        return text

    def _next_value(self) -> Value:
        kind, text = self._next()
        if kind == "text":
            value: Value = _ESCAPED.sub(
                lambda match: _CONTROL.get(match[1], match[1]), text
            )
        elif text.lower() in ("true", "false"):
            value = text.lower() == "true"
        elif _WHOLE.fullmatch(text):
            value = _to_int(text)
        elif _DECIMAL.fullmatch(text):
            value = float(text)
        else:
            raise self._mistake("a value", text)
        self._next_sign(";")
        return value

    def _mistake(self, expected: str, found: str) -> ValueError:
        line = self._source.count("\n", 0, self._place) + 1
        return ValueError(f"line {line}: expected {expected}, got {found or 'the end'}")


def _find_tokens(source: str) -> Iterator[tuple[str, str, int]]:
    """Kind, text and place of everything but spaces and comments."""
    for match in _TOKEN.finditer(source):
        if kind := match.lastgroup:
            yield kind, match[kind], match.start()


def _to_int(text: str) -> int:
    """A whole number; like in C, those that start with 0 have base 8."""
    digits = text.lstrip("+-")
    if digits.lower().startswith("0x"):
        return int(text, 16)
    return int(text, 8 if len(digits) > 1 and digits[0] == "0" else 10)
