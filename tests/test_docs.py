"""The code in the docs works and prints what is written below it."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.helpers import acc_runs

ROOT = Path(__file__).parents[1]
BLOCK = re.compile(r"```python\n(.*?)```(?:\n\n```text\n(.*?)```)?", re.DOTALL)
SECTIONS = {
    section.partition("\n")[0]: blocks
    for name in ("README.md", "MIGRATION.md", "examples/README.md")
    for section in (ROOT / name).read_text(encoding="utf-8").split("\n## ")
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
        exec(compile(code, title, "exec"), {"__name__": "__main__"})
        assert capsys.readouterr().out == output
