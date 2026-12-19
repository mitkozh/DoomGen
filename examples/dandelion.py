"""Build the dandelion layout used in the README.

A round central puff with a round golden core, and straight filaments that
radiate out to round seed tufts. The seed decides how many filaments exist,
their angles and lengths, which tufts sit high on steep stairs, and what
enemies spawn where.

The figures are a colored mosaic of the areas with the things drawn as their
Doom sprites, read from an IWAD (Freedoom 2 works), so rendering needs
``--iwad`` or the ``DOOMGEN_IWAD`` environment variable.

Usage:
    python examples/dandelion.py
    python examples/dandelion.py --iwad freedoom2.wad \\
        --render assets/dandelion.png --strip assets/dandelion_seeds.png
"""

from __future__ import annotations

import argparse
import colorsys
import math
import os
import random
from pathlib import Path

from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from doomgen import ProceduralMapBuilder

OUTPUT_DIR = Path(__file__).resolve().parent / "output"
SEEDS = (7, 8, 9)

BOUNDS = (-2200, -2200, 2200, 2200)
PUFF_RADIUS = 640
CORE_RADIUS = 260
CIRCLE_SEGMENTS = 16  # quarter-circle segments: 64-gon puff and core
FILAMENT_BASE_WIDTH = 192  # where the filament leaves the puff
FILAMENT_TIP_WIDTH = 112  # where it meets the tuft
NUM_STEPS = 6
CEILING = 192
ROSTER = ["ZOMBIEMAN", "SHOTGUN_GUY", "IMP", "DEMON"]
TUFT_FLOORS = ["FLAT18", "FLAT19", "FLAT20", "FLAT23", "FLAT5_4", "MFLR8_3"]


