"""Playing built maps in other engines than ViZDoom, with the same inputs."""

from __future__ import annotations

import os
import shutil
import subprocess
from abc import ABC, abstractmethod
from collections.abc import Iterable
from enum import Enum
from pathlib import Path

from doomgen import BuiltMap, Engine, write_wad

SECONDS = 60
SKILL, EPISODE, MAP = 2, 1, 1


class Move(Enum):
    """What a player does, as bytes for a tic and as a console command."""

    RUN = b"\x32\0\0\0", "forward"
    USE = b"\0\0\0\x02", "use"
    WAIT = b"\0\0\0\0", ""


Moves = Iterable[tuple[Move, int]]
"""What a player does one after the other, and for how many tics."""


class Port(ABC):
    """An engine that takes prepared inputs and tells whether the map was finished."""

    engine: Engine
    program: str
    log: str
    """The file that it writes in the folder of the map."""
    opens_window: bool = False

    @property
    def is_installed(self) -> bool:
        return shutil.which(self.program) is not None

    @abstractmethod
    def prepare(self, moves: Moves, folder: Path) -> list[str]:
        """Store the inputs and return the options that play them."""

    def play(
        self,
        built: BuiltMap,
        moves: Moves,
        game_data: Path,
        folder: Path,
        file: str = "map.wad",
    ) -> str:
        """What the engine writes down about the map; every file is in `folder`."""
        assert write_wad(folder / file, [built])
        program = shutil.which(self.program)
        assert program is not None
        options = self.prepare(moves, folder)
        subprocess.run(
            [
                *(program, "-iwad", str(game_data), "-file", file, "-nosound"),
                *("-config", "settings.ini", "-savedir", ".", *options),
            ],
            cwd=folder,
            env={
                **os.environ,
                "SDL_VIDEODRIVER": "dummy",
                "TMP": str(folder),
                "TMPDIR": str(folder),
            },
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=SECONDS,
            check=False,
        )
        log = folder / self.log
        return log.read_text("latin-1") if log.exists() else ""

    def finishes(
        self, built: BuiltMap, moves: Moves, game_data: Path, folder: Path
    ) -> bool:
        """Whether the inputs lead a player out of the map."""
        return "MAP01" in self.play(built, moves, game_data, folder)


class DemoPort(Port):
    """Reads the inputs from a recording, which does not need a screen."""

    header: bytes
    """The start of a recording in which one player enters the first map."""
    options: tuple[str, ...]

    def prepare(self, moves: Moves, folder: Path) -> list[str]:
        inputs = b"".join(move.value[0] * tics for move, tics in moves)
        (folder / "inputs.lmp").write_bytes(self.header + inputs + b"\x80")
        return ["-timedemo", "inputs", "-nodraw", *self.options]


class PrBoom(DemoPort):
    """Plays maps by the rules of Boom 2.02."""

    engine = Engine.BOOM
    program = "prboom-plus"
    log = "levelstat.txt"
    options = ("-levelstat",)
    header = (
        b"\xca\x1dBoom\xe6\0"
        + bytes([SKILL, EPISODE, MAP, 0, 0])
        + bytes([0, 1, 0, 1]).ljust(64, b"\0")  # With friction and pushers
        + b"\x01".ljust(32, b"\0")
    )


class ChocolateDoom(DemoPort):
    """Behaves like the original program, with all its limits."""

    engine = Engine.VANILLA
    program = "chocolate-doom"
    log = "statistics.txt"
    options = ("-extraconfig", "more.ini", "-statdump", "statistics.txt")
    header = bytes([109, SKILL, EPISODE, MAP, 0, 0, 0, 0, 0, 1, 0, 0, 0])


class GZDoom(Port):
    """Takes the inputs from console commands."""

    engine = Engine.GZDOOM
    program = "gzdoom"
    log = "log.txt"
    opens_window = True

    def prepare(self, moves: Moves, folder: Path) -> list[str]:
        commands = ["wait 35"]
        for move, tics in moves:
            _, key = move.value
            commands += (
                [f"+{key}", f"wait {tics}", f"-{key}"] if key else [f"wait {tics}"]
            )
        commands += ["wait 10", "warp 0 0", "quit"]
        (folder / "inputs.cfg").write_text("; ".join(commands) + "\n")
        return [
            *("-noautoload", "-nostartup", "-width", "320", "-height", "200"),
            *("+vid_fullscreen", "0", "+developer", "2", "+logfile", self.log),
            *("+cl_run", "1", "+use_mouse", "0", "+i_pauseinbackground", "0"),
            *("+map", "MAP01", "+exec", "inputs.cfg"),
        ]

    def finishes(
        self, built: BuiltMap, moves: Moves, game_data: Path, folder: Path
    ) -> bool:
        log = self.play(built, moves, game_data, folder)
        return "You can only warp inside a level" in log


PORTS = (GZDoom(), PrBoom(), ChocolateDoom())
