"""What `import doomgen` offers."""

from __future__ import annotations

import tomllib
from pathlib import Path

import doomgen


def test_version_matches_pyproject():
    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    expected = tomllib.load(pyproject.open("rb"))["project"]["version"]

    assert doomgen.__version__ == expected


def test_every_part_can_be_imported_from_the_package():
    from doomgen import parts

    helpers = {"Connector", "Fixture"}
    assert set(parts.__all__) - helpers <= set(doomgen.__all__)
    assert all(hasattr(doomgen, name) for name in doomgen.__all__)
