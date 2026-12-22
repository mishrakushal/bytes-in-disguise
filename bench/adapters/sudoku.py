"""Unit: one solved grid, 9 rows of 9 digits. Symbol: one digit, changed to another of 1-9.

The parser takes each run of lines that hold only 9-digit words as a row of grids side by side.
There is no rounding step. join() lays the grids out again, four across.
"""

import random
from pathlib import Path

Grid = tuple[str, ...]


def split(src: Path) -> list[Grid]:
    units: list[Grid] = []
    run: list[list[str]] = []
    for line in [*src.read_text().splitlines(), ""]:
        words = line.split()
        if words and all(len(w) == 9 and w.isdigit() for w in words):
            run.append(words)
            continue
        for at in range(0, len(run), 9):
            units += zip(*run[at : at + 9], strict=True)
        run = []
    return units


def join(units: list[Grid], dst: Path, src: Path) -> None:
    lines = ["Solutions", ""]
    for at in range(0, len(units), 4):
        lines += ["  ".join(row) for row in zip(*units[at : at + 4], strict=True)]
        lines.append("")
    dst.write_text("\n".join(lines))


def mutate(unit: Grid, rng: random.Random) -> Grid:
    rows = list(unit)
    r, c = rng.randrange(9), rng.randrange(9)
    digit = rng.choice([d for d in "123456789" if d != rows[r][c]])
    rows[r] = rows[r][:c] + digit + rows[r][c + 1 :]
    return tuple(rows)
