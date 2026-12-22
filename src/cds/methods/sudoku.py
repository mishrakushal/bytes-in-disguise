"""Sudoku book: which valid 9x9 grid is printed holds 71 bits (there are about 2^72.5 grids).

A box is fixed by the digit sets of its 3 rows and of its 3 columns, each an ordered split of
1..9 into three triples (1680 of them). A grid number is, from the lowest digit: the top band
(9! * 2612736 choices), the column sets of two boxes of the middle band (56 * 56), and the
rank among all ways to finish the middle and bottom bands, counted exactly.

Every number below 2**71 has a grid: for every top band and each of the 56 * 56 choices there
are at least 1370304 ways to finish (checked over all 131 symmetry classes), 794137 are needed.
"""

from itertools import permutations
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from cds.ecc import UnitCode

Grid = list[str]  # 9 rows of 9 digits
Ints = NDArray[np.int64]

BITS = 71
CODE = UnitCode(BITS, index_bits=15)
ACROSS, DOWN = 4, 6  # grids per line and lines of grids per page

_triples = [m for m in range(512) if m.bit_count() == 3]
SPLITS = [(a, b, 511 ^ a ^ b) for a in _triples for b in _triples if not a & b]
N = len(SPLITS)  # 1680
ID = {s: i for i, s in enumerate(SPLITS)}
_P = np.array(SPLITS)
# THIRD[a, b]: the split that completes a and b group by group, or N if a and b overlap.
THIRD: Ints = np.full((N, N), N)
for _a in range(N):
    for _b in np.flatnonzero(~(_P[_a] & _P).any(axis=1)):
        _x, _y, _z = (511 ^ (_P[_a] | _P[_b])).tolist()
        THIRD[_a, _b] = ID[_x, _y, _z]
NEXT: Ints = np.array([np.flatnonzero(row < N) for row in THIRD])  # (1680, 56)
# FITS[r, c]: a box can have row split r and column split c (each cell is one digit).
_ones = np.array([m.bit_count() == 1 for m in range(512)])
FITS: Ints = np.zeros((N + 1, N), np.int64)
FITS[:N] = _ones[_P[:, None, :, None] & _P[None, :, None, :]].all(axis=(2, 3))
ARR: Ints = np.array([np.flatnonzero(FITS[:N, c]) for c in range(N)])  # (1680, 216)
# A band has each of its 6 row orders once if the first box keeps only sorted rows.
REPS: Ints = np.array([[r for r in row if sorted(SPLITS[r]) == list(SPLITS[r])] for row in ARR])
ORDERS = list(permutations(range(3)))
TOP = 1680 * 56 * 216**3  # number of top bands, 9! * 2612736


def _split_id(masks: list[int]) -> int:
    return ID[masks[0], masks[1], masks[2]]


def _pairs(c1: int | Ints, c2: int | Ints) -> Ints:
    """Row split of box 3 for every choice of rows in boxes 1 (sorted) and 2 of a band."""
    table: Ints = THIRD[REPS[c1][:, None], ARR[c2][None]]
    return table


def _weights(cols: list[int], a: int, b: int) -> tuple[Ints, Ints]:
    """Ways to fill the middle and bottom bands, for each of the 56 columns of the last box."""
    t1, t2, t3 = cols
    mid = np.bincount(_pairs(a, b).ravel(), minlength=N + 1)
    low = np.bincount(_pairs(THIRD[t1, a], THIRD[t2, b]).ravel(), minlength=N + 1)
    return 6 * (mid @ FITS[:, NEXT[t3]]), 6 * (low @ FITS[:, THIRD[t3, NEXT[t3]]])


def _band(rank: int, c: tuple[int, int, int]) -> list[int]:
    """Row splits of the three boxes of a band with column splits c, by rank."""
    rank, order = divmod(rank, 6)
    table = _pairs(c[0], c[1])
    i, j = divmod(int(np.flatnonzero(FITS[table, c[2]])[rank]), 216)
    rows = [int(REPS[c[0]][i]), int(ARR[c[1]][j]), int(table[i, j])]
    return [_split_id([SPLITS[r][k] for k in ORDERS[order]]) for r in rows]


def _band_rank(rows: list[int], c: tuple[int, int, int]) -> int:
    first = SPLITS[rows[0]]
    order = tuple(sorted(first).index(m) for m in first)
    back = [order.index(k) for k in range(3)]
    r1, r2, _ = (_split_id([SPLITS[r][k] for k in back]) for r in rows)
    flat = int(np.searchsorted(REPS[c[0]], r1)) * 216 + int(np.searchsorted(ARR[c[1]], r2))
    valid = np.flatnonzero(FITS[_pairs(c[0], c[1]), c[2]])
    return int(np.searchsorted(valid, flat)) * 6 + ORDERS.index((order[0], order[1], order[2]))


