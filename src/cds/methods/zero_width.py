"""Zero-width text: ordinary prose with invisible characters after the letters.

Each of the 256 variation selectors is one byte. An invisible separator starts every numbered
unit of 44 bytes. The visible words carry nothing.
"""

import random
import re
from pathlib import Path

from cds.ecc import UnitCode
from cds.methods._words import paragraph

MARK = "\u2063"  # INVISIBLE SEPARATOR
SELECTORS = [chr(c) for c in (*range(0xFE00, 0xFE10), *range(0xE0100, 0xE01F0))]
_VALUE = {c: i for i, c in enumerate(SELECTORS)}
LENGTH = 44
PER_LETTER = 4
CODE = UnitCode(350, parity=0.04)


def encode(data: bytes, out: Path) -> None:
    hidden = "".join(
        MARK + "".join(SELECTORS[b] for b in unit.to_bytes(LENGTH, "big"))
        for unit in CODE.encode(data)
    )
    rng = random.Random(0)  # fixed seed: the cover story is the same for every file
    pieces, at = [], 0
    while at < len(hidden):
        for char in paragraph(rng) + "\n\n":
            pieces.append(char)
            if char.isalpha():
                pieces.append(hidden[at : at + PER_LETTER])
                at += PER_LETTER
    out.write_text("".join(pieces).rstrip() + "\n", encoding="utf-8")


def decode(src: Path) -> bytes:
    text = src.read_text(encoding="utf-8")
    chunks = re.sub(f"[^{MARK}{''.join(SELECTORS)}]", "", text).split(MARK)
    return CODE.decode(
        int.from_bytes(bytes(_VALUE[c] for c in chunk), "big")
        for chunk in chunks
        if len(chunk) == LENGTH
    )
