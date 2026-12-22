"""Unit: one maze row, a <path> line starting "M1 ". Symbol: the wall of one cell, moved from
north (hN) to west (v1m1-1) or back. Parser: regular expressions over the SVG lines.
"""

import random
import re
from pathlib import Path

STEP = re.compile(r"h(\d+)|v1m1-1")


def split(src: Path) -> list[str]:
    return [line for line in src.read_text().splitlines() if line.startswith('<path d="M1 ')]


def join(units: list[str], dst: Path, src: Path) -> None:
    lines = src.read_text().splitlines()
    head = [x for x in lines[: lines.index("</g>")] if not x.startswith('<path d="M1 ')]
    dst.write_text("".join(x + "\n" for x in [*head, *units, "</g>", "</svg>"]))


def mutate(unit: str, rng: random.Random) -> str:
    start = re.match(r'<path d="M1 \d+', unit)
    assert start
    cells = "".join("1" * int(m[1]) if m[1] else "0" for m in STEP.finditer(unit, start.end()))
    at = rng.randrange(len(cells))
    cells = cells[:at] + "10"[int(cells[at])] + cells[at + 1 :]
    walls = re.sub("1+|0", lambda m: "v1m1-1" if m[0] == "0" else f"h{len(m[0])}", cells)
    return f'{start[0]}{walls}"/>'
