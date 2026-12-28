"""The code in the docs works and prints what is written below it."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import doomgen
from doomgen import Map
from doomgen.map.map import building_blocks
from tests.helpers import acc_runs

ROOT = Path(__file__).parents[1]
BLOCK = re.compile(r"```python\n(.*?)```(?:\n\n```text\n(.*?)```)?", re.DOTALL)
GUIDES = [ROOT / name for name in ("README.md", "MIGRATION.md", "examples/README.md")]
PAGES = sorted((ROOT / "docs").glob("*.md"))
SECTIONS = {
    f"{path.parent.name}/{path.stem} {section.partition(chr(10))[0]}": blocks
    for path in (*GUIDES, *PAGES)
    for section in path.read_text(encoding="utf-8").split("\n## ")
    if (blocks := BLOCK.findall(section))
}


@pytest.mark.parametrize("title", SECTIONS)
def test_the_code_works(title, tmp_path, monkeypatch, capsys):
    code = "".join(code for code, _ in SECTIONS[title])
    if "import vizdoom" in code:
        pytest.importorskip("vizdoom")
    if "Script(" in code and not acc_runs():
        pytest.skip("ACC does not run here")
    monkeypatch.chdir(tmp_path)

    for code, output in SECTIONS[title]:
        names = {"__name__": "__main__"}
        exec(compile(code, title, "exec"), names)
        assert capsys.readouterr().out == output
        if title.startswith("docs/"):
            for example in find_maps(names):
                if not example._site.scripts.is_empty and not acc_runs():
                    pytest.skip("ACC does not run here")
                assert example.problems() == ()


def find_maps(names: dict[str, object]) -> list[Map]:
    """The maps in all variables, also those in a dictionary."""
    values = [
        value
        for found in names.values()
        for value in (found.values() if isinstance(found, dict) else [found])
    ]
    return [value for value in values if isinstance(value, Map)]


def test_the_docs_have_an_example_of_every_part():
    code = "\n".join(path.read_text(encoding="utf-8") for path in PAGES)
    blocks = {name for name in building_blocks() if hasattr(doomgen, name)}

    assert {name for name in blocks if not re.search(rf"\b{name}\(", code)} == set()
