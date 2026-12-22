"""Bookshelf: a drawing of a bookcase. Every book is 16 bits.

Width (2 bits), height (3), spine colour (4), label colour (3), label position (2) and the
band near the top (2). Each shelf holds one numbered unit of UnitCode in its first BOOKS
books, left to right. Ornaments fill the rest of the shelf and carry nothing.
The decoder finds the frame on the wall for position and scale, and reads the wall and the
back panel to undo a contrast change.
"""

import random
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageDraw

from cds.ecc import UnitCode
from cds.frame import DecodeError

BOOKS = 56  # per shelf
CODE = UnitCode(BOOKS * 16, parity=0.07)
FIELDS = (2, 3, 4, 3, 2, 2)  # bits: width, height, colour, label colour, label place, band

WALL_EDGE = 64
FRAME = 32
CASE = 2000  # outer width of the bookcase
INSIDE = CASE - 2 * FRAME
OPENING, BOARD = 184, 16
PITCH = OPENING + BOARD
MAX_SHELVES = 14
MIN_SHELVES = 4
GAP = 4
THIN, WIDER = 18, 4  # book width and its step
LOW, TALLER = 100, 10  # book height and its step
LABEL_AT, LABEL_STEP, LABEL_HIGH = 30, 10, 18  # pixels above the shelf

COLOURS = np.array(
    [(168, 40, 44), (222, 112, 40), (232, 184, 48), (236, 228, 204), (120, 150, 52),
     (44, 134, 72), (40, 164, 166), (112, 196, 232), (44, 92, 176), (100, 62, 156),
     (200, 80, 158), (244, 160, 166), (148, 96, 52), (164, 164, 170), (88, 104, 122),
     (170, 222, 150)]
)  # fmt: skip
BANDS = np.array([(252, 250, 244), (22, 18, 18), (255, 214, 0)])  # band 0 means no band
WALL = (214, 204, 186)
BACK = (44, 32, 26)
OTHERS = [
    WALL, BACK, (28, 20, 16),  # shadow
    (134, 88, 52), (164, 112, 68), (96, 62, 38),  # wood: face, light, dark
    (196, 188, 170), (66, 128, 84), (150, 76, 52), (84, 120, 150), (200, 170, 100),
]  # fmt: skip
# Palette: each book colour plain, lit and shaded, then bands, then everything else.
PALETTE = [tuple(c) for c in COLOURS]
PALETTE += [tuple((c + (255 - c) * 0.25).astype(int)) for c in COLOURS]
PALETTE += [tuple((c * 0.8).astype(int)) for c in COLOURS]
PALETTE += [tuple(c) for c in BANDS] + OTHERS
BAND0 = 48
INK = {
    name: BAND0 + len(BANDS) + i
    for i, name in enumerate(
        "wall back shadow wood light dark shade_wall leaf pot glaze brass".split()
    )
}

Gray = NDArray[np.float64]


def _book(draw: ImageDraw.ImageDraw, x: int, base: int, fields: list[int]) -> int:
    """Draw one book standing on the row base. Return its width."""
    w, h, colour, label, place, band = fields
    wide, high = THIN + WIDER * w, LOW + TALLER * h
    right, top = x + wide - 1, base - high
    draw.rectangle((x, top, right, base - 1), colour)
    draw.rectangle((x, top, x + 1, base - 1), 16 + colour)
    draw.rectangle((right - 2, top, right, base - 1), 32 + colour)
    if band:
        for y in (top + 8, top + 12):
            draw.rectangle((x, y, right, y + 2), BAND0 + band - 1)
    low = base - LABEL_AT - LABEL_STEP * place
    paint = (colour + 1 + label) % 16
    draw.rectangle((x + 2, low - LABEL_HIGH, right - 2, low - 1), paint)
    draw.rectangle((x + 5, low - 10, right - 5, low - 9), 32 + paint)  # a line of lettering
    return wide


