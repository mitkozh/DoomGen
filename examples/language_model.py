"""Letting a language model write maps and fix its own mistakes.

The model answers in JSON that follows the schema of `Map`. Whatever is wrong with
its answer goes back to it as text, until the map can be played. `ask` can be any
function that sends a prompt to a model; without one, two fixed answers show how it
works.

Usage:
    python examples/language_model.py
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from pathlib import Path

from doomgen import (
    Area,
    Corridor,
    Door,
    Exit,
    InvalidValue,
    Key,
    Map,
    ScatteredThings,
    Stairs,
    Switch,
    Thing,
    actors,
    textures,
)

OUTPUT = Path(__file__).resolve().parent / "output" / "language_model.wad"
PARTS = Area, Corridor, Door, Exit, Key, ScatteredThings, Stairs, Switch, Thing
"""What the model may use. A short schema leaves more room for its thoughts."""
TASK = "A start room, a vault behind a red door, and an exit inside of it."

PROMPT = """Write a Doom map as JSON for this task: {task}

Rooms that are not next to each other need a Corridor or Stairs in between.
Monsters: {monsters}
Floor textures: {floors}

The JSON has to follow this schema:
{schema}
"""
CORRECTION = """{prompt}
Your last answer was:
{answer}

It has these problems:
{problems}

Answer with the corrected JSON."""


def write_map(ask: Callable[[str], str], task: str, tries: int = 5) -> Map:
    """The first answer without problems. Raises `ValueError` if there is none."""
    prompt = question = PROMPT.format(
        task=task,
        monsters=", ".join(actors("Monster")),
        floors=", ".join(textures("floor")),
        schema=json.dumps(Map.json_schema(PARTS)),
    )
    problems = ""
    for _ in range(tries):
        answer = ask(question)
        try:
            found = Map.from_json(without_fences(answer))
        except InvalidValue as error:
            problems = str(error)
        else:
            problems = "\n".join(map(str, found.problems()))
            if not problems:
                return found
        question = CORRECTION.format(prompt=prompt, answer=answer, problems=problems)
    raise ValueError(f"no playable map after {tries} tries:\n{problems}")


def without_fences(answer: str) -> str:
    """The JSON in an answer, which models like to put into a Markdown block."""
    _, _, block = answer.partition("```")
    block, _, _ = block.partition("```")
    return block.removeprefix("json") or answer


ROOMS = """
    {"type": "Area", "name": "start",
     "outline": {"type": "rect", "cx": 0, "cy": 0, "w": 384, "h": 384}},
    {"type": "Area", "name": "vault",
     "outline": {"type": "rect", "cx": 768, "cy": 0, "w": 384, "h": 384}},
    {"type": "Thing", "kind": "PLAYER1_START", "x": -96, "y": 0},
    {"type": "Exit", "area": "vault"},
"""
ANSWERS = (
    f"""{{"type": "Map", "parts": [{ROOMS}
    {{"type": "Door", "start": "start", "end": "vault", "lock": "RED"}}
]}}""",
    f"""{{"type": "Map", "parts": [{ROOMS}
    {{"type": "Corridor", "start": "start", "end": "vault", "name": "hallway"}},
    {{"type": "Door", "start": "hallway", "end": "vault", "lock": "RED"}},
    {{"type": "Key", "kind": "RED"}}
]}}""",
)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    answers = iter(ANSWERS)
    found = write_map(lambda prompt: next(answers), TASK)
    print(found.plan())
    found.build().save(args.output)
    print(f"Wrote {args.output}")
