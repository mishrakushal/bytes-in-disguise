"""Crease patterns on a 16 x 16 square grid, one sheet per line: the data is mountain/valley.

Every crease is mountain (bit 1) or valley (bit 0). A line has one group per row of cells,
8 hex digits, two bits per cell: the crease on its right, then the crease below it (paper
edges are 0). All horizontal creases and the top row of vertical creases are free (255 bits).
Each lower vertical crease is forced by Maekawa at the vertex above it: mountains minus
valleys is +2 or -2, so of the four creases an odd number are mountains. All angles are 90
degrees, so Kawasaki holds. This is local flat-foldability only, not a global guarantee.
"""

from hashlib import sha256
from pathlib import Path

from cds.ecc import UnitCode

N = 16  # cells per side
CODE = UnitCode(255)
# Public scramble: the three length units are mostly zero bits and would show as repeated blocks.
MASK = int.from_bytes(sha256(b"origami").digest()) >> (256 - 255)
LEGEND = (
    "CREASE PATTERNS, square paper, 16x16 grid. One sheet per line, rows of cells split by /.\n"
    "Each hex digit is two cells: (right, below) creases, 1 = mountain, 0 = valley or edge.\n\n"
)


def _sheet(value: int) -> str:
    bits = iter(f"{value:0255b}")
    right = [[0] * N for _ in range(N)]
    below = [[0] * N for _ in range(N)]
    for r in range(N - 1):
        for c in range(N):
            below[r][c] = int(next(bits))
    for c in range(N - 1):
        right[0][c] = int(next(bits))
    for r in range(N - 1):
        for c in range(N - 1):
            right[r + 1][c] = 1 ^ right[r][c] ^ below[r][c] ^ below[r][c + 1]
    rows = ("".join(f"{a}{b}" for a, b in zip(right[r], below[r], strict=True)) for r in range(N))
    return "/".join(f"{int(row, 2):08x}" for row in rows)


def _value(line: str) -> int:
    groups = line.split("/")
    if len(groups) != N or any(len(g) != N // 2 for g in groups):
        return -1
    try:
        rows = [f"{int(g, 16):032b}" for g in groups]
    except ValueError:
        return -1
    below = "".join(row[1::2] for row in rows[: N - 1])
    value = int(below + rows[0][0 : 2 * N - 2 : 2], 2)
    # Writing the sheet again checks every vertex and the paper edges.
    return value ^ MASK if _sheet(value) == line else -1


def encode(data: bytes, out: Path) -> None:
    out.write_text(LEGEND + "".join(_sheet(u ^ MASK) + "\n" for u in CODE.encode(data)))


def decode(src: Path) -> bytes:
    return CODE.decode(map(_value, src.read_text(errors="replace").splitlines()))
