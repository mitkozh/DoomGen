"""Shows the maps of every code block below it.

A block can end with one map or with a dictionary of maps, whose keys become the
captions. Pages with `view: game` in their header also show what players see.
"""

from __future__ import annotations

import html
import tempfile
from contextlib import chdir
from pathlib import Path
from typing import Any

from docutils import nodes
from sphinx.application import Sphinx

from doomgen import Map

FOLDER = "_images"


def find_maps(code: str) -> dict[str, Map]:
    """Runs the code and returns the maps of its last variable that has any."""
    names: dict[str, Any] = {"__name__": "docs"}
    with tempfile.TemporaryDirectory() as folder, chdir(folder):
        exec(compile(code, "docs", "exec"), names)
    for value in reversed(names.values()):
        if isinstance(value, Map):
            return {"": value}
        if isinstance(value, dict) and value and isinstance([*value.values()][0], Map):
            return value
    return {}


def look_inside(shown: Map, path: Path) -> None:
    """Saves what the first player sees at the start."""
    import vizdoom
    from PIL import Image

    game = vizdoom.DoomGame()
    with tempfile.TemporaryDirectory() as folder:
        wad = Path(folder) / "map.wad"
        shown.build().save(wad)
        game.set_doom_scenario_path(str(wad))
        game.set_doom_map(shown.name)
        game.set_window_visible(False)
        game.set_screen_format(vizdoom.ScreenFormat.RGB24)
        game.set_screen_resolution(vizdoom.ScreenResolution.RES_640X480)
        game.set_render_hud(False)
        game.set_render_weapon(False)
        game.init()
        game.advance_action(10)
        Image.fromarray(game.get_state().screen_buffer).save(path)
        game.close()


def add_pictures(app: Sphinx, page: nodes.document) -> None:
    name = app.env.docname
    has_view = app.env.metadata[name].get("view") == "game"
    folder = Path(app.outdir) / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    blocks = [*page.findall(nodes.literal_block)]
    for number, block in enumerate(blocks):
        if block.get("language") != "python":
            continue
        figures = []
        for index, (caption, shown) in enumerate(find_maps(block.astext()).items()):
            stem = f"{name}-{number}-{index}"
            (folder / f"{stem}.svg").write_text(shown.to_svg(), encoding="utf-8")
            files = [f"{stem}.svg"]
            if has_view:
                look_inside(shown, folder / f"{stem}.png")
                files.append(f"{stem}.png")
            figures.append(_figure(files, caption))
        if figures:
            content = f'<div class="pictures">{"".join(figures)}</div>'
            block.parent.insert(
                block.parent.index(block) + 1, nodes.raw("", content, format="html")
            )


def _figure(files: list[str], caption: str) -> str:
    text = html.escape(caption)
    label = f"<figcaption>{text}</figcaption>" if text else ""
    images = "".join(
        f'<img src="{FOLDER}/{file}" alt="{text or "The map"}" loading="lazy">'
        for file in files
    )
    return f"<figure>{images}{label}</figure>"


def setup(app: Sphinx) -> dict[str, bool]:
    app.connect("doctree-read", add_pictures)
    return {"parallel_read_safe": True, "parallel_write_safe": True}
