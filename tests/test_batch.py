"""Many maps that are drawn from the same function."""

from __future__ import annotations

import errno
import json
import random
from dataclasses import replace
from pathlib import Path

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


@pytest.fixture
def no_hardlinks(monkeypatch: pytest.MonkeyPatch) -> None:
    """Folders on drives like FAT, which have no hardlinks."""

    def unsupported(self: Path, target: Path) -> None:
        raise OSError(errno.ENOTSUP, "Operation not supported", str(self))

    monkeypatch.setattr(Path, "hardlink_to", unsupported)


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

    @pytest.mark.parametrize("name", ["0.wad", "0.cfg", "1.wad", "1.cfg"])
    def test_existing_outputs_are_not_replaced(self, tmp_path: Path, name: str) -> None:
        other = tmp_path / name
        other.write_bytes(b"mine")
        batch = replace(BATCH, count=2, nodes=False, config={})

        with pytest.raises(FileExistsError) as caught:
            list(batch.stream(tmp_path, workers=1))

        assert str(caught.value).endswith(f"File exists: {str(other)!r}")
        assert [*tmp_path.iterdir()] == [other]
        assert other.read_bytes() == b"mine"

    def test_a_dangling_link_is_not_an_available_name(self, tmp_path: Path) -> None:
        target = tmp_path / "missing"
        link = tmp_path / "0.wad"
        link.symlink_to(target)

        with pytest.raises(FileExistsError):
            list(replace(BATCH, count=1, nodes=False).stream(tmp_path, keep=True))

        assert link.is_symlink() and not target.exists()

    def test_cleanup_leaves_unrelated_configs(self, tmp_path: Path) -> None:
        other = tmp_path / "0.cfg"
        other.write_text("mine")

        list(replace(BATCH, count=1, nodes=False).stream(tmp_path, workers=1))

        assert other.read_text() == "mine"

    def test_cleanup_leaves_replacements(self, tmp_path: Path) -> None:
        batch = replace(BATCH, count=1, nodes=False, config={})
        stream = batch.stream(tmp_path, workers=1)
        wad = next(stream).path
        cfg = wad.with_suffix(".cfg")
        assert cfg.is_file()
        other = tmp_path / "other"
        other.write_bytes(b"mine")
        other.replace(wad)
        cfg.write_text("edited")

        assert not list(stream)
        assert wad.read_bytes() == b"mine"
        assert cfg.read_text() == "edited"

    def test_early_close_leaves_prefetched_neighbors(self, tmp_path: Path) -> None:
        batch = replace(BATCH, count=2, nodes=False, config={})
        other = tmp_path / "1.wad"
        other.write_bytes(b"mine")
        stream = batch.stream(tmp_path, workers=1)
        first = next(stream).path
        stream.close()

        assert other.read_bytes() == b"mine"
        assert set(tmp_path.iterdir()) == {other, first, first.with_suffix(".cfg")}

    @pytest.mark.usefixtures("no_hardlinks")
    def test_folders_without_hardlinks_get_copies(self, tmp_path: Path) -> None:
        batch = replace(BATCH, count=2, nodes=False, config={})
        batch.save(tmp_path / "all")

        stream = batch.stream(tmp_path / "some", workers=1)
        first = next(stream).path
        content = first.read_bytes()
        assert first.with_suffix(".cfg").is_file()
        second = next(stream).path

        assert content == (tmp_path / "all" / first.name).read_bytes()
        assert not first.exists() and second.exists()
        assert not list(stream)
        assert not [*(tmp_path / "some").iterdir()]

    @pytest.mark.usefixtures("no_hardlinks")
    def test_copies_do_not_replace_existing_outputs(self, tmp_path: Path) -> None:
        other = tmp_path / "0.cfg"
        other.write_bytes(b"mine")
        batch = replace(BATCH, count=1, nodes=False, config={})

        with pytest.raises(FileExistsError) as caught:
            list(batch.stream(tmp_path, workers=1))

        assert str(caught.value).endswith(f"File exists: {str(other)!r}")
        assert [*tmp_path.iterdir()] == [other]
        assert other.read_bytes() == b"mine"

    def test_the_folder_only_holds_finished_maps(self, tmp_path: Path) -> None:
        batch = replace(BATCH, count=3, nodes=False)

        for path, _ in batch.stream(tmp_path, workers=1):
            assert [*tmp_path.iterdir()] == [path]

    def test_they_can_go_on_later(self, tmp_path):
        [last] = BATCH.stream(tmp_path, workers=1, start=4, keep=True)

        assert last.parameters == BATCH.draw(4).parameters
        assert last.path.exists()

    @pytest.mark.parametrize("start", [0, 1])
    def test_they_can_start_again_after_a_break(
        self, tmp_path: Path, start: int
    ) -> None:
        batch = replace(BATCH, count=3, config={})
        stream = batch.stream(tmp_path, workers=1)
        next(stream)
        last = next(stream).path
        stream.close()

        again = [path.name for path, _ in batch.stream(tmp_path, start=start)]

        assert again == [f"{number}.wad" for number in range(start, 3)]
        assert {*tmp_path.iterdir()} == {last, last.with_suffix(".cfg")}

    def test_maps_that_were_saved_before_stay(self, tmp_path: Path) -> None:
        batch = replace(BATCH, count=2, nodes=False, config={})
        batch.save(tmp_path)
        before = {path: path.read_bytes() for path in tmp_path.iterdir()}

        assert len([*batch.stream(tmp_path, workers=1)]) == 2
        assert {path: path.read_bytes() for path in tmp_path.iterdir()} == before

    def test_only_the_last_file_is_left_after_a_break(self, tmp_path):
        endless = replace(BATCH, count=10**9)

        stream = endless.stream(tmp_path, workers=1)
        first, second = next(stream), next(stream)
        stream.close()

        assert [*tmp_path.iterdir()] == [second.path] != [first.path]
