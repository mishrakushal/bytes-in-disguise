"""Landscape: flat-colour paintings of lakes and mountains. The data is faint block shading.

The picture is cut into 8x8 blocks. Each block holds 3 bits: the sign of left minus right,
of top minus bottom, and of one diagonal minus the other (the four 4x4 quarters). Each bit
shifts the quarters by +-STEP grey levels, so a quarter moves by STEP or 3 * STEP. Faint
edges move to block borders. Strong edges, such as trees, stay as painted and the error
correction repairs them. A mat with a thin dark line around the painting gives the decoder
its position and scale. Every sheet is another scene.
"""

import math
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageDraw

from cds.ecc import protect, recover
from cds.frame import DecodeError

STEP = 2  # grey levels per bit, added to or taken from each quarter of a block
BLOCK = 8
PARITY = 0.6
FAINT = 14  # grey levels: a block edge of up to twice this contrast is moved
MAX_COLS = 320  # blocks: 2560 pixels
MIN_COLS = 80
LEVELS = np.array([-3, -1, 0, 1, 3])  # shades of one paint, in units of STEP
MAT, LINE = 0, 1  # paint numbers
# Signs of the three patterns in the four quarters (top left, top right, bottom left, right).
PATTERNS = np.array([[1, -1, 1, -1], [1, 1, -1, -1], [1, -1, -1, 1]])

RGB = tuple[float, float, float]
# zenith, horizon, sun, far mountain, near mountain, forest, cloud
MOODS: tuple[tuple[RGB, ...], ...] = (
    ((92, 140, 196), (206, 222, 228), (250, 240, 196), (142, 166, 196), (66, 96, 128),
     (44, 82, 70), (238, 240, 240)),
    ((86, 84, 140), (240, 170, 120), (252, 214, 140), (150, 112, 146), (84, 66, 108),
     (48, 50, 68), (236, 186, 168)),
    ((30, 44, 86), (92, 122, 158), (228, 232, 214), (70, 92, 132), (42, 60, 96),
     (24, 40, 56), (112, 134, 170)),
    ((128, 170, 190), (238, 218, 188), (252, 236, 180), (164, 170, 176), (108, 128, 108),
     (62, 92, 60), (246, 232, 214)),
)  # fmt: skip


def _mix(a: RGB, b: RGB, t: float) -> RGB:
    return tuple(x + (y - x) * t for x, y in zip(a, b, strict=True))  # type: ignore[return-value]


def _ridge(
    rng: np.random.Generator, width: int, base: float, height: float, peaks: int
) -> NDArray[np.float64]:
    """Height of a mountain outline at every pixel column."""
    x = np.arange(width)
    line = np.zeros(width)
    for octave, weight in enumerate((1.0, 0.4, 0.14, 0.05)):
        knots = peaks * 2**octave + 2
        line += weight * np.interp(x, np.linspace(0, width, knots), rng.random(knots))
    line -= line.min()
    return base - height * line / line.max()


