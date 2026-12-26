"""Packages only build on the ones below them."""

from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path

import pytest

import doomgen

SOURCE = Path(doomgen.__file__).parent

# From the bottom up.
LAYERS = [
    "problems",
    "storage",
    "shapes",
    "algorithms",
    "engine",
    "defaults",
    "wad",
    "tools",
    "scripts",
    "geometry",
    "construction",
    "placement",
    "parts",
    "layouts",
    "map",
    "batch",
    "cli",
    "__main__",
]


def imported_packages(package: str) -> Iterator[tuple[str, str]]:
    """File and target of every import."""
    folder = SOURCE / package
    files = folder.rglob("*.py") if folder.is_dir() else [SOURCE / f"{package}.py"]
    for path in files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            for name in imported_modules(node):
                top, _, rest = f"{name}.".partition(".")
                if top == "doomgen" and rest:
                    yield path.name, rest.split(".")[0]


def imported_modules(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if isinstance(node, ast.ImportFrom) and node.module == "doomgen":
        return [f"doomgen.{alias.name}" for alias in node.names]
    if isinstance(node, ast.ImportFrom):
        return [node.module or ""]
    return []


def test_every_package_has_a_layer():
    names = {path.stem for path in SOURCE.glob("*.py")}
    names |= {path.parent.name for path in SOURCE.glob("*/__init__.py")}

    assert names - {"__init__"} == set(LAYERS)


@pytest.mark.parametrize("package", LAYERS)
def test_packages_only_import_lower_ones(package):
    allowed = LAYERS[: LAYERS.index(package) + 1]

    assert [
        found for found in imported_packages(package) if found[1] not in allowed
    ] == []
