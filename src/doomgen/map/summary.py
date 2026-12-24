"""A short text about a map, for people and language models."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping, Sequence
from typing import Any


def summarize(description: Mapping[str, Any]) -> str:
    """The most important parts of a description."""
    left, bottom, right, top = description["bounds"]
    areas = description["areas"]
    unreachable = [
        name
        for name, area in areas.items()
        if not area["is_reachable"] and area["ceiling"] > area["floors"][0]
    ]
    return "\n".join(
        [
            f"{description['format']} map, {right - left:g} x {top - bottom:g} units",
            "Areas:",
            *(f"- {line}" for line in _describe_areas(description)),
            "Order:",
            *(
                f"{number}. {_describe_step(step)}"
                for number, step in enumerate(description["progress"], 1)
            ),
            *([f"Out of reach: {', '.join(unreachable)}"] if unreachable else []),
        ]
    )


def _describe_areas(description: Mapping[str, Any]) -> Iterator[str]:
    neighbours: defaultdict[str, list[str]] = defaultdict(list)
    for link in description["connections"]:
        start, end = link["areas"]
        neighbours[start].append(end)
        neighbours[end].append(start)
    things: defaultdict[str, Counter[str]] = defaultdict(Counter)
    for thing in description["things"]:
        things[thing["area"]][thing["kind"]] += 1
    for name, area in description["areas"].items():
        x, y = area["center"]
        floors = " and ".join(map(str, area["floors"]))
        facts = [
            f"{_describe_size(area)} around ({x}, {y})",
            f"floor {floors}, ceiling {area['ceiling']}",
        ]
        if area["damage"]:
            facts.append(f"damage {area['damage']}")
        if ways := dict.fromkeys(_join(needs) for needs in area["needs"] if needs):
            facts.append(f"moves with {' or '.join(ways)}")
        if neighbours[name]:
            facts.append(f"next to {', '.join(neighbours[name])}")
        facts += [f"{count} {kind}" for kind, count in things[name].items()]
        yield f"{name}: {'; '.join(facts)}"


def _describe_size(area: Mapping[str, Any]) -> str:
    xs, ys = zip(
        *(corner for polygon in area["polygons"] for corner in polygon[0]), strict=True
    )
    return f"{max(xs) - min(xs)} x {max(ys) - min(ys)}"


def _join(needs: Sequence[Mapping[str, Any]]) -> str:
    return " and ".join(need["text"] for need in needs)


def _describe_step(step: Mapping[str, Any]) -> str:
    facts = {
        "reach": step["areas"],
        "find": step["keys"],
        "start actions for": step["tags"],
    }
    return "; ".join(
        f"{verb} {', '.join(map(str, names))}" for verb, names in facts.items() if names
    )
