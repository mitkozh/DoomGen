"""Every example gives a playable map."""

from __future__ import annotations

import pytest

from doomgen import Map
from examples.algorithms import LINKS, ROOMS, WALLS, make_level
from examples.dandelion import make_dandelion
from examples.geometry_and_placement import make_map
from examples.geometry_styles import with_style
from examples.key_maze import MazeSettings, make_maze
from examples.language_model import ANSWERS, TASK, write_map
from examples.team_arena import make_arena
from examples.training_set import make_batch

SEEDS = [3, 7, 11]


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("style", ["exact", "voronoi", "mixed"])
def test_geometry_styles(style, seed):
    assert with_style(style, seed).problems() == ()


@pytest.mark.parametrize("seed", SEEDS)
def test_players_start_far_apart(seed):
    example = make_map(seed)

    assert example.problems() == ()
    assert example.plan().distance("PLAYER1_START", "PLAYER2_START") >= 1000


@pytest.mark.parametrize("seed", SEEDS)
def test_dandelion(seed):
    example = make_dandelion(seed)

    assert example.problems() == ()
    assert Map.from_json(example.to_json()) == example


@pytest.mark.parametrize("cell_size", [128, 256])
@pytest.mark.parametrize("seed", SEEDS)
def test_the_key_maze_can_be_solved(seed, cell_size):
    example = make_maze(MazeSettings(seed=seed, cell_size=cell_size))

    assert example.problems() == ()
    assert "goal" in example.plan().reachable("PLAYER1_START")


@pytest.mark.parametrize("walls", WALLS)
@pytest.mark.parametrize("rooms", ROOMS)
def test_algorithms_can_be_mixed(rooms, walls):
    number = [*ROOMS].index(rooms) + [*WALLS].index(walls)
    links = [*LINKS][number % len(LINKS)]
    example = make_level(rooms, links, walls, "poisson", seed=number)

    assert example.problems() == ()
    assert "room 3" in example.plan().reachable("PLAYER1_START")


@pytest.mark.parametrize("teams", [2, 4])
def test_the_arena_is_fair(teams):
    plan = make_arena(teams).plan()
    walks = [
        plan.distance(f"PLAYER{2 * team - 1}_START", "arena")
        for team in range(1, teams + 1)
    ]

    assert make_arena(teams).problems() == ()
    assert walks == pytest.approx([walks[0]] * teams, rel=0.02)
    assert "arena" in plan.reachable("PLAYER1_START")


def test_missions_get_harder():
    missions = [found.map for found in make_batch(16)]
    locks = [
        len({type.lock for type in mission.parts[0].links} - {None})
        for mission in missions
    ]

    assert all(mission.problems() == () for mission in missions)
    assert (locks[0], locks[-1]) == (0, 3)


def test_a_language_model_can_fix_its_mistakes():
    questions = []

    def ask(question: str) -> str:
        questions.append(question)
        return ANSWERS[len(questions) - 1]

    assert write_map(ask, TASK).problems() == ()
    assert "the areas do not touch. Use a Corridor or Stairs." in questions[1]


def test_answers_can_be_in_markdown():
    answer = f"Here is your map:\n```json\n{ANSWERS[1]}\n```\nHave fun!"

    assert write_map(lambda question: answer, TASK, tries=1).problems() == ()


def test_a_model_that_does_not_learn_is_an_error():
    with pytest.raises(ValueError, match="no playable map after 2 tries"):
        write_map(lambda question: ANSWERS[0], TASK, tries=2)
