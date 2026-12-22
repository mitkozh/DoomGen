"""The source code of scripts."""

from __future__ import annotations

import re

import pytest

from doomgen.scripts.acs import ACSBuilder, ScriptType, VariableScope


@pytest.fixture
def builder() -> ACSBuilder:
    return ACSBuilder()


def test_scripts_are_numbered(builder):
    builder.add_script(ScriptType.OPEN, "")
    builder.add_script(ScriptType.ENTER, "", number=10)
    builder.add_script(ScriptType.VOID, "")
    builder.add_global_code("script 12 OPEN {}")

    numbers = re.findall(r"script (\d+)", builder.to_code())

    assert sorted(numbers) == ["10", "12", "13", "14"]
    with pytest.raises(ValueError, match="already a script 10"):
        builder.add_script(ScriptType.ENTER, "", number=10)


def test_everything_is_defined_before_it_is_used(builder):
    builder.add_script(ScriptType.VOID, "score += PRIZE;")
    builder.add_script(ScriptType.DISCONNECT, "Delay(1);", args=["who"])
    builder.add_include("zcommon.acs")
    builder.add_variable("score", initial=0)
    builder.add_variable("wave", scope=VariableScope.WORLD, index=5)
    builder.add_global_code("function int two(void) { return 2; }")

    builder.add_constants({"SPEED": 1.5, "NAME": "Imp", "ROUTE": (0, 64)})

    assert builder.to_code({"PRIZE": 3}).splitlines() == [
        '#include "zcommon.acs"',
        "",
        "#define SPEED 1.500000",
        '#define NAME "Imp"',
        "int ROUTE[2] = {0, 64};",
        "#define PRIZE 3",
        "",
        "int score = 0;",
        "world int 5:wave;",
        "",
        "function int two(void) { return 2; }",
        "",
        "script 1 (void)",
        "{",
        "    score += PRIZE;",
        "}",
        "",
        "script 2 (int who) DISCONNECT",
        "{",
        "    Delay(1);",
        "}",
    ]


@pytest.mark.parametrize("scope", [VariableScope.WORLD, VariableScope.GLOBAL])
def test_variables_that_outlive_the_map_need_an_index(builder, scope):
    with pytest.raises(ValueError, match="must have an index"):
        builder.add_variable("score", scope=scope)
    with pytest.raises(ValueError, match="cannot have an initial value"):
        builder.add_variable("score", scope=scope, index=1, initial=0)


def test_text_is_escaped(builder):
    builder.add_constants({"GREETING": 'say "hi"\n'})
    builder.add_variable("answer", "str", initial="yes")

    assert '#define GREETING "say \\"hi\\"\\n"' in builder.to_code()
    assert 'str answer = "yes";' in builder.to_code()


@pytest.mark.parametrize(
    "initial, code", [(True, "1"), (3, "3"), ("PRIZE * 2", "PRIZE * 2")]
)
def test_variables_start_with_a_value(builder, initial, code):
    builder.add_variable("score", initial=initial)

    assert f"int score = {code};" in builder.to_code()


@pytest.mark.parametrize("other", [2, 1.0, "1"])
def test_constants_have_one_value(builder, other):
    builder.add_constants({"PRIZE": 1})
    builder.add_constants({"PRIZE": 1})

    with pytest.raises(ValueError, match="already another constant PRIZE"):
        builder.add_constants({"PRIZE": other})


def test_comments_define_nothing(builder):
    builder.add_global_code("// script 1 OPEN {}\n/* script 2 OPEN {} */")
    builder.add_script(ScriptType.OPEN, "")

    assert "script 1 OPEN\n" in builder.to_code()
