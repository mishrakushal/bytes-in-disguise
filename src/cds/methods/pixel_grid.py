"""Pixel grid: one black or white cell per bit, inside a frame with a timing row."""

import math
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from PIL import Image

from cds.ecc import protect, recover
from cds.frame import DecodeError

CELL = 4  # pixels
BORDER = 2  # cells of black frame


def encode(data: bytes, out: Path) -> None:
    bits = np.unpackbits(np.frombuffer(protect(data), np.uint8))
    side = max(24, math.ceil(math.sqrt(len(bits))) + 1)
    side += side % 2
    rows = math.ceil(len(bits) / side) + 1
    cells = np.zeros(rows * side, np.uint8)
    cells[:side:2] = 1  # timing row: one white cell in two
    cells[side : side + len(bits)] = bits
    grid = np.pad(cells.reshape(rows, side), BORDER)
    grid = np.pad(grid, math.ceil(0.03 * max(grid.shape)) + 2, constant_values=1)
    pixels = np.kron(grid, np.ones((CELL, CELL), np.uint8)) * 255
    out.mkdir()
    Image.fromarray(pixels.astype(np.uint8)).convert("1").save(out / "grid.png", optimize=True)


def _span(dark: NDArray[np.float64]) -> tuple[int, int]:
    lines = np.flatnonzero(dark > 0.8)
    if len(lines) < 2:
        raise DecodeError("no frame found")
    return int(lines[0]), int(lines[-1]) + 1


def decode(src: Path) -> bytes:
    image = Image.open(next(iter(sorted(src.iterdir())))).convert("L")
    raw = np.asarray(image, np.float64)
    level = (np.percentile(raw, 1) + np.percentile(raw, 99)) / 2
    dark = raw < level
    # The frame lines are dark over the whole grid; measure them against the grid width.
    inside_x = np.flatnonzero(dark.mean(axis=0) > 0.2)
    inside_y = np.flatnonzero(dark.mean(axis=1) > 0.2)
    if not len(inside_x) or not len(inside_y):
        raise DecodeError("no frame found")
    box = dark[inside_y[0] : inside_y[-1] + 1, inside_x[0] : inside_x[-1] + 1]
    y0, y1 = _span(box.mean(axis=1))
    x0, x1 = _span(box.mean(axis=0))
    x0, x1, y0, y1 = x0 + inside_x[0], x1 + inside_x[0], y0 + inside_y[0], y1 + inside_y[0]
    # Find the cell size at which the timing row alternates.
    best = (0.0, 0, 0)
    for size in (CELL, CELL / 2):
        across, down = round((x1 - x0) / size), round((y1 - y0) / size)
        if across < 2 * BORDER + 2 or down < 2 * BORDER + 2:
            continue
        cells = _cells(image, (x0, y0, x1, y1), across, down)
        timing = cells[0]
        contrast = float(np.mean(timing[::2]) - np.mean(timing[1::2]))
        best = max(best, (contrast, across, down))
    if best[0] < 40:
        raise DecodeError("no timing row found")
    cells = _cells(image, (x0, y0, x1, y1), best[1], best[2])
    return recover(np.packbits(cells[1:].ravel() > level).tobytes())


def _cells(
    image: Image.Image, box: tuple[int, int, int, int], across: int, down: int
) -> NDArray[np.float64]:
    small = image.resize((across, down), Image.Resampling.BOX, box=box)
    return np.asarray(small, np.float64)[BORDER:-BORDER, BORDER:-BORDER]
