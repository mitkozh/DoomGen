"""Finding and running external compilers."""

from __future__ import annotations

import os
import shutil
import subprocess
from abc import ABC, abstractmethod
from functools import lru_cache
from pathlib import Path
from typing import ClassVar

from doomgen.tools.platforms import get_platform


class CompilerError(RuntimeError):
    """A compiler could not do its work."""


class CompilerUnavailable(CompilerError):
    """There is no compiler that runs on this platform."""


class Compiler(ABC):
    """An external program.

    It is the one at `path` if that is given, or else DoomGen's own copy or the
    first one on PATH.
    """

    name: ClassVar[str]
    probe: ClassVar[tuple[str, ...]] = ()
    greeting: ClassVar[str]
    """What it prints when it is started with `probe`."""
    advice: ClassVar[str]
    """How to get it."""

    def __init__(self, path: str | os.PathLike[str] | None = None):
        self.path = path

    @property
    @abstractmethod
    def own_copy(self) -> Path | None:
        """Where DoomGen keeps it, if there is one for this platform."""

    def find(self) -> Path:
        """Raises `CompilerUnavailable` if there is none that runs."""
        places = (
            (self.own_copy, shutil.which(self.name))
            if self.path is None
            else (self.path, shutil.which(self.path))
        )
        for path in [Path(place).absolute() for place in places if place]:
            if path.is_file() and self.can_run(path):
                return path
        where = "" if self.path is None else f" at '{self.path}'"
        raise CompilerUnavailable(
            f"{self.name} is not available for {get_platform()}{where}. {self.advice}"
        )

    @property
    def is_available(self) -> bool:
        try:
            return bool(self.find())
        except CompilerUnavailable:
            return False

    def can_run(self, path: Path) -> bool:
        """Whether this is the right program, and one for this platform."""
        file = path.stat()
        command = (str(path), *self.probe)
        return self.greeting in _output(command, file.st_mtime_ns, file.st_size)

    def run(
        self,
        *arguments: str | os.PathLike[str],
        folder: Path | None = None,
        timeout: float = 120,
    ) -> None:
        """Raises `CompilerError` unless it succeeds."""
        command = (str(self.find()), *map(str, arguments))
        try:
            result = _start(command, timeout, folder)
        except subprocess.TimeoutExpired as error:
            raise CompilerError(f"{self.name} timed out after {timeout} s") from error
        except OSError as error:
            raise CompilerError(f"{self.name} cannot run: {error}") from error
        if result.returncode:
            raise CompilerError(
                f"{self.name} failed with exit code {result.returncode}: "
                f"{result.stdout.strip()}"
            )


@lru_cache(maxsize=128)
def _output(command: tuple[str, ...], modified: int, size: int) -> str:
    """What a program prints; it is started again only after the file changed."""
    try:
        return _start(command, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def _start(
    command: tuple[str, ...], timeout: float, folder: Path | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        cwd=folder,
        timeout=timeout,
        text=True,
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
