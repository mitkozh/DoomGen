"""Algorithms do what their authors describe."""

from __future__ import annotations

import itertools
import math
from collections import Counter

import networkx as nx
import numpy as np
import pytest
from scipy.ndimage import label
from scipy.spatial.distance import pdist
from scipy.stats import chisquare
from shapely.geometry import MultiPolygon, Polygon, box
from shapely.ops import unary_union

from doomgen.algorithms import (
    BSP,
    AldousBroder,
    DartThrowing,
    DiamondSquare,
    Grid,
    GrowingTree,
    Halton,
    HuntAndKill,
    Kruskal,
    LloydRelaxation,
    MarkovChain,
    MinimumSpanningTree,
    PerlinNoise,
    PoissonDisk,
    Prim,
    RandomRooms,
    RecursiveBacktracker,
    RecursiveDivision,
    SimplexNoise,
    UniformRandom,
    Wilson,
    WorleyNoise,
    evolve,
    map_elites,
)
from doomgen.algorithms.caves import (
    cellular_automaton,
    diffusion_limited_aggregation,
    drunkards_walk,
)
from doomgen.algorithms.contours import Raster
from doomgen.algorithms.grammars import find_matches
from doomgen.algorithms.lsystems import draw, rewrite
from doomgen.algorithms.midpoint_displacement import displace_midpoints
from doomgen.algorithms.noise import diamond_square, perlin, simplex
from doomgen.algorithms.wave_function_collapse import collapse
from doomgen.shapes import polygons
from doomgen.storage import InvalidValue

L_SHAPE = Polygon([(0, 0), (900, 0), (900, 300), (300, 300), (300, 900), (0, 900)])

# From the reference implementation at https://mrl.cs.nyu.edu/~perlin/noise.
PERLIN_PERMUTATION = """
151 160 137 91 90 15 131 13 201 95 96 53 194 233 7 225 140 36 103 30 69 142 8 99 37
240 21 10 23 190 6 148 247 120 234 75 0 26 197 62 94 252 219 203 117 35 11 32 57 177
33 88 237 149 56 87 174 20 125 136 171 168 68 175 74 165 71 134 139 48 27 166 77 146
158 231 83 111 229 122 60 211 133 230 220 105 92 41 55 46 245 40 244 102 143 54 65
25 63 161 1 216 80 73 209 76 132 187 208 89 18 169 200 196 135 130 116 188 159 86
164 100 109 198 173 186 3 64 52 217 226 250 124 123 5 202 38 147 118 126 255 82 85
212 207 206 59 227 47 16 58 17 182 189 28 42 223 183 170 213 119 248 152 2 44 154
163 70 221 153 101 155 167 43 172 9 129 22 39 253 19 98 108 110 79 113 224 232 178
185 112 104 218 246 97 228 251 34 242 193 238 210 144 12 191 179 162 241 81 51 145
235 249 14 239 107 49 192 214 31 181 199 106 157 184 84 204 176 115 121 50 45 127 4
150 254 138 236 205 93 222 114 67 29 24 72 243 141 128 195 78 66 215 61 156 180
"""


def make_rng(seed: int = 0) -> np.random.Generator:
    return np.random.default_rng(seed)


def make_grid(columns: int, rows: int) -> nx.Graph:
    cells = [*itertools.product(range(columns), range(rows))]
    graph = nx.Graph()
    for number, cell in enumerate(cells):
        graph.add_node(number, at=cell)
    graph.add_edges_from(
        (one, other)
        for one, other in itertools.combinations(graph, 2)
        if math.dist(cells[one], cells[other]) == 1
    )
    return graph


