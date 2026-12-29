"""The `doomgen` command."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from doomgen import Area, Engine, Map, Maze, ScatteredThings, Thing, cli, rect
from doomgen.cli import main
from doomgen.map import BuiltMap
from doomgen.tools.compilers import CompilerError
from doomgen.tools.zdbsp import Zdbsp

MAZE = Map((Maze(3, 3), ScatteredThings("PLAYER1_START", "room 0 0")))
BROKEN = Map((Area("hall", rect(0, 0, 256, 256)), Thing("PLAYER1_START", 900, 0)))


@pytest.fixture
def recipe(tmp_path):
    path = tmp_path / "maze.json"
    path.write_text(MAZE.to_json(), encoding="utf-8")
    return path


def test_a_recipe_becomes_a_map(recipe, capsys):
    assert main(["generate", str(recipe), "--seed", "3"]) == 0

    assert Map.from_wad(recipe.with_suffix(".wad")).seed == 3
    assert "Wrote" in capsys.readouterr().out


def test_previews_show_problems(recipe):
    recipe.write_text(BROKEN.to_json(), encoding="utf-8")

    assert main(["preview", str(recipe), "-o", str(recipe.with_name("a.svg"))]) == 0
    assert "is not in any area" in recipe.with_name("a.svg").read_text("utf-8")


def test_missing_folders_are_created(recipe, tmp_path):
    for command, name in (("preview", "a.svg"), ("generate", "a.wad")):
        output = tmp_path / command / name
        assert main([command, str(recipe), "-o", str(output)]) == 0
        assert output.exists()


def test_a_map_does_not_replace_itself(recipe, capsys):
    main(["generate", str(recipe)])
    wad = recipe.with_suffix(".wad")
    before = wad.read_bytes()

    assert main(["generate", str(wad), "--seed", "9"]) == 1
    assert "name another file with -o" in capsys.readouterr().err
    assert wad.read_bytes() == before

    assert main(["generate", str(wad), "--seed", "9", "-o", str(wad)]) == 0
    assert Map.from_wad(wad).seed == 9


@pytest.mark.parametrize("suffix", [".wad", ".pk3", ".PK3"])
def test_only_generate_updates_a_map_in_place(suffix: str, recipe: Path) -> None:
    path = recipe.with_suffix(suffix)
    replace(MAZE, engine=Engine.GZDOOM).build().save(path, nodes=False)
    before = path.read_bytes()

    assert main(["preview", str(path), "-o", str(path)]) == 1
    assert path.read_bytes() == before

    assert main(["generate", str(path), "-o", str(path), "--seed", "9"]) == 0
    assert Map.from_wad(path).seed == 9


@pytest.mark.parametrize("command, suffix", [("generate", ".wad"), ("preview", ".svg")])
@pytest.mark.parametrize("alias", ["same", "symlink", "hardlink"])
def test_outputs_cannot_alias_the_recipe(
    command: str,
    suffix: str,
    alias: str,
    recipe: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    before = recipe.read_bytes()
    output = recipe.with_suffix(suffix)
    args = [command, str(recipe)]
    if alias == "same":
        args += ["-o", str(recipe)]
    elif alias == "symlink":
        output.symlink_to(recipe)
    else:
        output.hardlink_to(recipe)
        args += ["-o", str(output)]

    assert main(args) == 1
    assert "name another file" in capsys.readouterr().err
    assert recipe.read_bytes() == before


def test_default_output_cannot_replace_an_uppercase_wad(recipe: Path) -> None:
    wad = recipe.with_suffix(".WAD")
    MAZE.build().save(wad, nodes=False)
    before = wad.read_bytes()
    output = wad.with_suffix(".wad")
    if not output.exists():
        output.hardlink_to(wad)

    assert main(["generate", str(wad), "--seed", "9"]) == 1
    assert wad.read_bytes() == before


def test_a_wad_alias_is_not_an_explicit_in_place_update(recipe: Path) -> None:
    wad = recipe.with_suffix(".wad")
    MAZE.build().save(wad, nodes=False)
    before = wad.read_bytes()
    alias = wad.with_name("alias.wad")
    alias.symlink_to(wad)

    assert main(["generate", str(wad), "-o", str(alias), "--seed", "9"]) == 1
    assert wad.read_bytes() == before
    assert alias.is_symlink()


def test_an_explicit_output_may_name_the_wad_in_another_case(recipe: Path) -> None:
    wad = recipe.with_suffix(".wad")
    MAZE.build().save(wad, nodes=False)
    output = wad.with_name(wad.name.upper())

    assert main(["generate", str(wad), "-o", str(output), "--seed", "9"]) == 0
    assert Map.from_wad(output).seed == 9


def test_generate_reports_missing_required_nodes(
    recipe: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def missing(self: Zdbsp) -> Path:
        raise CompilerError("no builder")

    monkeypatch.setattr(Zdbsp, "find", missing)
    recipe.write_text(replace(MAZE, engine=Engine.BOOM).to_json())
    with pytest.warns(UserWarning, match="no builder"):
        result = main(["generate", str(recipe)])

    captured = capsys.readouterr()
    assert result == 1 and "nodes" in captured.err
    assert "Wrote" not in captured.out
    assert not recipe.with_suffix(".wad").exists()


@pytest.mark.parametrize("error", [ValueError, CompilerError])
def test_what_goes_wrong_while_saving_is_explained(error, recipe, monkeypatch, capsys):
    def fail(built, path):
        raise error("no compiler")

    monkeypatch.setattr(BuiltMap, "save", fail)

    assert main(["generate", str(recipe)]) == 1
    assert capsys.readouterr().err == "no compiler\n"


def test_the_exit_code_tells_whether_a_map_is_playable(recipe, capsys):
    assert main(["validate", str(recipe)]) == 0

    recipe.write_text(BROKEN.to_json(), encoding="utf-8")
    assert main(["validate", str(recipe)]) == 1
    assert main(["generate", str(recipe)]) == 1
    assert "Error in Thing PLAYER1_START" in capsys.readouterr().out


@pytest.mark.parametrize("content", ["{", '{"type": "Map", "seeds": 1}'])
def test_mistakes_in_files_are_explained(content, recipe, capsys):
    recipe.write_text(content)

    assert main(["validate", str(recipe)]) == 1
    assert capsys.readouterr().err


@pytest.mark.parametrize(
    "name, start",
    [
        ("MAP01", ["-warp", "1"]),
        ("E1M2", ["-warp", "1", "2"]),
        ("ARENA", ["+map", "ARENA"]),
    ],
)
def test_the_engine_gets_the_map(name, start, recipe, monkeypatch):
    recipe.write_text(replace(MAZE, name=name).to_json(), encoding="utf-8")
    calls = []

    def run(command, check):
        calls.append(command)
        return SimpleNamespace(returncode=0)

    def which(name):
        return name if name == "gzdoom" else None

    monkeypatch.setattr(cli, "subprocess", SimpleNamespace(run=run))
    monkeypatch.setattr(cli, "shutil", SimpleNamespace(which=which))

    assert main(["play", str(recipe)]) == 0
    assert main(["play", str(recipe), "--program", "doom"]) == 1
    program, _, _, *rest = calls[-1]
    assert (program, rest) == ("gzdoom", start)


def test_the_schema_is_json(capsys):
    assert main(["schema"]) == 0
    assert json.loads(capsys.readouterr().out)["type"] == "object"


def test_the_schema_can_be_for_a_few_parts(capsys):
    assert main(["schema", "--parts", "Area", "Door"]) == 0
    found = json.loads(capsys.readouterr().out)["$defs"]
    assert "Door" in found and "Maze" not in found
