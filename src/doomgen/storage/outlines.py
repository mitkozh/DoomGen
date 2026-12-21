"""Shapes as settings."""

from __future__ import annotations

import inspect
from collections.abc import Callable, Iterator, Mapping
from typing import Any

import numpy as np
import shapely
from numpy.typing import NDArray
from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry

from doomgen.storage.annotations import Change, InvalidValue, Role
from doomgen.storage.kinds import Json, Kind, list_of, object_of

SHAPES: dict[str, Callable[..., BaseGeometry]] = {}
"""Functions that create an outline, which JSON can call by name."""


MAX_SIZE = 2**16
"""How wide a map can be, as it stores coordinates in 16 bits."""

_GEOJSON = ("Polygon", "MultiPolygon")


class Outline(Kind):
    """A polygon, as GeoJSON or as a call of one of the `SHAPES`."""

    name = "a shape"
    title = "Outline"

    def convert(self, value: Any) -> Any:
        if isinstance(value, Mapping):
            value = self._load(dict(value))
        outline = super().convert(value)
        if not outline.is_valid:
            reason = shapely.is_valid_reason(outline)
            raise InvalidValue(("", f"is not a possible shape: {reason}"))
        return shapely.transform(outline, _without_noise)

    def accepts(self, value: Any) -> bool:
        return isinstance(value, (shapely.Polygon, shapely.MultiPolygon))

    def replace(self, value: Any, change: Change) -> Any:
        return change(Role.OUTLINE, value)

    def definition(self) -> Json:
        number = {"type": "number", "minimum": -MAX_SIZE, "maximum": MAX_SIZE}
        corner = {"type": "array", "items": number, "minItems": 2, "maxItems": 2}
        polygon = list_of(list_of(corner))
        choices = [
            object_of({"type": {"const": "Polygon"}, "coordinates": polygon}),
            object_of(
                {"type": {"const": "MultiPolygon"}, "coordinates": list_of(polygon)}
            ),
            *(
                object_of(
                    {"type": {"const": name}}
                    | dict.fromkeys(_arguments(create), number),
                    optional=[
                        key
                        for key, is_needed in _arguments(create).items()
                        if not is_needed
                    ],
                )
                for name, create in SHAPES.items()
            ),
        ]
        return {"anyOf": choices}

    def _load(self, value: Json) -> Any:
        name = value.pop("type", None)
        if name not in (*SHAPES, *_GEOJSON):
            known = ", ".join((*SHAPES, *_GEOJSON))
            problem = "is missing" if name is None else f"cannot be {name!r}"
            raise InvalidValue(("type", f"{problem}; the shapes are {known}"))
        for number in _flatten(value):
            if isinstance(number, (int, float)) and not abs(number) <= MAX_SIZE:
                message = f"only takes numbers from {-MAX_SIZE} to {MAX_SIZE}"
                raise InvalidValue(("", message))
        try:
            if name in SHAPES:
                return SHAPES[name](**value)
            return shape({"type": name, **value})
        except (
            AttributeError,
            KeyError,
            TypeError,
            ValueError,
            shapely.errors.ShapelyError,
        ) as error:
            raise InvalidValue(("", f"is not a shape: {error}")) from error


def _flatten(value: Any) -> Iterator[Any]:
    """Everything in nested lists and objects."""
    if isinstance(value, (Mapping, list, tuple)):
        inner = value.values() if isinstance(value, Mapping) else value
        for item in inner:
            yield from _flatten(item)
    else:
        yield value


def _without_noise(corners: NDArray[Any]) -> NDArray[Any]:
    """Drop the last digits, in which sines and cosines differ between systems."""
    rounded: NDArray[Any] = np.round(corners, 6) + 0.0
    return rounded


def _arguments(create: Callable[..., Any]) -> dict[str, bool]:
    """The parameters of a function and whether they are needed."""
    parameters = inspect.signature(create).parameters.values()
    return {item.name: item.default is item.empty for item in parameters}
