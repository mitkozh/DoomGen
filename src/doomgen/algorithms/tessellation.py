"""Clipped Voronoi cells and Lloyd relaxation inside arbitrary polygons."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np
import shapely
from numpy.typing import NDArray
from shapely.geometry import MultiPoint, Polygon

from doomgen.shapes import XY, Region


def sample_points(
    region: Region, n: int, rng: np.random.Generator, max_rounds: int = 50
) -> NDArray[Any]:
    """Uniform random points inside `region` (rejection sampling on its bounding box)."""
    if n <= 0 or region.is_empty:
        return np.empty((0, 2))
    minx, miny, maxx, maxy = region.bounds
    out = []
    have = 0
    for _ in range(max_rounds):
        batch = rng.uniform(
            [minx, miny], [maxx, maxy], size=(max(2 * (n - have), 16), 2)
        )
        inside = batch[shapely.contains_xy(region, batch[:, 0], batch[:, 1])]
        out.append(inside)
        have += len(inside)
        if have >= n:
            break
    pts = np.vstack(out) if out else np.empty((0, 2))
    if len(pts) < n:
        rp = region.representative_point()
        pad = np.tile([rp.x, rp.y], (n - len(pts), 1))
        pts = np.vstack([pts, pad])
    return pts[:n]


def clipped_voronoi_cells(
    points: NDArray[Any] | Sequence[XY], clip: Region
) -> list[Region]:
    """Voronoi cell of each point (same order as `points`) clipped to `clip`."""
    pts = np.asarray(points, dtype=float).reshape(-1, 2)
    if len(pts) == 0:
        return []
    if len(pts) == 1:
        return [clip]
    unique_pts, inverse = np.unique(pts, axis=0, return_inverse=True)
    if len(unique_pts) == 1:
        return [clip] * len(pts)
    ordered = True
    try:
        diagram = shapely.voronoi_polygons(
            MultiPoint(unique_pts), extend_to=clip, ordered=True
        )
        cells = np.array(list(diagram.geoms), dtype=object)
    except (shapely.errors.ShapelyError, TypeError):
        ordered = False
        diagram = shapely.voronoi_polygons(MultiPoint(unique_pts), extend_to=clip)
        cells = np.array(list(diagram.geoms), dtype=object)
    if not ordered or len(cells) != len(unique_pts):
        matched = []
        for x, y in unique_pts:
            pt = shapely.Point(x, y)
            hit = next((c for c in cells if c.covers(pt)), Polygon())
            matched.append(hit)
        cells = np.array(matched, dtype=object)
    shapely.prepare(clip)
    is_cut = ~shapely.contains_properly(clip, cells)
    cells[is_cut] = shapely.intersection(cells[is_cut], clip)
    return [cells[int(idx)] for idx in inverse]


def lloyd_relax(
    region: Region,
    n: int,
    rng: np.random.Generator,
    iterations: int = 5,
    initial: NDArray[Any] | None = None,
) -> NDArray[Any]:
    """Centroidal-Voronoi points: random samples moved to their clipped-cell centroids."""
    if n <= 0 or region.is_empty:
        return np.empty((0, 2))
    if n == 1:
        c = region.centroid
        if not region.contains(c):
            c = region.representative_point()
        return np.array([[c.x, c.y]])
    pts = (
        sample_points(region, n, rng)
        if initial is None
        else np.asarray(initial, dtype=float)
    )
    for _ in range(iterations):
        # Tiny jitter keeps coincident points from collapsing into one cell.
        jitter = rng.normal(scale=1e-3, size=pts.shape)
        cells = np.array(clipped_voronoi_cells(pts + jitter, region))
        has_space = ~shapely.is_empty(cells)
        cells = cells[has_space]
        centers = shapely.centroid(cells)
        outside = ~shapely.contains(region, centers)
        centers[outside] = shapely.point_on_surface(cells[outside])
        pts = pts.copy()
        pts[has_space] = shapely.get_coordinates(centers)
    return pts