class TestSpanningTrees:
    TREES = (
        RecursiveBacktracker(),
        HuntAndKill(),
        GrowingTree(),
        Prim(),
        Kruskal(),
        Wilson(),
        AldousBroder(),
        RecursiveDivision(),
        MinimumSpanningTree(),
    )

    @pytest.mark.parametrize("tree", TREES, ids=lambda tree: type(tree).__name__)
    def test_every_piece_is_joined_without_loops(self, tree):
        pieces = nx.disjoint_union(make_grid(7, 5), make_grid(3, 2))
        edges = tree.join(pieces, make_rng(1))
        joined = nx.Graph(edges)

        assert len(edges) == 34 + 5
        assert nx.is_forest(joined) and nx.number_connected_components(joined) == 2
        assert all(pieces.has_edge(*edge) for edge in edges)
        assert edges == tree.join(pieces, make_rng(1))

    @pytest.mark.parametrize("tree", [Wilson(), AldousBroder()])
    def test_all_mazes_have_the_same_chance(self, tree):
        grid = make_grid(3, 2)
        rng = make_rng(4)
        found = Counter(
            frozenset(map(frozenset, tree.join(grid, rng))) for _ in range(3000)
        )

        assert len(found) == 15  # By Kirchhoff's theorem.
        assert chisquare([*found.values()]).pvalue > 0.01

    def test_prim_has_more_dead_ends_than_a_backtracker(self):
        def dead_ends(tree) -> int:
            mazes = [
                nx.Graph(tree.join(make_grid(12, 12), make_rng(n))) for n in range(5)
            ]
            return sum(ways == 1 for maze in mazes for _, ways in maze.degree)

        assert dead_ends(RecursiveBacktracker()) < 0.5 * dead_ends(Prim())

    def test_a_division_leaves_one_way_through_the_first_wall(self):
        edges = RecursiveDivision().join(make_grid(12, 2), make_rng())
        crossed = Counter(tuple(sorted(node // 2 for node in edge)) for edge in edges)

        assert 1 in [count for (left, right), count in crossed.items() if left < right]

    def test_the_minimum_is_the_shortest(self):
        graph = make_grid(3, 1)
        graph.add_edge(0, 2)

        assert {*MinimumSpanningTree().join(graph, make_rng())} == {(0, 1), (1, 2)}


class TestPartitions:
    @pytest.mark.parametrize("partition", [BSP(9), Grid(4, 3)])
    def test_pieces_fill_the_space(self, partition):
        pieces = partition.split(box(0, 0, 1600, 1200), 32, make_rng(2))

        assert unary_union(pieces).area == pytest.approx(1600 * 1200)
        assert sum(piece.area for piece in pieces) == pytest.approx(1600 * 1200)
        assert len(pieces) == (9 if isinstance(partition, BSP) else 12)

    def test_random_rooms_do_not_overlap(self):
        space = box(0, 0, 3000, 3000).difference(box(1000, 1000, 2000, 2000))
        rooms = RandomRooms(10).split(space, 64, make_rng())

        assert len(rooms) == 10
        assert unary_union(rooms).area == pytest.approx(sum(r.area for r in rooms))
        assert space.covers(unary_union(rooms))
        assert nx.is_connected(nx.Graph(RandomRooms(10).neighbours(rooms, 0)))


class TestSampling:
    @pytest.mark.parametrize(
        "sampling",
        [UniformRandom(), DartThrowing(), PoissonDisk(), LloydRelaxation(), Halton()],
        ids=lambda sampling: type(sampling).__name__,
    )
    def test_points_are_inside(self, sampling):
        points = sampling.sample(L_SHAPE, 40, 50, make_rng())

        assert len(points) == 40
        assert all(L_SHAPE.buffer(1e-6).contains(p) for p in map(_point, points))
        assert (points == sampling.sample(L_SHAPE, 40, 50, make_rng())).all()

    @pytest.mark.parametrize("sampling", [DartThrowing(), PoissonDisk()])
    def test_points_keep_their_distance(self, sampling):
        assert pdist(sampling.sample(L_SHAPE, 500, 50, make_rng())).min() >= 50

    def test_poisson_disks_leave_no_large_gaps(self):
        points = PoissonDisk().sample(L_SHAPE, 10_000, 40, make_rng())
        covered = unary_union([_point(point).buffer(80) for point in points])

        assert covered.covers(L_SHAPE)

    def test_poisson_disks_fill_all_rooms(self):
        rooms = [box(1000 * number, 0, 1000 * number + 500, 500) for number in range(3)]
        points = PoissonDisk().sample(MultiPolygon(rooms), 999, 50, make_rng())

        assert all(
            unary_union([_point(point).buffer(100) for point in points]).covers(room)
            for room in rooms
        )

    def test_halton_points_are_more_even_than_random_ones(self):
        def unevenness(sampling) -> float:
            points = sampling.sample(box(0, 0, 1, 1), 400, 0, make_rng())
            return float(np.histogram2d(*points.T, bins=5, range=[(0, 1)] * 2)[0].std())

        assert unevenness(Halton()) < 0.5 * unevenness(UniformRandom())


def _point(xy):
    return Polygon().centroid if xy is None else box(*xy, *xy).centroid


class TestNoise:
    PLACES = np.meshgrid(np.arange(0, 2000, 8.0), np.arange(0, 1500, 8.0))

    def test_perlin_noise_is_that_of_the_reference(self):
        permutation = np.array(PERLIN_PERMUTATION.split(), int)
        x, y, z = (np.array([number]) for number in (3.14, 42, 7))

        assert perlin(x, y, z, permutation) == pytest.approx(0.13691995878400012)

    def test_simplex_noise_is_0_at_the_corners_of_triangles(self):
        i, j = (axis.ravel() for axis in np.indices((9, 9)))
        back = (i + j) * (3 - math.sqrt(3)) / 6
        permutation = make_rng().permutation(256)

        assert simplex(i - back, j - back, permutation) == pytest.approx(0, abs=1e-9)
        assert (
            0.8
            < np.abs(simplex(*(make_rng().random((2, 10**5)) * 99), permutation)).max()
            <= 1
        )

    @pytest.mark.parametrize(
        "noise", [PerlinNoise(), SimplexNoise(), WorleyNoise(), DiamondSquare()]
    )
    def test_noise_changes_smoothly(self, noise):
        values = noise.sample(*self.PLACES, make_rng(3))

        assert np.ptp(values) > 0.5
        assert np.abs(values).max() <= 1
        assert max(np.abs(np.diff(values, axis=axis)).max() for axis in (0, 1)) < 0.3

    def test_fine_bubbles_only_need_the_points_around(self):
        places = np.array([0.0, 1e6])

        assert WorleyNoise(1, 9).sample(places, places, make_rng()).shape == (2,)

    def test_flat_diamonds_and_squares_are_averages(self):
        class NoJitter:
            """The corners are 0, 1, 2 and 3, and nothing is random."""

            def uniform(self, low, high, shape):
                is_corners = low == -1 and shape == (2, 2)
                return np.arange(4).reshape(2, 2) if is_corners else np.zeros(shape)

        heights = diamond_square(1, 0.5, NoJitter())

        assert heights[1, 1] == 1.5
        assert heights[0, 1] == pytest.approx((0 + 1 + 1.5) / 3)
        assert diamond_square(4, 0.5, make_rng()).shape == (17, 17)

    def test_smooth_landscapes_have_smaller_bumps(self):
        def bumps(smoothness: float) -> float:
            return float(np.diff(diamond_square(7, smoothness, make_rng())).std())

        assert bumps(1) < 0.3 * bumps(0)


@pytest.mark.parametrize("low, pieces", [(0, 1), (-9, 2)])
def test_opposite_corners_are_connected_if_the_middle_is_high(low, pieces):
    raster = Raster(box(0, 0, 1, 1), 1)
    values = np.full(raster.shape, float(low))
    values[0, 0] = values[1, 1] = 2

    assert len(polygons(raster.above(values, 1))) == pieces


def test_marching_squares_follow_the_level():
    raster = Raster(box(-100, -100, 100, 100), 4)
    disk = raster.above(-np.hypot(raster.x, raster.y), -80)

    assert disk.area == pytest.approx(math.pi * 80**2, rel=0.01)
    assert disk.symmetric_difference(_point((0, 0)).buffer(80)).area < 100


class TestCaves:
    SPACE = np.pad(np.ones((30, 20), bool), 1)
    START = (15, 10)

    def test_the_4_5_rule(self):
        class Rock:
            """Random numbers that make a wall of three cells."""

            def random(self, shape):
                numbers = np.ones(shape)
                numbers[2, 2:5] = 0
                return numbers

        space = np.pad(np.ones((5, 5), bool), 1)
        opened = cellular_automaton(space, 0.5, 0, 1, Rock(), np.zeros_like(space))

        # A cell gets a wall if there are five in the square around it, also outside.
        assert [*map(tuple, np.argwhere(space & ~opened))] == [
            *[(1, 1), (1, 2), (1, 3), (1, 4), (1, 5)],
            *[(5, 1), (5, 5)],
        ]

    @pytest.mark.parametrize("space", [SPACE, SPACE[1:-1, 1:-1]])
    def test_walks_and_aggregates_are_in_one_piece(self, space):
        walk = drunkards_walk(space, self.START, 500, 0.3, make_rng())
        frost = diffusion_limited_aggregation(space, self.START, 500, make_rng())

        for opened in (walk, frost):
            assert opened.shape == space.shape
            assert opened.sum() == 500 and opened[self.START]
            assert label(opened)[1] == 1
            assert not (opened & ~space).any()

    def test_an_aggregate_has_more_ends_than_a_walk(self):
        def count_ends(opened) -> int:
            around = sum(
                np.roll(opened, *move) for move in [(1, 0), (-1, 0), (1, 1), (-1, 1)]
            )
            return int((opened & (around == 1)).sum())

        walk = drunkards_walk(self.SPACE, self.START, 150, 0, make_rng())
        frost = diffusion_limited_aggregation(self.SPACE, self.START, 150, make_rng())

        assert count_ends(frost) > 2 * count_ends(walk)


class TestLSystems:
    def test_algae_grow_like_fibonacci_numbers(self):
        rules = {"A": ["AB"], "B": ["A"]}
        texts = [rewrite("A", rules, n, make_rng(), 1000) for n in range(8)]

        assert texts[:4] == ["A", "AB", "ABA", "ABAAB"]
        assert [len(text) for text in texts] == [1, 2, 3, 5, 8, 13, 21, 34]

    def test_a_dragon_curve_never_uses_a_line_twice(self):
        text = rewrite("F", {"F": ["F+G"], "G": ["F-G"]}, 8, make_rng(), 10_000)
        lines = draw(text, 90)

        assert len(lines.geoms) == 2**8
        assert unary_union(lines).length == pytest.approx(2**8)

    def test_branches_go_on_where_they_started(self):
        stem, left, right = draw("F[+F]-F", 90).geoms

        assert stem.coords[1] == pytest.approx((0, 1))
        assert left.coords[1] == pytest.approx((-1, 1))
        assert right.coords[1] == pytest.approx((1, 1))

    def test_endless_growth_is_stopped(self):
        with pytest.raises(ValueError, match="more than 100 symbols"):
            rewrite("F", {"F": ["FF"]}, 50, make_rng(), 100)


def test_fractal_lines_keep_their_ends():
    line = displace_midpoints((0, 0), (1024, 0), 100, 1, 32, make_rng())

    assert len(line) == 33 and (line[0], line[-1]) == ((0, 0), (1024, 0))
    assert 0 < max(abs(y) for _, y in line) < 200


class TestWaveFunctionCollapse:
    @staticmethod
    def may_differ_by_one(count: int) -> np.ndarray:
        numbers = np.arange(count)
        return np.stack([np.abs(numbers[:, None] - numbers) <= 1] * 4)

    def test_neighbours_always_fit(self):
        fits = self.may_differ_by_one(5)
        chosen = collapse(np.ones((12, 9, 5), bool), fits, np.ones(5), make_rng())

        assert len(np.unique(chosen)) > 2
        for axis in (0, 1):
            assert np.abs(np.diff(chosen, axis=axis)).max() <= 1

    def test_fixed_tiles_spread_to_the_others(self):
        possible = np.ones((5, 1, 5), bool)
        possible[0, 0] = [True, False, False, False, False]
        possible[4, 0] = [False, False, False, False, True]
        chosen = collapse(possible, self.may_differ_by_one(5), np.ones(5), make_rng())

        assert chosen.ravel().tolist() == [0, 1, 2, 3, 4]

    def test_there_is_nothing_if_no_tile_fits(self):
        possible = np.ones((3, 1, 5), bool)
        possible[0, 0, 1:] = possible[2, 0, :4] = False

        assert (
            collapse(possible, self.may_differ_by_one(5), np.ones(5), make_rng())
            is None
        )

    def test_weights_decide_how_common_tiles_are(self):
        fits = np.ones((4, 2, 2), bool)
        chosen = collapse(
            np.ones((40, 40, 2), bool), fits, np.array([9, 1]), make_rng()
        )

        assert np.mean(chosen == 0) == pytest.approx(0.9, abs=0.03)


def test_patterns_are_found_in_graphs():
    graph = [("a", "b", None), ("b", "c", "RED"), ("b", "d", None)]
    pattern = [("x", "y", None), ("y", "z", "RED")]

    assert [*find_matches(pattern, graph)] == [({"x": "a", "y": "b", "z": "c"}, (0, 1))]
    assert len([*find_matches([("x", "y", None), ("z", "w", None)], graph)]) == 0


class TestMarkovChains:
    def test_chances_are_learned_from_examples(self):
        chain = MarkovChain.learn([["a", "b", "a", "c"], ["a", "b"]])

        assert chain == MarkovChain({"a": {"b": 2, "c": 1}, "b": {"a": 1}}, "a")

    def test_a_walk_follows_the_chances(self):
        chain = MarkovChain({"a": {"a": 3, "b": 1}, "b": {"a": 1}}, "a")
        steps = Counter(itertools.pairwise(chain.walk(20_000, make_rng())))

        assert ("b", "b") not in steps
        after_a = steps["a", "a"] + steps["a", "b"]
        assert steps["a", "b"] / after_a == pytest.approx(0.25, abs=0.02)

    def test_a_walk_ends_where_nothing_follows(self):
        assert MarkovChain({"a": {"b": 1}}, "a").walk(9, make_rng()) == ["a", "b"]

    def test_negative_chances_are_errors(self):
        with pytest.raises(InvalidValue, match="negative"):
            MarkovChain({"a": {"b": -1}}, "a")


class TestSearch:
    @staticmethod
    def draw(rng):
        return rng.uniform(-10, 10, 2)

    @staticmethod
    def move(place, rng):
        return place + rng.normal(0, 0.5, 2)

    def test_elites_are_the_best_of_their_niches(self):
        seen = []

        def judge(place):
            seen.append(place)
            niche = math.floor(place[0])
            return (-abs(place[1]), niche) if abs(place[0]) < 5 else None

        elites = map_elites(self.draw, self.move, judge, tries=2000, seed=1)

        assert {*elites} == {*range(-5, 5)}
        for niche, elite in elites.items():
            rivals = [abs(y) for x, y in seen if math.floor(x) == niche]
            assert -elite.score == min(rivals) < 0.1

    def test_the_best_one_is_not_scored_again(self):
        scored = []

        def score(place) -> float:
            scored.append(place)
            return float(len(scored))

        evolve(self.draw, self.move, score, size=5, generations=3)

        assert len(scored) == 5 + 3 * 4

    def test_nobody_cannot_evolve(self):
        with pytest.raises(ValueError, match="at least 1"):
            evolve(self.draw, self.move, float, size=0)

    @pytest.mark.parametrize("cross", [None, lambda one, other, rng: (one + other) / 2])
    def test_evolution_gets_close_to_the_goal(self, cross):
        def score(place) -> float:
            return -math.dist(place, (3, -4))

        first, best = (
            evolve(self.draw, self.move, score, cross, generations=n) for n in (0, 40)
        )

        assert score(best) > max(score(first), -0.2)
