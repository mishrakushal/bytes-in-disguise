"""Emoji: each emoji after a check mark is 10 bits. One line holds one numbered unit of 35."""

import hashlib
from pathlib import Path

from cds.ecc import UnitCode, to_digits

MARK = "\u2705"  # starts every unit and is not in the alphabet
# Single code points with default emoji presentation that NFKC and lower() leave alone.
# No regional indicators, skin tones or anything newer than the fonts in common use.
_RANGES = """231a-231b 23e9-23ec 23f0 23f3 25fd-25fe 2614-2615 2648-2653 267f 2693 26a1 26aa-26ab
26bd-26be 26c4-26c5 26ce 26d4 26ea 26f2-26f3 26f5 26fa 26fd 270a-270b 2728 274c 274e 2753-2755
2757 2795-2797 27b0 27bf 2b1b-2b1c 2b50 2b55 1f004 1f0cf 1f18e 1f191-1f19a 1f300-1f320 1f32d-1f335
1f337-1f37c 1f37e-1f393 1f3a0-1f3ca 1f3cf-1f3d3 1f3e0-1f3f0 1f3f4 1f3f8-1f3fa 1f400-1f43e 1f440
1f442-1f4fc 1f4ff-1f53d 1f54b-1f54e 1f550-1f567 1f57a 1f596 1f5a4 1f5fb-1f64f 1f680-1f6c5
1f6cc 1f6d0-1f6d2 1f6d5-1f6d7 1f6eb-1f6ec 1f6f4-1f6fc 1f7e0-1f7eb 1f90c-1f93a 1f93c-1f945
1f947-1f9ff 1fa70-1fa74"""
ALPHABET = [
    chr(c)
    for low, _, high in (r.partition("-") for r in _RANGES.split())
    for c in range(int(low, 16), int(high or low, 16) + 1)
][:1024]
_VALUE = {c: i for i, c in enumerate(ALPHABET)}
LENGTH = 35
CODE = UnitCode(10 * LENGTH, parity=0.04)
# The length units are mostly zero bits. The mask keeps them from showing as runs within a unit.
MASK = int.from_bytes(hashlib.shake_256(b"cds/emoji").digest(44), "big") >> 2


def encode(data: bytes, out: Path) -> None:
    lines = (
        MARK + "".join(ALPHABET[d] for d in to_digits(unit ^ MASK, [1024] * LENGTH)) + "\n"
        for unit in CODE.encode(data)
    )
    out.write_text("".join(lines), encoding="utf-8")


def decode(src: Path) -> bytes:
    chunks = "".join(src.read_text(encoding="utf-8").split()).split(MARK)
    return CODE.decode(
        sum(_VALUE[c] << 10 * i for i, c in enumerate(chunk)) ^ MASK
        for chunk in chunks
        if len(chunk) == LENGTH and all(c in _VALUE for c in chunk)
    )
