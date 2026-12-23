"""
Geometry module for DoomGen: area shapes, their arrangement and the engines that fit them.
"""

from doomgen.geometry.arrangement import Edge
from doomgen.geometry.base import Geometry
from doomgen.geometry.layout import PolygonLayout
from doomgen.geometry.polygon import PolygonGeometry
from doomgen.geometry.routing import CorridorRoute, route_corridor
from doomgen.geometry.styles import CutCorners, Exact, GeometryStyle, Voronoi
from doomgen.geometry.voronoi import VoronoiGeometry
from doomgen.shapes import as_polygon, circle, rect, regular_polygon, ring

__all__ = [
    "as_polygon",
    "circle",
    "rect",
    "regular_polygon",
    "ring",
    "Edge",
    "Geometry",
    "PolygonGeometry",
    "VoronoiGeometry",
    "GeometryStyle",
    "Exact",
    "CutCorners",
    "Voronoi",
    "PolygonLayout",
    "CorridorRoute",
    "route_corridor",
]
