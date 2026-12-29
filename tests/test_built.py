"""Node requirements of finished maps."""

from pathlib import Path

import pytest

from doomgen import Engine, Map, write_wad
from doomgen.tools.compilers import CompilerError
from doomgen.tools.zdbsp import Zdbsp
from doomgen.wad.file import WadFile
from tests.test_map import HALL, START


@pytest.fixture
def no_builder(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(self: Zdbsp) -> Path:
        raise CompilerError("no builder")

    monkeypatch.setattr(Zdbsp, "find", missing)


@pytest.mark.parametrize("engine", [Engine.VANILLA, Engine.BOOM])
def test_required_nodes_cannot_silently_fail(
    engine: Engine, tmp_path: Path, no_builder: None
) -> None:
    built = Map((HALL, START), engine=engine).build()
    path = tmp_path / "map.wad"
    path.write_bytes(b"previous")

    with (
        pytest.warns(UserWarning, match="no builder"),
        pytest.raises(CompilerError, match="nodes"),
    ):
        built.save(path)

    assert path.read_bytes() == b"previous"
    assert built.to_bytes(nodes=False).startswith(b"PWAD")


def test_one_map_can_require_nodes_for_the_whole_wad(
    tmp_path: Path, no_builder: None
) -> None:
    first = Map((HALL, START)).build()
    second = Map((HALL, START), name="MAP02", engine=Engine.BOOM).build()
    path = tmp_path / "maps.wad"

    with (
        pytest.warns(UserWarning, match="no builder"),
        pytest.raises(CompilerError, match="nodes"),
    ):
        write_wad(path, [first, second])

    assert not path.exists()
    with pytest.raises(ValueError, match="cannot read"):
        write_wad(path.with_suffix(".pk3"), [first, second])


@pytest.mark.parametrize("suffix", [".wad", ".pk3"])
def test_zdoom_maps_can_still_load_without_nodes(
    suffix: str, tmp_path: Path, no_builder: None
) -> None:
    path = tmp_path / ("maps" + suffix)
    first = Map((HALL, START)).build()
    second = Map((HALL, START), name="MAP02", engine=Engine.GZDOOM).build()

    with pytest.warns(UserWarning, match="no builder"):
        assert not write_wad(path, [first, second])

    assert list(WadFile.read(path).maps) == ["MAP01", "MAP02"]


def test_required_nodes_are_saved(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "maps.wad"
    built = Map((HALL, START), engine=Engine.VANILLA).build()

    assert write_wad(path, [built])
    assert "NODES" in WadFile.read(path).maps["MAP01"]