def _paint(number: int, width: int, height: int) -> tuple[NDArray[np.uint8], NDArray[np.float64]]:
    """Return the paint number of every pixel and the colour of every paint."""
    rng = np.random.default_rng(1000 + number)
    sky, horizon, sun, far, near, forest, cloud = MOODS[number % len(MOODS)]
    paints: list[RGB] = [(236, 231, 218), (44, 36, 30)]

    def paint(colour: RGB) -> int:
        paints.append(colour)
        return len(paints) - 1

    water = (int(height * float(rng.uniform(0.6, 0.68))) // BLOCK) * BLOCK
    image = Image.new("L", (width, height))
    draw = ImageDraw.Draw(image)
    bands = 12
    for i in range(bands):
        top, bottom = (water * j // bands // BLOCK * BLOCK for j in (i, i + 1))
        draw.rectangle((0, top, width, bottom), fill=paint(_mix(sky, horizon, i / (bands - 1))))

    cx = width * float(rng.uniform(0.15, 0.85))
    cy = water * float(rng.uniform(0.14, 0.3))
    r = height * 0.055
    for grow, share in ((1.9, 0.25), (1.4, 0.5), (1.0, 1.0)):
        halo = _mix(_mix(sky, horizon, cy / water), sun, share)
        draw.ellipse((cx - r * grow, cy - r * grow, cx + r * grow, cy + r * grow), paint(halo))

    shade, bright = paint(_mix(cloud, horizon, 0.45)), paint(cloud)
    for _ in range(int(rng.integers(3, 6))):
        x, at = float(rng.uniform(0, width)), float(rng.uniform(0.08, 0.4)) * water
        size = height * float(rng.uniform(0.03, 0.06))
        puffs = [(float(rng.uniform(-3, 3)), float(rng.uniform(0.5, 1.1))) for _ in range(7)]
        for colour, lift in ((shade, 0.0), (bright, 0.35)):
            for dx, s in puffs:
                px, py, rad = x + dx * size, at - lift * size * s, size * s * (1 - lift / 2)
                box = (px - rad * 1.6, py - rad * 0.7, px + rad * 1.6, py + rad * 0.5)
                draw.ellipse(box, colour)
        base = (int(at + size * 0.3) // BLOCK) * BLOCK
        draw.rounded_rectangle((x - 4.5 * size, base, x + 4.5 * size, base + BLOCK - 1), 4, shade)

    snow = paint(_mix(cloud, far, 0.2))
    layers = ((0.0, 0.42, 4), (0.45, 0.27, 5), (1.0, 0.13, 7))
    for i, (depth, rise, peaks) in enumerate(layers):
        colour = paint(_mix(far, near, depth))
        line = _ridge(rng, width, water - height * 0.015 * (2 - i), height * rise, peaks)
        points = [(x, float(line[x])) for x in range(0, width, 3)] + [(width, float(line[-1]))]
        draw.polygon([(0, water), *points, (width, water)], colour)
        if i == 0:
            cut = float(line.min()) + height * 0.09
            jag = _ridge(rng, width, cut + height * 0.02, height * 0.045, 24)
            for x in range(0, width, 2):
                if line[x] < jag[x]:
                    draw.rectangle((x, float(line[x]), x + 1, float(jag[x])), snow)

    def pine(x: float, foot: float, tall: float, colour: int) -> None:
        half = tall * 0.22
        for tier in range(3):
            top = foot - tall + tier * tall * 0.24
            bottom = top + tall * 0.45
            wide = half * (0.6 + 0.2 * tier)
            draw.polygon([(x, top), (x + wide, bottom), (x - wide, bottom)], colour)
        draw.rectangle((x - tall * 0.02, foot - tall * 0.2, x + tall * 0.02, foot), colour)

    wood = paint(forest)
    shore = _ridge(rng, width, water, height * 0.05, 9)
    bank_line = [(x, float(shore[x])) for x in range(0, width, 4)]
    draw.polygon([(0, water), *bank_line, (width, water)], wood)
    for spot in np.arange(0, width, height * 0.026):
        at = float(spot + rng.uniform(-4, 4))
        foot = float(shore[min(width - 1, max(0, int(at)))]) + 4
        pine(at, foot, height * float(rng.uniform(0.03, 0.065)), wood)

    above = np.array(image)
    deep = _mix(sky, (10, 30, 50), 0.45)
    mirrored = {int(p): paint(_mix(paints[p], deep, 0.35)) for p in np.unique(above[:water])}
    table = np.zeros(256, np.uint8)
    table[list(mirrored)] = list(mirrored.values())
    rows = np.clip(2 * water - 1 - np.arange(water, height), 0, water - 1)
    below = above[rows]
    # Slow waves shift whole rows of the reflection sideways.
    sway = np.rint(3 * np.sin(np.arange(len(below)) / 5.0) * np.linspace(0.3, 2, len(below)))
    for i, shift in enumerate(sway.astype(int)):
        below[i] = np.roll(below[i], shift)
    above[water:] = table[below]
    image = Image.fromarray(above)
    draw = ImageDraw.Draw(image)

    glint = paint(_mix(horizon, sun, 0.4))
    for _ in range(int(width * height / 30000)):
        y = (int(rng.uniform(water, height * 0.95)) // BLOCK) * BLOCK
        near_sun = rng.random() < 0.4
        x = float(rng.normal(cx, r) if near_sun else rng.uniform(0, width))
        long = float(rng.uniform(1, 4)) * BLOCK * (1 + 2 * (y - water) / height)
        left, right = (round(v / BLOCK) * BLOCK for v in (x - long, x + long))
        draw.rectangle((left, y + 3, max(left, right - 1), y + 4), glint)

    bank = paint(_mix(forest, (12, 14, 16), 0.45))
    for side in (0, 1):
        reach = width * float(rng.uniform(0.18, 0.34))
        edge = 0 if side == 0 else width
        sign = 1 if side == 0 else -1
        ground = height * float(rng.uniform(0.84, 0.9))
        draw.polygon(
            [(edge, ground), (edge + sign * reach * 0.6, ground + height * 0.05),
             (edge + sign * reach, height), (edge, height)],
            bank,
        )  # fmt: skip
        for i in range(int(rng.integers(3, 6))):
            at = edge + sign * reach * (0.04 + 0.14 * i)
            tall = height * float(rng.uniform(0.18, 0.34)) * (1 - 0.1 * i)
            pine(at, ground + height * 0.05 + i * height * 0.012, tall, bank)

    return np.array(image), np.array(paints)


def _haar(gray: NDArray[np.float64], size: int) -> NDArray[np.float64]:
    """The three pattern strengths of every block, in grey levels: (rows, cols, 3)."""
    half = size // 2
    high, wide = gray.shape[0] // half, gray.shape[1] // half
    quarters = gray[: high * half, : wide * half].reshape(high, half, wide, half).mean(axis=(1, 3))
    four = quarters.reshape(high // 2, 2, wide // 2, 2).transpose(0, 2, 1, 3)
    strengths: NDArray[np.float64] = four.reshape(high // 2, wide // 2, 4) @ PATTERNS.T / 4
    return strengths


def _sheet(number: int, bits: NDArray[np.uint8], cols: int, rows: int) -> Image.Image:
    width, height = cols * BLOCK, rows * BLOCK
    index, paints = _paint(number, width, height)
    tone = paints.mean(axis=1)
    cover = np.abs(_haar(tone[index], BLOCK)).max(axis=2)
    # A faint edge moves to the block border, where it cannot disturb the data. No one sees it.
    # Only blocks with little contrast move: trees and water glints keep their shape.
    low = np.ptp(tone[index].reshape(rows, BLOCK, cols, BLOCK), axis=(1, 3)) <= 2 * FAINT
    soft = ((cover > 0) & (cover <= FAINT) & low).repeat(BLOCK, axis=0).repeat(BLOCK, axis=1)
    middle = index[BLOCK // 2 :: BLOCK, BLOCK // 2 :: BLOCK]
    index = np.where(soft, middle.repeat(BLOCK, axis=0).repeat(BLOCK, axis=1), index)
    cover = np.abs(_haar(tone[index], BLOCK)).max(axis=2)
    signs = 1 - 2 * bits.reshape(rows, cols, 3).astype(int)
    quarters = signs @ PATTERNS  # -3, -1, 1 or 3
    quarters[cover > 0] = 0  # a strong painted edge stays as it is
    shade = quarters.reshape(rows, cols, 2, 2).transpose(0, 2, 1, 3).reshape(2 * rows, 2 * cols)
    shade = np.searchsorted(LEVELS, shade).repeat(BLOCK // 2, axis=0).repeat(BLOCK // 2, axis=1)
    mat = math.ceil((0.03 * width + 2 * BLOCK) / BLOCK) * BLOCK  # the line outlasts a 2% crop
    full = np.full((height + 2 * mat, width + 2 * mat), MAT * len(LEVELS) + 2, np.uint8)
    ink = LINE * len(LEVELS) + 2
    full[mat - 2 * BLOCK : 2 * BLOCK - mat, mat - 2 * BLOCK : 2 * BLOCK - mat] = ink
    full[mat - BLOCK : BLOCK - mat, mat - BLOCK : BLOCK - mat] = MAT * len(LEVELS) + 2
    full[mat:-mat, mat:-mat] = index * len(LEVELS) + shade
    palette = np.clip(np.rint(paints[:, None] + STEP * LEVELS[:, None]), 0, 255)
    image = Image.fromarray(full).convert("P")
    image.putpalette(palette.astype(np.uint8).tobytes())
    return image


def _shape(bits: int) -> tuple[int, int]:
    """Columns and rows of blocks, about 3 to 2, that hold this many bits."""
    cols = math.ceil(math.sqrt(bits / 3 * 1.5) / 8) * 8
    cols = min(MAX_COLS, max(MIN_COLS, cols))
    rows = min(MAX_COLS * 2 // 3, max(cols * 2 // 3, math.ceil(bits / 3 / cols)))
    return cols, rows


def encode(data: bytes, out: Path) -> None:
    bits = np.unpackbits(np.frombuffer(protect(data, PARITY), np.uint8))
    out.mkdir()
    at = number = 0
    while at < len(bits):
        cols, rows = _shape(len(bits) - at)
        room = cols * rows * 3
        page = np.random.default_rng(number).integers(0, 2, room, np.uint8)
        page[: len(bits[at : at + room])] = bits[at : at + room]
        _sheet(number, page, cols, rows).save(out / f"scene{number:04}.png", compress_level=9)
        at += room
        number += 1


def _read(path: Path) -> tuple[NDArray[np.uint8], NDArray[np.bool_]]:
    """All bits of one sheet, and which of them look unreliable."""
    gray = np.asarray(Image.open(path).convert("RGB"), np.float64).mean(axis=2)
    high, wide = gray.shape
    across = gray[high // 4 : 3 * high // 4].mean(axis=0)
    down = gray[:, wide // 4 : 3 * wide // 4].mean(axis=1)
    level = (float(np.median(gray[2])) + float(np.percentile(gray, 0.2))) / 2
    # From each side inward: the first row or column of the dark line.
    ends = []
    for profile in (across, across[::-1], down, down[::-1]):
        dark = np.flatnonzero(profile < level)
        if not len(dark):
            raise DecodeError("no line around the painting")
        ends.append(int(dark[0]))
    left, right, top, bottom = ends[0], wide - ends[1], ends[2], high - ends[3]
    light = np.flatnonzero(down[top:] > level)
    if not len(light):
        raise DecodeError("no painting inside the line")
    size = BLOCK if light[0] > BLOCK * 3 // 4 else BLOCK // 2
    cols = round((right - left) / size) - 4
    rows = round((bottom - top) / size) - 4
    if cols < 8 or rows < 8:
        raise DecodeError("painting is too small")
    x, y = left + 2 * size, top + 2 * size
    values = _haar(gray[y : y + rows * size, x : x + cols * size], size).ravel()
    strength = np.abs(values)
    typical = float(np.median(strength))
    return (values < 0).astype(np.uint8), (strength > 2.6 * typical) | (strength < 0.15 * typical)


def decode(src: Path) -> bytes:
    pages = [_read(path) for path in sorted(src.iterdir())]
    bits = np.concatenate([p[0] for p in pages])
    doubt = np.concatenate([p[1] for p in pages])
    whole = len(bits) // 8 * 8
    erased = np.flatnonzero(doubt[:whole].reshape(-1, 8).any(axis=1))
    coded = np.packbits(bits[:whole]).tobytes()
    try:
        return recover(coded, PARITY, erased.tolist())
    except DecodeError:
        return recover(coded, PARITY)  # the marks can be wrong on a damaged picture
