"""Compiling scripts with ACC."""

from __future__ import annotations

import pytest

from doomgen.tools.acc import Acc
from doomgen.tools.compilers import CompilerError, CompilerUnavailable
from tests.helpers import acc_runs

needs_acc = pytest.mark.skipif(not acc_runs(), reason="ACC does not run here")


@needs_acc
def test_scripts_become_bytecode():
    source = '#include "zcommon.acs"\nscript 1 OPEN { Door_Open(1, 16); }'

    assert Acc().compile(source)[:3] == b"ACS"


@needs_acc
def test_text_may_have_accents():
    source = '#include "zcommon.acs"\nscript 1 ENTER { Print(s:"Größe"); }'

    assert Acc().compile(source)[:3] == b"ACS"


@needs_acc
def test_mistakes_are_explained():
    with pytest.raises(CompilerError, match="door_open"):
        Acc().compile("script 1 OPEN { Door_Open(1, 16); }")


def test_a_wrong_path_is_an_error():
    with pytest.raises(CompilerUnavailable):
        Acc("/nonexistent/path/to/acc").compile("")


class TestCommand:
    @pytest.fixture
    def calls(self, monkeypatch, tmp_path) -> list[tuple[str, ...]]:
        """Arguments of a stand-in that writes bytecode."""
        calls = []

        def run(self, *arguments, folder):
            calls.append(arguments)
            (folder / arguments[-1]).write_bytes(b"code")

        monkeypatch.setattr(Acc, "run", run)
        monkeypatch.setattr(Acc, "find", lambda self: tmp_path / "bin" / "acc")
        return calls

    def test_files_next_to_acc_are_included(self, calls, tmp_path):
        library = tmp_path / "bin" / "zcommon.acs"
        assert Acc().compile("") == b"code"
        library.parent.mkdir()
        library.write_text("")
        Acc().compile("")

        assert ["-i" in call for call in calls] == [False, True]
        assert calls[1][1] == str(library.parent.resolve())

    def test_another_folder_replaces_them(self, calls, tmp_path):
        Acc().compile("", include_dir=tmp_path)

        assert calls[0][:2] == ("-i", str(tmp_path.resolve()))

    def test_success_without_bytecode_is_an_error(self, calls, monkeypatch):
        monkeypatch.setattr(Acc, "run", lambda self, *arguments, folder: None)

        with pytest.raises(CompilerError, match="did not write any bytecode"):
            Acc().compile("")
