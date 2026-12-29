"""Declarations in raw ACS and included files."""

from __future__ import annotations

import pytest

from doomgen.engine.source import without_comments
from doomgen.scripts.acs import ACSBuilder, ScriptType, VariableScope


def test_globals_are_not_limited_to_one_declaration_per_line() -> None:
    builder = ACSBuilder()
    builder.add_variable("reward", scope=VariableScope.GLOBAL, index=0)
    builder.add_global_code("int x; GLOBAL int 1:Score, 2 : hits[]; global bool 3:won;")
    builder.add_files({"rules.acs": "script 1 OPEN {} global /* index */ int\n4:goal;"})

    assert builder.global_variables == {
        "reward": 0,
        "Score": 1,
        "hits": 2,
        "won": 3,
        "goal": 4,
    }


def test_inline_scripts_reserve_their_numbers() -> None:
    builder = ACSBuilder()
    builder.add_global_code("int x; SCRIPT 3 OPEN {} script 5 (void) {}")
    builder.add_files({"rules.acs": 'script "42" OPEN {} script /* next */ 7 ENTER {}'})
    builder.add_script(ScriptType.OPEN, "")

    assert builder.numbers == {3, 5, 7, 8}
    assert "script 8 OPEN" in builder.to_code()
    with pytest.raises(ValueError, match="already a script 7"):
        builder.add_script(ScriptType.VOID, "", number=7)


@pytest.mark.parametrize("character", ["{", "}", '"', r"\'", r"\\", "/"])
@pytest.mark.parametrize("before", ["int c = ", "if (c<", "case"])
def test_characters_are_not_code(before: str, character: str) -> None:
    builder = ACSBuilder()
    builder.add_global_code(
        f"script 1 OPEN {{ {before}'{character}'; }}\n"
        'script 7 (void) { print(s:"}"); }\n'
        "global int 3:late;"
    )

    assert builder.numbers == {1, 7}
    assert builder.global_variables == {"late": 3}


def test_comments_after_characters_are_removed() -> None:
    code = "int c = '\"'; // one\nint d = '\"'; /* two */"

    assert without_comments(code) == "int c = '\"';  \nint d = '\"';  "


def test_single_apostrophes_do_not_hide_code() -> None:
    code = "#region Bob's scripts\nscript 1 OPEN {}\n#region Eve's scripts\n"

    assert ACSBuilder().add_global_code(code).numbers == {1}


def test_only_top_level_declarations_count() -> None:
    builder = ACSBuilder()
    builder.add_global_code(r"""
        str message = "quoted \" {
        global int 8:fake;
        script 90 OPEN {}";
        function void f(void) {
            if (true) { Print(s:"}"); }
            global int 9:local;
            script 91 OPEN {}
        }
        /* } global int 10:comment; script 92 OPEN {} */
        script 2 OPEN {
            global int 11:inside;
            script 93 OPEN {}
        }
        global int 1:real;
    """)

    assert builder.global_variables == {"real": 1}
    assert builder.numbers == {2}