def _ornament(draw: ImageDraw.ImageDraw, x: int, base: int, room: int, rng: random.Random) -> None:
    """Something that is not a book, in the empty end of a shelf."""
    if room < 70:
        return
    mid = x + rng.randint(34, room - 34)
    kind = rng.randrange(4)
    if kind == 0:  # potted plant
        for _ in range(14):
            dx, dy = rng.randint(-24, 16), rng.randint(-100, -50)
            draw.ellipse((mid + dx, base + dy, mid + dx + 12, base + dy + 22), INK["leaf"])
        draw.polygon(
            [(mid - 22, base - 46), (mid + 22, base - 46), (mid + 15, base - 1),
             (mid - 15, base - 1)],
            INK["pot"],
        )  # fmt: skip
    elif kind == 1:  # vase
        draw.ellipse((mid - 28, base - 70, mid + 28, base - 1), INK["glaze"])
        draw.rectangle((mid - 9, base - 100, mid + 9, base - 60), INK["glaze"])
        draw.ellipse((mid - 14, base - 106, mid + 14, base - 96), INK["glaze"])
    elif kind == 2:  # globe
        draw.ellipse((mid - 30, base - 86, mid + 30, base - 26), INK["glaze"])
        draw.ellipse((mid - 16, base - 74, mid + 8, base - 52), INK["leaf"])
        draw.arc((mid - 34, base - 90, mid + 34, base - 22), -60, 110, INK["brass"], 3)
        draw.rectangle((mid - 3, base - 24, mid + 3, base - 6), INK["brass"])
        draw.rectangle((mid - 18, base - 7, mid + 18, base - 1), INK["brass"])
    else:  # books lying flat
        y = base
        for i in range(rng.randint(2, 4)):
            half, thick = rng.randint(24, 33), rng.randint(11, 17)
            draw.rectangle((mid - half, y - thick, mid + half, y - 1), rng.randrange(16))
            draw.rectangle((mid + half - 8, y - thick + 2, mid + half - 5, y - 3), INK["brass"])
            y -= thick + (i == 0)


def _mask(number: int, shelf: int) -> int:
    """Some units share most bytes. A mask per shelf keeps their shelves from looking alike."""
    return random.Random(f"{number}/{shelf}").getrandbits(BOOKS * 16)