def plan(seed: int):
    """Decide filament count, angles, lengths, tufts, and heights."""
    rng = random.Random(seed)
    count = rng.randint(8, 12)
    base = rng.uniform(0, 360)
    angles = sorted(
        (base + i * 360.0 / count + rng.uniform(-6, 6)) % 360 for i in range(count)
    )
    lengths = [rng.randint(1250, 1750) for _ in range(count)]
    radii = [rng.randint(150, 200) for _ in range(count)]
    high = set(rng.sample(range(count), count // 2))
    heights = [
        rng.choice([64, 80, 96]) if i in high else rng.choice([0, 8])
        for i in range(count)
    ]
    return rng, angles, lengths, radii, high, heights


def filament_piece(
    angle: float, r_start: float, r_end: float, length: float
) -> Polygon:
    """Tapered slice of a radial filament between radii `r_start` and `r_end`.

    The filament narrows linearly from the puff edge to the tuft center, so
    consecutive slices share their cut edges exactly.
    """

    def half_width(r: float) -> float:
        t = min(1.0, max(0.0, (r - PUFF_RADIUS) / (length - PUFF_RADIUS)))
        return 0.5 * (
            FILAMENT_BASE_WIDTH + t * (FILAMENT_TIP_WIDTH - FILAMENT_BASE_WIDTH)
        )

    ux, uy = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    px, py = -uy, ux
    corners = []
    for r, side in ((r_start, 1), (r_end, 1), (r_end, -1), (r_start, -1)):
        w = side * half_width(r)
        corners.append((ux * r + px * w, uy * r + py * w))
    return Polygon(corners)


def build_dandelion(seed: int = 7) -> ProceduralMapBuilder:
    """Build the dandelion layout without writing a WAD."""
    rng, angles, lengths, radii, high, heights = plan(seed)
    builder = ProceduralMapBuilder(bounds=BOUNDS, seed=seed)

    builder.add_area(
        "Puff",
        Point(0, 0).buffer(PUFF_RADIUS, quad_segs=CIRCLE_SEGMENTS),
        floor_height=0,
        ceiling_height=CEILING,
        floor_texture="GRASS1",
        wall_texture="STONE2",
        light_level=255,
    )
    builder.add_area(
        "Core",
        Point(0, 0).buffer(CORE_RADIUS, quad_segs=CIRCLE_SEGMENTS),
        floor_height=8,
        ceiling_height=CEILING,
        floor_texture="CEIL1_2",
        wall_texture="MARBLE1",
        light_level=255,
        mode="overwrite",
    )
    builder.connect_adjacent("Puff", "Core")

    tufts = []
    for i, (angle, length, radius, height) in enumerate(
        zip(angles, lengths, radii, heights)
    ):
        name = f"Tuft {i + 1}"
        x = length * math.cos(math.radians(angle))
        y = length * math.sin(math.radians(angle))
        builder.add_area(
            name,
            Point(x, y).buffer(radius, quad_segs=CIRCLE_SEGMENTS // 2),
            floor_height=height,
            ceiling_height=CEILING,
            floor_texture=rng.choice(TUFT_FLOORS),
            wall_texture="STARTAN3",
            light_level=255,
        )
        tufts.append(name)

    # Filaments are added after the puff and tufts with claim_void, so each
    # one is clipped to the gap between them and touches both along an edge.
    inner = PUFF_RADIUS - 48
    for i, (tuft, angle, length, radius) in enumerate(
        zip(tufts, angles, lengths, radii)
    ):
        if i not in high:
            name = f"filament {i + 1}"
            builder.add_area(
                name,
                filament_piece(angle, inner, length, length),
                floor_height=0,
                ceiling_height=CEILING,
                floor_texture="FLOOR7_2",
                wall_texture="BROWN96",
                light_level=220,
            )
            builder.connect_adjacent("Puff", name)
            builder.connect_adjacent(name, tuft)
            continue

        # High tufts: slice the filament into evenly spaced steps that climb
        # from the puff floor to the tuft floor.
        gap_start, gap_end = PUFF_RADIUS, length - radius
        cuts = [
            gap_start + (gap_end - gap_start) * k / NUM_STEPS
            for k in range(NUM_STEPS + 1)
        ]
        cuts[0], cuts[-1] = inner, length
        chain = ["Puff"]
        for k in range(NUM_STEPS):
            name = f"stairs {i + 1}.{k + 1}"
            builder.add_area(
                name,
                filament_piece(angle, cuts[k], cuts[k + 1], length),
                floor_height=round(heights[i] * (k + 1) / (NUM_STEPS + 1)),
                ceiling_height=CEILING,
                floor_texture="STEP1",
                wall_texture="BROWN1",
                lower_texture="STEP1",
                light_level=220,
            )
            chain.append(name)
        chain.append(tuft)
        for a, b in zip(chain, chain[1:]):
            builder.connect_adjacent(a, b)

    for thing_type, angle in (("PLAYER1_START", 0), ("PLAYER2_START", 180)):
        point = builder.get_random_point_in_area("Core")
        if point is not None:
            builder.add_thing(thing_type, point[0], point[1], angle=angle)
    pickup_point = builder.get_random_point_in_area("Core")
    if pickup_point is not None:
        builder.add_thing("SHOTGUN", pickup_point[0], pickup_point[1])

    for tuft in tufts:
        for _ in range(rng.randint(1, 4)):
            point = builder.get_random_point_in_area(tuft)
            if point is None:
                continue
            builder.add_thing(rng.choice(ROSTER), point[0], point[1])
    return builder


# --------------------------------------------------------------- rendering
#
# The figures are a top-down mosaic drawn with Pillow. The map is cut into
# relaxed Voronoi cells, and each cell is painted in its area's color with a
# small random shift, so every area reads as one color family: a golden
# core, a grey puff lit by the core, slate filaments, tan stairs that get
# lighter as they climb, and cream seed tufts. Things are drawn with their
# Doom sprites, read from an IWAD.

BACKGROUND_CENTER = (24, 30, 46)
BACKGROUND_EDGE = (5, 7, 11)
CELL_EDGE = (11, 14, 20)
LABEL_COLOR = (238, 242, 248, 255)
MUTED_TEXT = (150, 160, 178, 255)
PANEL_FILL = (20, 26, 37, 225)
PANEL_EDGE = (58, 67, 86, 255)
CELL_SIZE = 58  # world units between mosaic cell centers
RELAX_STEPS = 2  # Lloyd steps that even out the cells
SUPERSAMPLE = 2  # the mosaic is drawn this many times larger, then shrunk
THING_SPRITES = {
    "ZOMBIEMAN": "POSSA1",
    "SHOTGUN_GUY": "SPOSA1",
    "IMP": "TROOA1",
    "DEMON": "SARGA1",
    "SHOTGUN": "SHOTA0",
    "PLAYER1_START": "PLAYA1",
    "PLAYER2_START": "PLAYA1",
}
LEGEND = [
    ("PLAYER1_START", "Player start"),
    ("SHOTGUN", "Shotgun"),
    ("ZOMBIEMAN", "Zombieman"),
    ("SHOTGUN_GUY", "Shotgun guy"),
    ("IMP", "Imp"),
    ("DEMON", "Demon"),
]
SPRITE_WORLD_SCALE = 2.0  # sprites are drawn this many times life size
LABEL_GAP = 64  # world units between a tuft edge and its label
LABEL_ROOM = 150  # world units kept around the map so labels are not cut off
DOOM_TRANSPARENT_INDEX = 247


def _pil():
    try:
        from PIL import Image, ImageDraw, ImageFilter, ImageFont
    except ImportError as exc:
        raise SystemExit("Rendering needs Pillow: pip install 'doomgen[viz]'") from exc
    return Image, ImageDraw, ImageFilter, ImageFont


class DoomAssets:
    """Thing sprites read from an IWAD, cached by name."""

    def __init__(self, iwad_path: str | Path):
        from omg import WAD

        self.wad = WAD(str(iwad_path))
        self._sprites: dict = {}

    def sprite(self, name: str):
        if name not in self._sprites:
            image = self.wad.sprites[name].to_Image()
            if image.mode == "P":
                # Index 247 is Doom's transparent color; build the alpha
                # channel from it so no palette-colored boxes are left.
                alpha = image.point(
                    lambda idx: 0 if idx == DOOM_TRANSPARENT_INDEX else 255, mode="L"
                )
                image = image.convert("RGBA")
                image.putalpha(alpha)
            self._sprites[name] = image.convert("RGBA")
        return self._sprites[name]


def _parts(geometry) -> list[Polygon]:
    if isinstance(geometry, Polygon):
        return [] if geometry.is_empty else [geometry]
    return [g for g in getattr(geometry, "geoms", ()) if isinstance(g, Polygon)]


class _View:
    """World-to-pixel transform that fits `extent` into `width` pixels."""

    def __init__(self, extent, width: int, margin: int):
        minx, miny, maxx, maxy = extent
        self.scale = (width - 2 * margin) / (maxx - minx)
        self.minx, self.maxy, self.margin = minx, maxy, margin
        self.size = (width, int((maxy - miny) * self.scale) + 2 * margin)

    def __call__(self, x: float, y: float) -> tuple[float, float]:
        return (
            self.margin + (x - self.minx) * self.scale,
            self.margin + (self.maxy - y) * self.scale,
        )

    def ring(self, ring) -> list[tuple[float, float]]:
        return [self(x, y) for x, y in ring.coords]


def _hls(hue: float, lightness: float, saturation: float) -> tuple[int, int, int]:
    red, green, blue = colorsys.hls_to_rgb(
        (hue / 360) % 1.0, min(1.0, max(0.0, lightness)), min(1.0, max(0.0, saturation))
    )
    return round(red * 255), round(green * 255), round(blue * 255)


def _mix(a, b, t: float) -> tuple[int, int, int]:
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def _cell_color(name: str, x: float, y: float, local: float, rng: random.Random):
    """Mosaic color for a cell of area `name` centered at (x, y).

    `local` is the cell's distance from its area's center, as a fraction of
    the area's radius, and shades round areas so they look domed.
    """
    r = math.hypot(x, y)
    if name == "Core":
        # Mixed yellow and orange petals, brightest in the middle.
        return _hls(
            rng.uniform(34, 50), 0.62 - 0.12 * local + rng.uniform(-0.05, 0.05), 0.90
        )
    if name == "Puff":
        grey = _hls(220, 0.52 - 0.06 * local + rng.uniform(-0.04, 0.04), 0.04)
        # Golden light spilling from the core onto the inner puff.
        spill = 0.30 * math.exp(-(r - CORE_RADIUS) / 110)
        return _mix(grey, (226, 170, 72), spill)
    if name.startswith("Tuft"):
        return _hls(
            rng.uniform(40, 52),
            0.92 - 0.09 * local**2 + rng.uniform(-0.03, 0.02),
            0.32,
        )
    if name.startswith("stairs"):
        step = int(name.rsplit(".", 1)[1])
        climb = (step - 1) / max(1, NUM_STEPS - 1)
        return _hls(
            rng.uniform(26, 36), 0.40 + 0.16 * climb + rng.uniform(-0.03, 0.03), 0.30
        )
    # Flat filaments: slate blue, a little lighter toward the tuft.
    t = min(1.0, max(0.0, (r - PUFF_RADIUS) / 1000))
    return _hls(rng.uniform(218, 230), 0.48 + 0.06 * t + rng.uniform(-0.04, 0.04), 0.16)


def _mosaic_cells(regions: dict, seed: int):
    """Relaxed Voronoi cells clipped to every area, as (area_id, polygon)."""
    from shapely import STRtree, voronoi_polygons
    from shapely.geometry import MultiPoint

    rng = random.Random(f"mosaic:{seed}")
    union = unary_union(list(regions.values()))
    minx, miny, maxx, maxy = union.bounds
    row_h = CELL_SIZE * math.sqrt(3) / 2
    zone = union.buffer(CELL_SIZE)
    points = []
    for j in range(int((maxy - miny) / row_h) + 3):
        for i in range(int((maxx - minx) / CELL_SIZE) + 3):
            x = minx - CELL_SIZE + i * CELL_SIZE + (j % 2) * CELL_SIZE / 2
            y = miny - CELL_SIZE + j * row_h
            x += rng.uniform(-0.4, 0.4) * CELL_SIZE
            y += rng.uniform(-0.4, 0.4) * CELL_SIZE
            if zone.contains(Point(x, y)):
                points.append((x, y))

    extent = zone.envelope.buffer(CELL_SIZE)
    for _ in range(RELAX_STEPS):
        cells = voronoi_polygons(MultiPoint(points), extend_to=extent).geoms
        relaxed = []
        for cell in cells:
            clipped = cell.intersection(zone)
            if not clipped.is_empty:
                relaxed.append((clipped.centroid.x, clipped.centroid.y))
        points = relaxed

    ids = list(regions)
    tree = STRtree([regions[a] for a in ids])
    pieces = []
    for cell in voronoi_polygons(MultiPoint(points), extend_to=extent).geoms:
        for idx in tree.query(cell, predicate="intersects"):
            for part in _parts(cell.intersection(regions[ids[idx]])):
                if part.area > 1.0:
                    pieces.append((ids[idx], part))
    return pieces


def _radial_background(size: tuple[int, int]):
    """Dark backdrop that is a little lighter behind the middle of the map."""
    Image, _, _, _ = _pil()
    small = Image.new("RGB", (128, 128))
    pixels = []
    for y in range(128):
        for x in range(128):
            d = min(1.0, math.hypot(x - 63.5, y - 63.5) / 90)
            pixels.append(_mix(BACKGROUND_CENTER, BACKGROUND_EDGE, d**1.3))
    small.putdata(pixels)
    return small.resize(size, Image.Resampling.BICUBIC).convert("RGBA")


def _paste_sprite(canvas, sprite, center: tuple[float, float], scale: float) -> None:
    """Paste a sprite centered on `center`, with a soft dark outline."""
    Image, _, ImageFilter, _ = _pil()
    size = (max(1, round(sprite.width * scale)), max(1, round(sprite.height * scale)))
    resized = sprite.resize(size, Image.Resampling.NEAREST)
    pad = 6
    padded = Image.new("RGBA", (size[0] + 2 * pad, size[1] + 2 * pad))
    padded.alpha_composite(resized, (pad, pad))
    halo_alpha = (
        padded.getchannel("A")
        .filter(ImageFilter.MaxFilter(5))
        .filter(ImageFilter.GaussianBlur(1.5))
    )
    halo = Image.new("RGBA", padded.size, CELL_EDGE + (0,))
    halo.putalpha(halo_alpha.point(lambda a: min(255, round(a * 1.1))))
    halo.alpha_composite(padded)
    x = round(center[0] - halo.width / 2)
    y = round(center[1] - halo.height / 2)
    canvas.alpha_composite(halo, (x, y))


def _font(size: int):
    _, _, _, ImageFont = _pil()
    return ImageFont.load_default(size=size)


def _area_name(builder: ProceduralMapBuilder, area_id: str) -> str:
    area = builder.graph.get_area(area_id)
    return area.name if area is not None else area_id


def _draw_mosaic(
    builder: ProceduralMapBuilder, view: _View, seed: int, backdrop: bool = True
):
    """Background (or transparency) and mosaic, drawn at `view` size."""
    Image, ImageDraw, _, _ = _pil()
    regions = builder.layout.regions()
    if backdrop:
        canvas = _radial_background(view.size)
    else:
        canvas = Image.new("RGBA", view.size, BACKGROUND_EDGE + (0,))
    centers = {
        area_id: (region.centroid, math.sqrt(region.area / math.pi))
        for area_id, region in regions.items()
    }

    rng = random.Random(f"colors:{seed}")
    draw = ImageDraw.Draw(canvas)
    edge = max(1, round(view.size[0] / 1500))
    for area_id, piece in _mosaic_cells(regions, seed):
        center = piece.centroid
        area_center, area_radius = centers[area_id]
        local = min(1.0, center.distance(area_center) / max(area_radius, 1.0))
        name = _area_name(builder, area_id)
        color = _cell_color(name, center.x, center.y, local, rng)
        # Edges are a darker shade of the cell, which reads as grout
        # rather than as a hard black outline.
        draw.polygon(
            view.ring(piece.exterior),
            fill=color,
            outline=_mix(color, CELL_EDGE, 0.55),
            width=edge,
        )

    # A faint light rim around the whole map.
    for polygon in _parts(unary_union(list(regions.values()))):
        draw.line(
            view.ring(polygon.exterior),
            fill=(220, 228, 240, 150),
            width=2 * edge,
            joint="curve",
        )
    return canvas


def render_image(
    builder: ProceduralMapBuilder,
    assets: DoomAssets,
    *,
    width: int = 2000,
    margin: int = 40,
    labels: bool = True,
    legend: bool = True,
    title: str | None = None,
    extent: tuple[float, float, float, float] | None = None,
    backdrop: bool = True,
):
    """Draw the layout as a colored mosaic with Doom sprites; return a PIL image.

    `extent` fixes the world window (to give several maps one scale), and
    `backdrop=False` leaves the background transparent.
    """
    Image, ImageDraw, _, _ = _pil()
    regions = builder.layout.regions()
    if extent is None:
        minx, miny, maxx, maxy = unary_union(list(regions.values())).bounds
        room = LABEL_ROOM if labels else 40
        extent = (minx - room, miny - room, maxx + room, maxy + room)
    seed = getattr(builder, "seed", 0) or 0

    big = _draw_mosaic(
        builder,
        _View(extent, width * SUPERSAMPLE, margin * SUPERSAMPLE),
        seed,
        backdrop=backdrop,
    )
    view = _View(extent, width, margin)
    canvas = big.resize(view.size, Image.Resampling.LANCZOS)

    sprite_scale = max(0.5, SPRITE_WORLD_SCALE * view.scale)
    for thing in sorted(builder.things_to_add, key=lambda t: -t["y"]):
        sprite_name = THING_SPRITES.get(str(thing["type"]))
        if sprite_name is not None:
            _paste_sprite(
                canvas,
                assets.sprite(sprite_name),
                view(thing["x"], thing["y"]),
                sprite_scale,
            )

    draw = ImageDraw.Draw(canvas)
    if labels:
        font = _font(max(12, round(width / 75)))
        for area_id, region in regions.items():
            name = _area_name(builder, area_id)
            if not name.startswith("Tuft"):
                continue
            # Put the badge just beyond the tuft, on the side facing away
            # from the puff, so it never covers the tuft's sprites.
            cx, cy = region.centroid.x, region.centroid.y
            dist = math.hypot(cx, cy) or 1.0
            reach = math.sqrt(region.area / math.pi) + LABEL_GAP
            lx, ly = view(cx + cx / dist * reach, cy + cy / dist * reach)
            text = name.replace("Tuft ", "T")
            left, top, right, bottom = draw.textbbox(
                (lx, ly), text, font=font, anchor="mm"
            )
            pad_x, pad_y = font.size * 0.55, font.size * 0.3
            draw.rounded_rectangle(
                (left - pad_x, top - pad_y, right + pad_x, bottom + pad_y),
                radius=font.size,
                fill=PANEL_FILL,
                outline=PANEL_EDGE,
                width=1,
            )
            draw.text((lx, ly), text, font=font, fill=LABEL_COLOR, anchor="mm")

    if title:
        font = _font(max(14, round(width / 55)))
        draw.text((margin, margin), title, font=font, fill=MUTED_TEXT, anchor="la")
    if legend:
        _draw_legend(canvas, assets, width)
    return canvas


def _draw_legend(canvas, assets: DoomAssets, width: int) -> None:
    Image, ImageDraw, _, _ = _pil()
    font = _font(max(12, round(width / 85)))
    row = max(28, round(width / 36))
    icon_box = row - 6
    text_w = max(round(font.getlength(label)) for _, label in LEGEND)
    pad = row // 3
    box_w = pad * 3 + icon_box + text_w
    box_h = pad * 2 + row * len(LEGEND)
    x0 = canvas.width - box_w - pad
    y0 = canvas.height - box_h - pad
    panel = Image.new("RGBA", canvas.size)
    ImageDraw.Draw(panel).rounded_rectangle(
        (x0, y0, x0 + box_w, y0 + box_h),
        radius=pad,
        fill=PANEL_FILL,
        outline=PANEL_EDGE,
        width=2,
    )
    canvas.alpha_composite(panel)
    draw = ImageDraw.Draw(canvas)
    for k, (thing_type, label) in enumerate(LEGEND):
        cy = y0 + pad + row * k + row / 2
        sprite = assets.sprite(THING_SPRITES[thing_type])
        fit = min(icon_box / sprite.width, icon_box / sprite.height)
        _paste_sprite(canvas, sprite, (x0 + pad + icon_box / 2, cy), fit)
        draw.text(
            (x0 + pad * 2 + icon_box, cy),
            label,
            font=font,
            fill=LABEL_COLOR,
            anchor="lm",
        )


def render_map(
    builder: ProceduralMapBuilder,
    output_path: str | Path,
    iwad: str | Path,
    title: str | None = None,
) -> None:
    """Render one dandelion layout in the README style."""
    image = render_image(builder, DoomAssets(iwad), title=title)
    image.convert("RGB").save(output_path, optimize=True)


def render_seed_strip(builders, output_path: str | Path, iwad: str | Path) -> None:
    """Render the same layout at several seeds, one panel per seed."""
    Image, ImageDraw, _, _ = _pil()
    assets = DoomAssets(iwad)
    # One square world window for every panel, so the seeds share a scale.
    reach = max(
        max(abs(c) for c in unary_union(list(b.layout.regions().values())).bounds)
        for _, b in builders
    )
    reach += 60
    extent = (-reach, -reach, reach, reach)
    panel_w, title_h = 1000, 56
    panels = [
        render_image(
            builder,
            assets,
            width=panel_w,
            margin=0,
            labels=False,
            legend=False,
            extent=extent,
            backdrop=False,
        )
        for _, builder in builders
    ]
    size = (panel_w * len(panels), title_h + panels[0].height)
    strip = _radial_background(size)
    draw = ImageDraw.Draw(strip)
    font = _font(30)
    for k, ((seed, _), panel) in enumerate(zip(builders, panels)):
        strip.alpha_composite(panel, (k * panel_w, title_h))
        draw.text(
            (k * panel_w + panel_w / 2, title_h * 0.75),
            f"seed {seed}",
            font=font,
            fill=MUTED_TEXT,
            anchor="mm",
        )
    strip.convert("RGB").save(output_path, optimize=True)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=OUTPUT_DIR / "dandelion.wad",
        help="WAD output path",
    )
    parser.add_argument("--render", type=Path, help="render a PNG of the layout")
    parser.add_argument("--strip", type=Path, help="render a seed-strip PNG")
    parser.add_argument(
        "--iwad",
        type=Path,
        default=os.environ.get("DOOMGEN_IWAD"),
        help="IWAD with the sprites to draw (default: $DOOMGEN_IWAD)",
    )
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    if (args.render or args.strip) and not (args.iwad and Path(args.iwad).is_file()):
        parser.error(
            "--render and --strip need --iwad (or DOOMGEN_IWAD), e.g. freedoom2.wad"
        )

    builder = build_dandelion(seed=args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    builder.build(str(args.output))
    print(f"wrote {args.output}")

    if args.render:
        args.render.parent.mkdir(parents=True, exist_ok=True)
        render_map(
            builder, args.render, args.iwad, title=f"dandelion  ·  seed {args.seed}"
        )
        print(f"wrote {args.render}")

    if args.strip:
        builders = [(seed, build_dandelion(seed=seed)) for seed in SEEDS]
        for seed, strip_builder in builders:
            wad = OUTPUT_DIR / f"dandelion_seed_{seed}.wad"
            strip_builder.build(str(wad))
            print(f"wrote {wad}")
        args.strip.parent.mkdir(parents=True, exist_ok=True)
        render_seed_strip(builders, args.strip, args.iwad)
        print(f"wrote {args.strip}")


if __name__ == "__main__":
    main()