def to_grid(value: int) -> Grid:
    """The grid with this number, for 0 <= value < 2**BITS."""
    value, top = divmod(value, TOP)
    value, ij = divmod(value, 56 * 56)
    top, r1 = divmod(top, 1680)
    top, pick = divmod(top, 56)
    r2 = int(NEXT[r1, pick])
    rows = [[r1, r2, int(THIRD[r1, r2])]]
    cols: list[list[int]] = [[]]
    for r in rows[0]:
        top, pick = divmod(top, 216)
        cols[0].append(int(ARR[r, pick]))  # FITS is symmetric, so ARR works both ways
    t1, t2, t3 = cols[0]
    a, b = int(NEXT[t1, ij % 56]), int(NEXT[t2, ij // 56])
    mid, low = _weights(cols[0], a, b)
    total = np.cumsum(mid * low)
    k = int(np.searchsorted(total, value, side="right"))
    value -= int(total[k - 1]) if k else 0
    c = int(NEXT[t3, k])
    low_rank, mid_rank = divmod(value, int(mid[k]))
    cols.append([a, b, c])
    cols.append([int(THIRD[t, m]) for t, m in zip(cols[0], cols[1], strict=True)])
    rows.append(_band(mid_rank, (a, b, c)))
    rows.append(_band(low_rank, tuple(cols[2])))  # type: ignore[arg-type]
    grid = []
    for band in range(3):
        for line in range(3):
            cells = (
                SPLITS[rows[band][box]][line] & SPLITS[cols[band][box]][col]
                for box in range(3)
                for col in range(3)
            )
            grid.append("".join(str(m.bit_length()) for m in cells))
    return grid


def is_valid(grid: Grid) -> bool:
    if len(grid) != 9 or any(len(row) != 9 for row in grid):
        return False
    boxes = [
        "".join(grid[r + i][c : c + 3] for i in range(3)) for r in (0, 3, 6) for c in (0, 3, 6)
    ]
    columns = ["".join(col) for col in zip(*grid, strict=True)]
    return all(sorted(group) == list("123456789") for group in [*grid, *columns, *boxes])


def from_grid(grid: Grid) -> int:
    """Undo to_grid() for a valid grid. A grid outside its range gives 2**BITS or more."""
    bit = [[1 << int(d) - 1 for d in row] for row in grid]
    rows, cols = [], []
    for r in (0, 3, 6):
        boxes = [[bit[r + i][c : c + 3] for i in range(3)] for c in (0, 3, 6)]
        rows.append([_split_id([sum(line) for line in box]) for box in boxes])
        cols.append([_split_id([sum(col) for col in zip(*box, strict=True)]) for box in boxes])
    (r1, r2, _), (t1, t2, t3) = rows[0], cols[0]
    a, b, c = cols[1]
    i, j = NEXT[t1].tolist().index(a), NEXT[t2].tolist().index(b)
    k = NEXT[t3].tolist().index(c)
    mid, low = _weights(cols[0], a, b)
    value = _band_rank(rows[1], (a, b, c)) + int(mid[k]) * _band_rank(rows[2], tuple(cols[2]))  # type: ignore[arg-type]
    value += int((mid[:k] * low[:k]).sum())
    top = 0
    for box in (2, 1, 0):
        top = top * 216 + int(np.searchsorted(ARR[rows[0][box]], cols[0][box]))
    top = (top * 56 + NEXT[r1].tolist().index(r2)) * 1680 + r1
    return int((value * 56 * 56 + i + 56 * j) * TOP + top)


def encode(data: bytes, out: Path) -> None:
    grids = [to_grid(u) for u in CODE.encode(data)]
    lines = []
    for start in range(0, len(grids), ACROSS):
        if start % (ACROSS * DOWN) == 0:
            lines += [f"Solutions, page {start // (ACROSS * DOWN) + 1}", ""]
        row = grids[start : start + ACROSS]
        lines.append("".join(f"No. {start + n + 1}".ljust(11) for n in range(len(row))).rstrip())
        lines += ["  ".join(parts) for parts in zip(*row, strict=True)]
        lines.append("")
    out.write_text("\n".join(lines))


def _grids(text: str) -> list[Grid]:
    """Grids of the text: runs of lines that hold only 9-digit words, 9 lines per grid."""
    found: list[Grid] = []
    run: list[list[str]] = []
    for line in [*text.splitlines(), ""]:
        words = line.split()
        digits = words and all(len(w) == 9 and set(w) <= set("123456789") for w in words)
        if digits and (not run or len(words) == len(run[0])):
            run.append(words)
            continue
        for at in range(0, len(run) - 8, 9):
            found += [list(g) for g in zip(*run[at : at + 9], strict=True)]
        run = [words] if digits else []
    return found


def decode(src: Path) -> bytes:
    return CODE.decode(from_grid(g) for g in _grids(src.read_text()) if is_valid(g))
