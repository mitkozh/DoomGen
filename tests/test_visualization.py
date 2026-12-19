"""Tests for optional matplotlib layout visualization."""

from __future__ import annotations

import builtins
import sys
from pathlib import Path

import pytest

from doomgen.builder import ProceduralMapBuilder
from doomgen.utils.visualization import visualize_layout


def test_visualize_layout_explains_missing_viz_extra(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_import = builtins.__import__

    def block_matplotlib(name, *args, **kwargs):
        if name == "matplotlib" or name.startswith("matplotlib."):
            raise ImportError("no matplotlib")
        return real_import(name, *args, **kwargs)

    for key in [
        k for k in sys.modules if k == "matplotlib" or k.startswith("matplotlib.")
    ]:
        monkeypatch.delitem(sys.modules, key, raising=False)
    monkeypatch.setattr(builtins, "__import__", block_matplotlib)

    builder = ProceduralMapBuilder(seed=1)
    builder.add_area("hall", (0, 0, 256, 256))
    with pytest.raises(ImportError, match="doomgen\\[viz\\]"):
        visualize_layout(builder.layout, str(tmp_path / "out.png"))


def test_visualize_layout_renders_png_with_overlays(tmp_path: Path) -> None:
    matplotlib = pytest.importorskip("matplotlib")
    matplotlib.use("Agg")

    builder = ProceduralMapBuilder(seed=1)
    builder.add_area("hall", (0, 0, 512, 512))
    obstacles = builder.scatter_obstacles("hall", 2, footprint=(64, 64), spacing=64)
    spots = builder.get_spots("hall", count=4, obstacles=obstacles)
    nav = builder.nav_graph("hall", obstacles=obstacles)

    out = tmp_path / "layout.png"
    visualize_layout(
        builder.layout,
        str(out),
        spots=spots,
        nav=nav,
        obstacles=obstacles,
    )
    assert out.is_file()
    assert out.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
