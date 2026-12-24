"""ACS code, which makes things happen while the map is played."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, TypeAlias

from doomgen.construction.site import Site
from doomgen.engine.source import without_comments
from doomgen.parts.base import Part
from doomgen.scripts.acs import Constant, ScriptType, VariableScope
from doomgen.storage import Matches
from doomgen.tools.acc import LIBRARY

FileName: TypeAlias = Annotated[
    str, Matches(r"\w[\w.-]*", "the name of a file without its folder")
]

_INCLUDE = re.compile(r'^\s*#include\s+"([^"]+)"', re.IGNORECASE | re.MULTILINE)
_LIBRARY_LINE = re.compile(
    rf'^[ \t]*#include\s+"{re.escape(LIBRARY)}"', re.IGNORECASE | re.MULTILINE
)
"""The line that every map has already; ACC takes it only once."""


@dataclass(frozen=True)
class Script(Part):
    """Statements that run at an event, or when an action such as `ACS_Execute` does.

    Scripts can use everything from `zcommon.acs`. Without a `number`, they get
    one above all others.
    """

    event: ScriptType
    body: str
    number: int | None = None
    args: tuple[str, ...] = ()
    """Names of the arguments, which are whole numbers."""

    def shape(self, site: Site) -> None:
        try:
            site.scripts.add_script(
                ScriptType(self.event), self.body, self.number, self.args
            )
        except ValueError as error:
            site.error(self, str(error))

    def __str__(self) -> str:
        return " ".join(map(str, filter(None, ("Script", self.number, self.event))))


@dataclass(frozen=True)
class ScriptVariable(Part):
    """A variable for all scripts.

    World and global variables outlive the map and need an `index`; only map
    variables have an `initial` value.
    """

    name: str
    kind: str = "int"
    initial: int | str | None = None
    scope: VariableScope = VariableScope.MAP
    index: int | None = None

    def shape(self, site: Site) -> None:
        try:
            site.scripts.add_variable(
                self.name,
                self.kind,
                VariableScope(self.scope),
                self.initial,
                self.index,
            )
        except ValueError as error:
            site.error(self, str(error))

    def __str__(self) -> str:
        return f"ScriptVariable {self.name}"


@dataclass(frozen=True)
class ScriptCode(Part):
    """Functions and whole scripts as they are in an ACS file.

    The code can use `constants` as if they were defined with `#define`. Those with
    several values are arrays.
    """

    code: str
    constants: Mapping[str, Constant] = field(default_factory=dict)
    files: Mapping[FileName, str] = field(default_factory=dict)
    """More code by the name of the file with which the code includes it."""

    @classmethod
    def from_file(
        cls, path: str | Path, constants: Mapping[str, Constant] | None = None
    ) -> ScriptCode:
        """The code of a file and of all that it includes from the same folder."""
        path = Path(path)
        files: dict[str, str] = {}
        waiting = [path.name]
        while waiting:
            name = waiting.pop()
            if name not in files:
                code = (path.parent / name).read_text(encoding="utf-8")
                files[name] = _LIBRARY_LINE.sub("", code)
                waiting += _INCLUDE.findall(without_comments(files[name]))
        return cls(f'#include "{path.name}"', constants or {}, files)

    def shape(self, site: Site) -> None:
        site.scripts.add_global_code(self.code)
        try:
            site.scripts.add_files(self.files)
            site.scripts.add_constants(self.constants)
        except ValueError as error:
            site.error(self, str(error))
