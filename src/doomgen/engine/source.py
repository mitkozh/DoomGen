"""Reading source code; DECORATE and ACS share their comments and quoted text."""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import NamedTuple

_TOKEN = re.compile(
    r"""
    (?P<comment> //[^\n]* | /\*.*?\*/ )
    | "(?P<text> (?:\\.|[^"\\])* )"
    | (?P<word> [^\s{}()=;,"|:+/-][^\s{}()=;,"|:+/]* )
    | (?P<sign> \S )
    """,
    re.VERBOSE | re.DOTALL,
)


class Token(NamedTuple):
    """The smallest unit of code: a `word`, a `sign`, or quoted `text`."""

    kind: str
    value: str

    def is_sign(self, *signs: str) -> bool:
        return self.kind == "sign" and self.value in signs


def tokens(code: str) -> Iterator[Token]:
    """Everything but comments; numbers and names are words."""
    for match in _TOKEN.finditer(code):
        kind = str(match.lastgroup)
        if kind != "comment":
            yield Token(kind, match[kind])


def without_comments(code: str) -> str:
    """The same code, with a space or the line breaks in place of every comment."""

    def replace(match: re.Match[str]) -> str:
        comment = match["comment"]
        if comment is None:
            return match[0]
        return "\n" * comment.count("\n") or " "

    return _TOKEN.sub(replace, code)
