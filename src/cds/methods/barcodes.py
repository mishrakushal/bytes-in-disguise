"""Barcode set: sheets of Code 128 barcodes. Each barcode holds one numbered unit as digits.

The data is only in the bars. The barcodes stand on a fixed grid, so the decoder averages the
bars of each one over their height and reads it alone. A lost barcode costs one unit.
"""

import math
from pathlib import Path

import numpy as np
import zxingcpp
from numpy.typing import NDArray

from cds.ecc import UnitCode
from cds.methods.qr_codes import draw, read_code, read_sheets, save_sheets

DIGITS = 80  # even, so that Code 128 uses set C: two digits in 11 modules
WIDE = 11 * (DIGITS // 2) + 35  # plus start, check and stop symbols
HIGH = 12  # modules of bar height
QUIET = 10  # modules beside a Code 128 symbol
GAP = (2 * QUIET, 4)
COLS, ROWS = 3, 60
CODE = UnitCode(int(DIGITS * math.log2(10)), parity=0.07)


def encode(data: bytes, out: Path) -> None:
    bars = [
        np.tile(draw(f"{u:0{DIGITS}}", zxingcpp.BarcodeFormat.Code128)[0], (HIGH, 1))
        for u in CODE.encode(data)
    ]
    save_sheets(bars, COLS, ROWS, GAP, out)


def _read(cell: NDArray[np.float64], level: float) -> int | None:
    line = np.where(cell.mean(axis=0) < level, 0, 255).astype(np.uint8)
    picture = np.tile(np.repeat(np.pad(line, QUIET, constant_values=255), 2), (12, 1))
    return read_code(picture, zxingcpp.BarcodeFormat.Code128, DIGITS)


def decode(src: Path) -> bytes:
    return CODE.decode(read_sheets(src, (HIGH, WIDE), COLS, GAP, _read))
