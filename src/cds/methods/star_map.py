"""Star map: an SVG night sky with one star in each square cell of the sky.

A star holds 6 bytes: where it sits inside its cell (2 for x, 2 for y), its radius (1) and the
low bits of its colour (1). The cell gives the byte position, so order and ids carry nothing.
Numbers are printed with one spare digit, which rounding can remove.
"""

import math
import random
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from cds.ecc import protect, recover

PARITY = 0.07
CELL = 1 << 16  # data steps of 0.01 across one cell
TINTS = [(248, 248, 252)] * 4 + [(168, 192, 252), (200, 216, 252), (248, 232, 184), (248, 192, 144)]


def _cell(i: int) -> tuple[int, int]:
    """Cells fill a square shell by shell, so the position needs no grid width."""
    k = math.isqrt(i)
    t = i - k * k
    return (t, k) if t <= k else (k, t - k - 1)


def _index(col: int, row: int) -> int:
    k = max(col, row)
    return k * k + col if row == k else k * k + k + 1 + row


def encode(data: bytes, out: Path) -> None:
    coded = protect(data, PARITY)
    side = math.isqrt(math.ceil(len(coded) / 6) - 1) + 1
    rng = random.Random(coded[:64])
    coded += rng.randbytes(side * side * 6 - len(coded))

    def number(steps: int) -> str:
        return f"{(steps * 10 + rng.randint(-4, 4)) / 1000:.3f}"

    stars = []
    for i in range(side * side):
        b = coded[6 * i : 6 * i + 6]
        col, row = _cell(i)
        x = number(col * CELL + (b[0] << 8 | b[1]))
        y = number(row * CELL + (b[2] << 8 | b[3]))
        r = number(256 * (3 + int(48 * rng.random() ** 6)) + b[4])  # a few bright stars
        red, green, blue = rng.choice(TINTS)
        red, green, blue = red | b[5] >> 5, green | b[5] >> 2 & 7, blue | b[5] & 3
        stars.append(
            f'<circle cx="{x}" cy="{y}" r="{r}" fill="#{red:02x}{green:02x}{blue:02x}"/>\n'
        )
    size = math.ceil(side * CELL / 100)
    out.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}">\n'
        "<title>Night sky</title>\n"
        f'<rect width="{size}" height="{size}" fill="#060a18"/>\n' + "".join(stars) + "</svg>\n"
    )


def _rgb(fill: str) -> tuple[int, int, int]:
    if fill.startswith("#"):
        red, green, blue = bytes.fromhex(fill[1:])
    else:
        red, green, blue = map(int, re.findall(r"\d+", fill))
    return red, green, blue


def decode(src: Path) -> bytes:
    stars = list(ET.fromstring(src.read_bytes()).iter("{http://www.w3.org/2000/svg}circle"))
    found: dict[int, bytes] = {}
    for star in stars:
        x, y, r = (round(float(star.attrib[a]) * 100) for a in ("cx", "cy", "r"))
        red, green, blue = _rgb(star.attrib["fill"])
        i = _index(x // CELL, y // CELL)
        if x >= 0 and y >= 0 and i <= 2 * len(stars) + 16:
            low = (red & 7) << 5 | (green & 7) << 2 | blue & 3
            found[i] = bytes([x >> 8 & 255, x & 255, y >> 8 & 255, y & 255, r & 255, low])
    count = max(found, default=-1) + 1
    coded = b"".join(found.get(i, bytes(6)) for i in range(count))
    erased = [6 * i + j for i in range(count) if i not in found for j in range(6)]
    return recover(coded, PARITY, erased)
