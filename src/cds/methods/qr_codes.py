"""QR code set: sheets of standard QR codes. Each code holds one numbered unit as decimal digits.

The data is only in the codes. They stand on a fixed grid, so the decoder cuts each one out
and gives it to the reader alone. A code that cannot be read costs one unit.
The grid helpers are shared with cds.methods.barcodes.
"""

import math
from collections.abc import Callable, Iterator
from pathlib import Path

import numpy as np
import zxingcpp
from numpy.typing import NDArray
from PIL import Image

from cds.ecc import UnitCode
from cds.frame import DecodeError

Gray = NDArray[np.uint8]

PIXEL = 2  # pixels per module: one is left after the 50% resize

VERSION = 6
DIGITS = 322  # capacity of this version in numeric mode at level L
SIDE = 17 + 4 * VERSION
GAP = 4  # modules: the quiet zone of a QR code
COLS, ROWS = 10, 14
CODE = UnitCode(int(DIGITS * math.log2(10)), parity=0.07)


def save_sheets(codes: list[Gray], cols: int, rows: int, gap: tuple[int, int], out: Path) -> None:
    """Write equal-sized module images, row by row, as 1-bit PNG sheets."""
    high, wide = codes[0].shape
    step_y, step_x = high + gap[1], wide + gap[0]
    out.mkdir()
    for number, start in enumerate(range(0, len(codes), cols * rows)):
        page = codes[start : start + cols * rows]
        down = math.ceil(len(page) / cols)
        sheet = np.full((down * step_y - gap[1], cols * step_x - gap[0]), 255, np.uint8)
        for i, code in enumerate(page):
            y, x = i // cols * step_y, i % cols * step_x
            sheet[y : y + high, x : x + wide] = code
        pixels = np.kron(sheet, np.ones((PIXEL, PIXEL), np.uint8))
        # The margin outlasts the 2% crop, and a multiple of 8 keeps the 50% resize aligned.
        pad = [max(16, math.ceil(0.03 * side / 8 + 1) * 8) for side in pixels.shape]
        pixels = np.pad(pixels, [(p, p) for p in pad], constant_values=255)
        image = Image.fromarray(pixels).convert("1", dither=Image.Dither.NONE)
        image.save(out / f"sheet{number:04}.png", optimize=True)


def read_sheets(
    src: Path,
    shape: tuple[int, int],
    cols: int,
    gap: tuple[int, int],
    read: Callable[[NDArray[np.float64], float], int | None],
) -> Iterator[int]:
    """Cut every sheet into its grid and yield the value of each code that reads.

    read gets one code, one value per module, and the level between dark and light.
    """
    high, wide = shape
    step_y, step_x = high + gap[1], wide + gap[0]
    for path in sorted(src.iterdir()):
        image = Image.open(path).convert("L")
        raw = np.asarray(image)
        level = float(np.percentile(raw, 1) + np.percentile(raw, 99)) / 2
        dark = raw < level
        if not dark.any():
            raise DecodeError("blank sheet")
        x0, y0 = int(dark.any(axis=0).argmax()), int(dark.any(axis=1).argmax())
        found: list[int] = []
        for size in (PIXEL, PIXEL / 2):  # full size, or resized to one half
            across = cols * step_x - gap[0]
            down = int((image.height - y0) / size)
            if down < high or x0 + across * size > image.width:
                continue
            box = (x0, y0, x0 + across * size, y0 + down * size)
            modules = np.asarray(
                image.resize((across, down), Image.Resampling.BOX, box=box), np.float64
            )
            for y in range(0, down - high + 1, step_y):
                for x in range(0, across, step_x):
                    cell = modules[y : y + high, x : x + wide]
                    if cell.min() < level:
                        value = read(cell, level)
                        if value is not None:
                            found.append(value)
            if found:
                break
        yield from found


def read_code(picture: Gray, kind: zxingcpp.BarcodeFormat, digits: int) -> int | None:
    """Read one clean code. Only the exact digit count is accepted."""
    for pure in (True, False):
        for result in zxingcpp.read_barcodes(
            picture, formats=zxingcpp.BarcodeFormats(kind), is_pure=pure
        ):
            text = result.text
            if len(text) == digits and text.isascii() and text.isdigit():
                return int(text)
    return None


def draw(text: str, kind: zxingcpp.BarcodeFormat, **options: object) -> Gray:
    """Return the code with one pixel per module and no quiet zone."""
    code = zxingcpp.create_barcode(text, kind, **options)
    return np.array(code.to_image(scale=1, add_quiet_zones=False), np.uint8)


def encode(data: bytes, out: Path) -> None:
    codes = [
        draw(f"{u:0{DIGITS}}", zxingcpp.BarcodeFormat.QRCode, ec_level="L", version=VERSION)
        for u in CODE.encode(data)
    ]
    save_sheets(codes, COLS, ROWS, (GAP, GAP), out)


def _read(cell: NDArray[np.float64], level: float) -> int | None:
    clean = np.where(cell < level, 0, 255).astype(np.uint8)
    picture = np.pad(clean, GAP, constant_values=255).repeat(3, axis=0).repeat(3, axis=1)
    return read_code(picture, zxingcpp.BarcodeFormat.QRCode, DIGITS)


def decode(src: Path) -> bytes:
    return CODE.decode(read_sheets(src, (SIDE, SIDE), COLS, (GAP, GAP), _read))
