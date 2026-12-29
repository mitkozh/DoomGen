"""Filtering the choices in a saved map's schema."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import pytest
from jsonschema import Draft202012Validator

from doomgen import BSP, Area, Map, Theme, ThemeRegions
from doomgen.storage import Storable, json_schema


def test_algorithms_alone_allow_no_parts() -> None:
    schema = Map.json_schema([BSP])
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)

    validator.validate({"type": "Map"})
    validator.validate({"type": "Map", "parts": []})
    assert not validator.is_valid({"type": "Map", "parts": [{"type": "Theme"}]})
    assert "Part" not in schema["$defs"]


def test_nested_parts_also_have_to_be_selected() -> None:
    regions = {"type": "ThemeRegions", "themes": [{"type": "Theme"}]}
    recipe = {"type": "Map", "parts": [regions]}
    schema = Map.json_schema([ThemeRegions])

    Draft202012Validator.check_schema(schema)
    assert not Draft202012Validator(schema).is_valid(recipe)
    assert "Theme" not in schema["$defs"]
    Draft202012Validator(Map.json_schema([ThemeRegions, Theme])).validate(recipe)


def test_nested_unions_keep_only_available_choices(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(Storable, "types", Storable.types.copy())

    @dataclass(frozen=True)
    class Settings(Storable):
        rows: Mapping[str, tuple[Area | Theme | int, ...]]
        overrides: Mapping[str, Theme | None]
        layers: tuple[Area | Theme, ...] = ()
        appearance: Theme | Area | None = None

    schema = json_schema(Settings, without=[Area, Theme])
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    settings = {
        "type": "Settings",
        "rows": {"x": [1]},
        "overrides": {"x": None},
        "layers": [],
    }

    validator.validate(settings)
    assert not validator.is_valid({**settings, "rows": {"x": [{"type": "Theme"}]}})
    assert not validator.is_valid({**settings, "overrides": {"x": {"type": "Theme"}}})
    assert not validator.is_valid({**settings, "layers": [{"type": "Theme"}]})
    assert "appearance" not in schema["properties"]
    assert not {"Theme", "Area"} & schema["$defs"].keys()
