"""3D mesh: a Wavefront OBJ terrain with one vertex on each square cell of the ground grid.

A vertex holds 6 bytes: its offset inside the cell in x and in y, and the fine part of its
height, 2 bytes each. The cell gives the byte position. Faces carry nothing. Numbers are printed
with one spare digit, which rounding can remove.
"""

import math
import random
from pathlib import Path

from cds.ecc import protect, recover

PARITY = 0.07
STEPS = 1 << 16  # data values of one coordinate, in steps of 0.00001
CELL = 4 * STEPS  # grid spacing, so that a vertex moves at most a quarter of it


def _cell(i: int) -> tuple[int, int]:
    """Cells fill a square shell by shell, so the position needs no grid width."""
    k = math.isqrt(i)
    t = i - k * k
    return (t, k) if t <= k else (k, t - k - 1)


def _index(col: int, row: int) -> int:
    k = max(col, row)
    return k * k + col if row == k else k * k + k + 1 + row


def _hills(col: int, row: int) -> int:
    """Terrain height in units of STEPS. The decoder never needs it."""
    h = 14 * math.sin(col / 13) * math.cos(row / 17) + 7 * math.sin((col + 2 * row) / 11)
    return round(4 * (h + 3 * math.sin((2 * col - row) / 7)))


def encode(data: bytes, out: Path) -> None:
    coded = protect(data, PARITY)
    side = max(2, math.isqrt(math.ceil(len(coded) / 6) - 1) + 1)
    rng = random.Random(coded[:64])
    coded += rng.randbytes(side * side * 6 - len(coded))

    def number(steps: int) -> str:
        return f"{(steps * 10 + rng.randint(-4, 4)) / 1e6:.6f}"

    lines = ["# terrain\no terrain\n"]
    for i in range(side * side):
        col, row = _cell(i)
        x, height, y = (int.from_bytes(coded[6 * i + j : 6 * i + j + 2], "big") for j in (0, 2, 4))
        h = _hills(col, row) * STEPS + height
        lines.append(f"v {number(col * CELL + x)} {number(h)} {number(row * CELL + y)}\n")
    for row in range(side - 1):
        for col in range(side - 1):
            corners = ((col, row), (col, row + 1), (col + 1, row + 1), (col + 1, row))
            lines.append("f " + " ".join(str(_index(*c) + 1) for c in corners) + "\n")
    out.write_text("".join(lines))


def decode(src: Path) -> bytes:
    vertices = [p[1:4] for line in src.read_text().splitlines() if (p := line.split())[:1] == ["v"]]
    found: dict[int, bytes] = {}
    for vertex in vertices:
        x, height, y = (round(float(v) * 1e5) for v in vertex)
        i = _index(x // CELL, y // CELL)
        if x >= 0 and y >= 0 and i <= 2 * len(vertices) + 16 and max(x % CELL, y % CELL) < STEPS:
            found[i] = b"".join(
                (v % STEPS).to_bytes(2, "big") for v in (x % CELL, height, y % CELL)
            )
    count = max(found, default=-1) + 1
    coded = b"".join(found.get(i, bytes(6)) for i in range(count))
    erased = [6 * i + j for i in range(count) if i not in found for j in range(6)]
    return recover(coded, PARITY, erased)
