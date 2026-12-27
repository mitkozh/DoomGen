"""Many maps that are drawn from the same function."""

from __future__ import annotations

import json
import random
from dataclasses import replace

import pytest

from doomgen import Batch, Map, Maze, ScatteredThings


def make_maze(seed: int, size: int, enemies: int = 0) -> Map:
    maze = Maze(size, size)
    start = ScatteredThings("PLAYER1_START", maze.room(0, 0))
    imps = ScatteredThings("IMP", maze.rooms, enemies)
    return Map((maze, start, *([imps] if enemies else [])), seed=seed)


def draw_size(rng: random.Random, number: int) -> dict[str, int]:
    """Mazes that get larger, with a random number of enemies."""
    return {"size": 2 + number // 2, "enemies": rng.randint(1, 5)}


def has_short_way(plan) -> bool:
    return plan.distance("room 0 0", "room 1 1") < 600


BATCH = Batch(make_maze, draw_size, 5, rules=(has_short_way,), seed=3)


def test_maps_follow_the_rules():
    assert all(has_short_way(found.plan()) for _, found in BATCH)


def test_parameters_depend_on_the_number():
    drawn = [found.parameters for found in BATCH]

    assert [one["size"] for one in drawn] == [2, 2, 3, 3, 4]
    assert len({one["seed"] for one in drawn}) == 5
    assert drawn == [found.parameters for found in BATCH]


def test_the_number_of_workers_changes_nothing(tmp_path):
    first = BATCH.save(tmp_path / "one")
    second = BATCH.save(tmp_path / "three", workers=3)
    files = sorted(path.name for path in (tmp_path / "one").iterdir())

    assert first == second
    assert files == [*(f"{number}.wad" for number in range(5)), "manifest.json"]
    for name in files:
        one, other = tmp_path / "one" / name, tmp_path / "three" / name
        assert one.read_bytes() == other.read_bytes()


def test_the_manifest_describes_every_map(tmp_path):
    Batch(make_maze, draw_size, 2, config={"episode_timeout": 700}).save(tmp_path)
    [_, entry] = json.loads((tmp_path / "manifest.json").read_text())

    assert entry["file"] == "1.wad"
    assert entry["parameters"].keys() == {"seed", "size", "enemies"}
    assert "room 1 1" in entry["description"]["areas"]
    assert "episode_timeout = 700" in (tmp_path / "1.cfg").read_text()


def test_manifests_can_leave_out_details(tmp_path):
    [entry] = Batch(make_maze, draw_size, 1, details=False).save(tmp_path)

    assert "areas" in entry["description"]
    assert "sightlines" not in entry["description"]


def test_impossible_rules_are_errors():
    batch = Batch(make_maze, draw_size, 1, rules=(lambda plan: False,), tries=3)

    with pytest.raises(ValueError, match="map 0: none of 3 draws .* breaks a rule"):
        batch.draw(0)


def test_workers_need_functions_that_they_can_find(tmp_path):
    batch = Batch(make_maze, lambda rng, number: {"size": 2}, 2)

    with pytest.raises(ValueError, match="functions at the top level of a module"):
        batch.save(tmp_path, workers=2)


def test_a_batch_needs_a_try():
    with pytest.raises(ValueError, match="at least one of its `tries`"):
        Batch(make_maze, draw_size, 1, tries=0).draw(0)


class TestStreams:
    def test_maps_come_in_the_order_of_the_batch(self, tmp_path):
        BATCH.save(tmp_path / "all")

        found = [
            (path.name, parameters, path.read_bytes())
            for path, parameters in BATCH.stream(tmp_path / "some")
        ]

        assert [parameters for _, parameters, _ in found] == [
            one.parameters for one in BATCH
        ]
        for name, _, content in found:
            assert content == (tmp_path / "all" / name).read_bytes()

    def test_old_files_are_deleted(self, tmp_path):
        stream = BATCH.stream(tmp_path, workers=1)
        first, second = next(stream), next(stream)

        assert not first.path.exists() and second.path.exists()

        assert len([*stream]) == 3
        assert not [*tmp_path.iterdir()]

    def test_they_can_go_on_later(self, tmp_path):
        [last] = BATCH.stream(tmp_path, workers=1, start=4, keep=True)

        assert last.parameters == BATCH.draw(4).parameters
        assert last.path.exists()

    def test_only_the_last_file_is_left_after_a_break(self, tmp_path):
        endless = replace(BATCH, count=10**9)

        stream = endless.stream(tmp_path, workers=1)
        first, second = next(stream), next(stream)
        stream.close()

        assert [*tmp_path.iterdir()] == [second.path] != [first.path]
