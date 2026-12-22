"""Adding nodes to a WAD without ever damaging it."""

from __future__ import annotations

from pathlib import Path

import pytest

from doomgen.tools.compilers import CompilerError
from doomgen.tools.zdbsp import Zdbsp, run_zdbsp
from tests.helpers import make_wad

MAP = {"MAP01": b"", "THINGS": b"t", "LINEDEFS": b"l", "BEHAVIOR": b"ACS\0"}


@pytest.fixture
def wad(tmp_path) -> Path:
    path = tmp_path / "map.wad"
    path.write_bytes(make_wad(MAP))
    return path


@pytest.fixture
def writes(monkeypatch):
    """Sets what ZDBSP writes, or the error it ends with."""

    def set_output(output: bytes | Exception) -> None:
        def run(self, flag, target, source, timeout):
            if isinstance(output, Exception):
                raise output
            target.write_bytes(output)

        monkeypatch.setattr(Zdbsp, "run", run)
        monkeypatch.setattr(Zdbsp, "find", lambda self: Path("zdbsp"))

    return set_output


def test_wad_is_replaced_by_the_one_with_nodes(wad, writes):
    built = make_wad({**MAP, "NODES": b"n"})
    writes(built)

    assert run_zdbsp(wad)
    assert wad.read_bytes() == built
    assert list(wad.parent.iterdir()) == [wad]


@pytest.mark.parametrize(
    "output, message",
    [
        (CompilerError("bad map"), "bad map"),
        (b"", "not a WAD"),
        (make_wad({**MAP, "NODES": b"n"})[:-1], "no complete directory"),
        (make_wad({"LUMP": b"x"}), "lost parts of MAP01"),
        (make_wad(MAP), "added no nodes"),
        (make_wad({"MAP01": b"", "THINGS": b"t", "NODES": b"n"}), "lost parts"),
        (make_wad({**MAP, "BEHAVIOR": b"", "NODES": b"n"}), "lost parts"),
    ],
)
def test_failures_keep_the_wad(wad, writes, output, message):
    before = wad.read_bytes()
    neighbour = wad.with_name("other.wad")
    neighbour.write_bytes(b"other")
    writes(output)

    with pytest.warns(UserWarning, match=message):
        assert not run_zdbsp(wad)

    assert wad.read_bytes() == before
    assert set(wad.parent.iterdir()) == {wad, neighbour}


@pytest.mark.parametrize("method", ["replace", "mkdir"])
def test_folders_may_be_read_only(wad, writes, monkeypatch, method):
    def fail(*args, **kwargs):
        raise PermissionError("read-only")

    writes(make_wad({**MAP, "NODES": b"n"}))
    if method == "replace":
        monkeypatch.setattr(Path, "replace", fail)
    else:
        monkeypatch.setattr("tempfile.mkdtemp", fail)

    with pytest.warns(UserWarning, match="read-only"):
        assert not run_zdbsp(wad)


def test_missing_zdbsp_is_a_warning(wad):
    with pytest.warns(UserWarning, match="left without nodes.*zdbsp is not available"):
        assert not run_zdbsp(wad, zdbsp_path="/nonexistent/zdbsp")