def _case(number: int, shelves: list[list[list[int]]]) -> Image.Image:
    height = 2 * FRAME + PITCH * len(shelves)
    size = (CASE + 2 * WALL_EDGE, height + 2 * WALL_EDGE)
    image = Image.new("P", size, INK["wall"])
    image.putpalette(np.array(PALETTE, np.uint8).tobytes())
    draw = ImageDraw.Draw(image)
    rng = random.Random(number)
    left, top = WALL_EDGE, WALL_EDGE
    right, bottom = left + CASE, top + height
    draw.rectangle((left + 12, top + 12, right + 11, bottom + 11), INK["shade_wall"])
    draw.rectangle((left, top, right - 1, bottom - 1), INK["wood"])
    for _ in range(height // 5):  # wood grain
        y = rng.randrange(top + 3, bottom - 3)
        x = rng.choice((left + 3, right - FRAME + 3))
        draw.line((x, y, x + rng.randint(8, FRAME - 8), y), INK["dark"])
    for x in range(left + 40, right - 200, 90):
        for y in (top + rng.randint(6, 24), bottom - rng.randint(6, 24)):
            draw.line((x, y, x + rng.randint(30, 150), y), INK["dark"])
    draw.rectangle((left, top, right - 1, top + 3), INK["light"])
    for i, books in enumerate(shelves):
        high = top + FRAME + i * PITCH
        base = high + OPENING
        x = left + FRAME
        draw.rectangle((x, high, x + INSIDE - 1, base - 1), INK["back"])
        draw.rectangle((x, high, x + INSIDE - 1, high + 6), INK["shadow"])
        draw.rectangle((x, high, x + 5, base - 1), INK["shadow"])
        draw.rectangle((x, base, x + INSIDE - 1, base + 3), INK["light"])
        draw.rectangle((x, base + BOARD - 4, x + INSIDE - 1, base + BOARD - 1), INK["dark"])
        x += 8
        for fields in books:
            x += _book(draw, x, base, fields) + GAP
        _ornament(draw, x + 8, base, left + FRAME + INSIDE - x - 16, rng)
    return image


def _fields(unit: int) -> list[list[int]]:
    books = []
    for i in range(BOOKS):
        value = unit >> 16 * (BOOKS - 1 - i) & 0xFFFF
        book = []
        for bits in reversed(FIELDS):
            book.append(value & ((1 << bits) - 1))
            value >>= bits
        books.append(book[::-1])
    return books


def encode(data: bytes, out: Path) -> None:
    units = CODE.encode(data)
    out.mkdir()
    for number, start in enumerate(range(0, len(units), MAX_SHELVES)):
        page = units[start : start + MAX_SHELVES]
        # A short case repeats units, and the decoder drops the copies.
        page += [units[i % len(units)] for i in range(MIN_SHELVES - len(page))]
        image = _case(number, [_fields(u ^ _mask(number, i)) for i, u in enumerate(page)])
        image.save(out / f"case{number:04}.png", compress_level=9)


def _span(share: Gray) -> tuple[int, int]:
    lines = np.flatnonzero(share > 0.6)
    if not len(lines):
        raise DecodeError("no bookcase found")
    return int(lines[0]), int(lines[-1]) + 1


def _load(path: Path) -> tuple[NDArray[np.uint8], int]:
    """The bookcase at full scale without its contrast change, and the number of shelves."""
    image = Image.open(path).convert("RGB")
    raw = np.asarray(image)
    edge = np.concatenate([raw[:8].reshape(-1, 3), raw[:, :8].reshape(-1, 3)])
    wall = np.median(edge, axis=0)
    solid = np.abs(raw[::2, ::2] - wall.astype(np.float32)).mean(axis=2) > 40
    # The shadow on the wall is close to the wall colour, so it stays outside.
    x0, x1 = _span(solid.mean(axis=0))
    y0, y1 = _span(solid.mean(axis=1))
    x0, x1, y0, y1 = 2 * x0, 2 * x1, 2 * y0, 2 * y1
    scale = 1 if x1 - x0 > 0.75 * CASE else 2
    image = image.crop((x0, y0, x1, y1))
    shelves = round(((y1 - y0) * scale - 2 * FRAME) / PITCH)
    if shelves < 1:
        raise DecodeError("no shelf found")
    size = (CASE, 2 * FRAME + PITCH * shelves)
    case = np.asarray(image.resize(size, Image.Resampling.NEAREST))
    back = np.median(case[FRAME + 8 : FRAME + 13, FRAME + 8 : -FRAME], axis=(0, 1))
    gain = float((wall - back).mean()) / float(np.subtract(WALL, BACK).mean())
    if gain < 0.3:
        raise DecodeError("no contrast")
    offset = float((back - gain * np.array(BACK)).mean())
    table = np.clip(np.rint((np.arange(256) - offset) / gain), 0, 255).astype(np.uint8)
    return table[case], shelves


def _nearest(colour: Gray, choices: NDArray[np.int_]) -> int:
    return int(((choices - colour) ** 2).sum(axis=1).argmin())


def _read_shelf(opening: NDArray[np.uint8], light: NDArray[np.bool_]) -> int | None:
    """Turn the first BOOKS books of one shelf back into a unit."""
    share = light[OPENING - 92 : OPENING - 4].mean(axis=0)
    steps = np.diff((share > 0.5).astype(np.int8), prepend=0, append=0)
    starts, ends = np.flatnonzero(steps == 1), np.flatnonzero(steps == -1)
    if len(starts) < BOOKS:
        return None
    unit = 0
    for x0, x1 in zip(starts[:BOOKS], ends[:BOOKS], strict=True):
        w = round((int(x1 - x0) - THIN) / WIDER)
        inner = slice(x0 + 4, x1 - 4)
        rows = np.flatnonzero(light[8:, inner].mean(axis=1) > 0.5)
        if not 0 <= w < 4 or not len(rows):
            return None
        h = round((OPENING - 8 - int(rows[0]) - LOW) / TALLER)
        if not 0 <= h < 8:
            return None
        top = OPENING - LOW - TALLER * h
        colour = _nearest(np.median(opening[-24:-4, inner], axis=(0, 1)), COLOURS)
        # The label is where the spine stops having its own colour.
        spine = np.median(opening[OPENING - 84 : OPENING - 26, inner], axis=1)
        other = np.flatnonzero(((spine - COLOURS[colour]) ** 2).sum(axis=1) > 900)
        if not len(other):
            return None
        low = OPENING - 84 + int(other[-1]) + 1  # the row below the label
        place = min(3, max(0, round((OPENING - LABEL_AT - low) / LABEL_STEP)))
        bottom = OPENING - LABEL_AT - LABEL_STEP * place
        patch = np.median(opening[bottom - LABEL_HIGH + 1 : bottom - 1, inner], axis=(0, 1))
        label = (_nearest(patch, COLOURS) - colour - 1) % 16
        stripe = np.median(opening[[top + 9, top + 13], inner], axis=(0, 1))
        band = _nearest(stripe, np.vstack([COLOURS[colour], BANDS]))
        if label >= 8:
            return None
        for bits, value in zip(FIELDS, (w, h, colour, label, place, band), strict=True):
            unit = unit << bits | value
    return unit


def decode(src: Path) -> bytes:
    units = []
    for number, path in enumerate(sorted(src.iterdir())):
        case, shelves = _load(path)
        threshold = sum(BACK) + 3 * 16
        for i in range(shelves):
            top = FRAME + i * PITCH
            opening = case[top : top + OPENING, FRAME:-FRAME]
            unit = _read_shelf(opening, opening.sum(axis=2, dtype=np.int16) > threshold)
            if unit is not None:
                units.append(unit ^ _mask(number, i))
    return CODE.decode(units)
