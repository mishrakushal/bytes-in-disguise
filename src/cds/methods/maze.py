"""Maze: a perfect maze built with the binary-tree rule, drawn as SVG.

Every cell outside the top row and left column has one wall, north (the cell opens west) or
west (it opens north). That choice is one bit. One maze row holds one unit and is one <path>:
hN draws N north walls, v1m1-1 draws one west wall.
"""

import re
from pathlib import Path

from cds.ecc import UnitCode

WIDTH = 192  # cells; the left column is forced, so a row holds WIDTH - 1 bits
CODE = UnitCode(WIDTH - 1)
# Fixed, so that rows with repetitive content do not show as stripes.
MASK = int("9e3779b97f4a7c15f39cc0605cedc835" * 2, 16) >> (256 - CODE.bits)
ROW = re.compile(r'<path d="M1 \d+((?:h\d+|v1m1-1)*)"/>')
STEP = re.compile(r"h(\d+)|v1m1-1")


def _row(y: int, value: int) -> str:
    bits = f"{value:0{WIDTH - 1}b}"  # 1: north wall, 0: west wall
    walls = re.sub("1+|0", lambda m: "v1m1-1" if m[0] == "0" else f"h{len(m[0])}", bits)
    return f'<path d="M1 {y}{walls}"/>\n'


def encode(data: bytes, out: Path) -> None:
    units = CODE.encode(data)
    w, h = WIDTH, len(units) + 1
    head = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-1 -1 {w + 2} {h + 2}" '
        f'width="{6 * (w + 2)}" height="{6 * (h + 2)}">\n'
        '<rect x="-1" y="-1" width="100%" height="100%" fill="#fff"/>\n'
        '<g fill="none" stroke="#000" stroke-width=".2" stroke-linecap="square">\n'
        # Border, open at the top left (entrance) and bottom right (exit).
        f'<path d="M0 1V{h}H{w}M0 0H{w}V{h - 1}"/>\n'
    )
    rows = (_row(y, u ^ MASK) for y, u in enumerate(units, 1))
    out.write_text(head + "".join(rows) + "</g>\n</svg>\n")


def _value(path: str) -> int | None:
    bits = ""
    for step in STEP.finditer(path):
        run = int(step[1]) if step[1] else 0
        if run >= WIDTH:
            return None
        bits += "1" * run if step[1] else "0"
    return int(bits, 2) if len(bits) == WIDTH - 1 else None


def decode(src: Path) -> bytes:
    values = (_value(m[1]) for m in ROW.finditer(src.read_text(errors="replace")))
    return CODE.decode(v ^ MASK for v in values if v is not None)
