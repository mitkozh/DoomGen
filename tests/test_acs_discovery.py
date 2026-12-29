"""Declarations in raw ACS and included files."""

from __future__ import annotations

import pytest

from doomgen.scripts.acs import ACSBuilder, ScriptType


def test_inline_scripts_reserve_their_numbers() -> None:
    builder = ACSBuilder()
    builder.add_global_code("int x; SCRIPT 3 OPEN {} script 5 (void) {}")
    builder.add_files({"rules.acs": 'script "42" OPEN {} script /* next */ 7 ENTER {}'})
    builder.add_script(ScriptType.OPEN, "")

    assert builder.numbers == {3, 5, 7, 8}
    assert "script 8 OPEN" in builder.to_code()
    with pytest.raises(ValueError, match="already a script 7"):
        builder.add_script(ScriptType.VOID, "", number=7)
