"""The `doomgen` command, for maps that are saved as JSON or in a WAD."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from doomgen.engine.engines import Engine
from doomgen.engine.limits import NUMBERED_MAP
from doomgen.map import Map
from doomgen.map.map import building_blocks
from doomgen.problems import Problem
from doomgen.tools.compilers import CompilerError

PROGRAMS = {
    Engine.VIZDOOM: ("gzdoom", "uzdoom", "zdoom"),
    Engine.GZDOOM: ("gzdoom", "uzdoom"),
    Engine.BOOM: ("dsda-doom", "prboom-plus"),
    Engine.VANILLA: ("chocolate-doom",),
}
"""What plays maps for an engine, starting with the first choice."""

MAP_FILES = (".wad", ".pk3")
"""How the names of files with a built map end; other files are recipes."""


def main(arguments: Sequence[str] | None = None) -> int:
    """Run a command and return its exit code, which is 1 for unplayable maps."""
    options = _parser().parse_args(arguments)
    try:
        run: Callable[[argparse.Namespace], int] = options.run
        return run(options)
    except (ValueError, CompilerError, OSError) as error:
        print(error, file=sys.stderr)
        return 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="doomgen", description=__doc__)
    commands = parser.add_subparsers(required=True, metavar="command")

    source = argparse.ArgumentParser(add_help=False)
    source.add_argument("map", type=Path, help="a JSON file, or a WAD of DoomGen")
    source.add_argument("--seed", type=int, help="instead of the one in the file")

    generate = commands.add_parser(
        "generate", parents=[source], help="write a WAD that can be played"
    )
    generate.add_argument("-o", "--output", type=Path, help="map.wad by default")
    generate.set_defaults(run=_generate)

    preview = commands.add_parser(
        "preview", parents=[source], help="draw the map with all problems as SVG"
    )
    preview.add_argument("-o", "--output", type=Path, help="map.svg by default")
    preview.set_defaults(run=_preview)

    validate = commands.add_parser(
        "validate", parents=[source], help="list everything that is wrong"
    )
    validate.set_defaults(run=_validate)

    play = commands.add_parser("play", parents=[source], help="start the map")
    play.add_argument(
        "--program", help="the engine; one that is on the PATH if not given"
    )
    play.add_argument("--iwad", type=Path, help="the game data, such as freedoom2.wad")
    play.set_defaults(run=_play)

    schema = commands.add_parser("schema", help="print the JSON schema of maps")
    schema.add_argument(
        "--parts",
        nargs="+",
        default=[],
        choices=sorted(building_blocks()),
        metavar="part",
        help="only these, for example Area Door Thing Voronoi",
    )
    schema.set_defaults(run=_schema)
    return parser


def _load(options: argparse.Namespace) -> Map:
    path: Path = options.map
    if path.suffix.lower() in MAP_FILES:
        found = Map.from_wad(path)
    else:
        found = Map.from_json(path.read_text(encoding="utf-8"))
    return found if options.seed is None else replace(found, seed=options.seed)


def _output(options: argparse.Namespace, ending: str) -> Path:
    """The file to write, by default next to the map.

    Only an explicit `-o` naming the original WAD or archive can update it in place.
    """
    source: Path = options.map
    output: Path = options.output or source.with_suffix(ending)
    updatable = ending == ".wad" and source.suffix.lower() in MAP_FILES
    if options.output and updatable and _same_name(output, source):
        return output
    if output.exists() and output.samefile(source):
        raise ValueError(f"{source} is the map itself; name another file with -o")
    return output


def _same_name(output: Path, source: Path) -> bool:
    """Whether both paths name the same entry of a folder, perhaps in another case."""
    return output == source or (
        output.name.casefold() == source.name.casefold()
        and output.exists()
        and output.samefile(source)
        and output.parent.samefile(source.parent)
    )


def _generate(options: argparse.Namespace) -> int:
    found = _load(options)
    _show(problem for problem in found.problems() if not problem.is_error)
    output = _output(options, ".wad")
    found.build().save(output)
    print(f"Wrote {output}")
    return 0


def _preview(options: argparse.Namespace) -> int:
    output = _output(options, ".svg")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(_load(options).to_svg(), encoding="utf-8")
    print(f"Wrote {output}")
    return 0


def _validate(options: argparse.Namespace) -> int:
    problems = _load(options).problems()
    _show(problems)
    if any(problem.is_error for problem in problems):
        return 1
    print("The map can be played")
    return 0


def _play(options: argparse.Namespace) -> int:
    found = _load(options)
    choices = [options.program] if options.program else PROGRAMS[found.engine]
    program = next(filter(None, map(shutil.which, choices)), None)
    if program is None:
        print(f"{' or '.join(choices)} is not installed", file=sys.stderr)
        return 1
    with TemporaryDirectory() as folder:
        path = Path(folder) / "map.wad"
        found.build().save(path)
        game = ["-iwad", str(options.iwad.resolve())] if options.iwad else []
        command = [program, *game, "-file", str(path), *_start(found.name)]
        return subprocess.run(command, check=False).returncode


def _start(name: str) -> list[str]:
    """The options that start a map; only ZDoom has one for names of any kind."""
    if not re.fullmatch(NUMBERED_MAP, name):
        return ["+map", name]
    return ["-warp", *(str(int(number)) for number in re.findall(r"\d+", name))]


def _schema(options: argparse.Namespace) -> int:
    blocks = building_blocks()
    parts = [blocks[name] for name in options.parts]
    print(json.dumps(Map.json_schema(parts), indent=2))
    return 0


def _show(problems: Iterable[Problem]) -> None:
    for problem in problems:
        print(f"{'Error' if problem.is_error else 'Warning'} in {problem}")
