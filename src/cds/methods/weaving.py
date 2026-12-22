"""Weaving draft for a 256-hook hand jacquard: the data is the lift plan, one pick per line.

A pick is 64 hex digits. Each digit lifts some of four neighbouring warp ends (8-4-2-1).
A pick that lifts no end or every end cannot interlace, so it is rejected.
"""

import re
from hashlib import sha256
from pathlib import Path

from cds.ecc import UnitCode

ENDS = 256
CODE = UnitCode(256)
# Public scramble: the three length units are mostly zero bits and would show as long floats.
MASK = int.from_bytes(sha256(b"weaving").digest())
DRAFT = (
    "WEAVING DRAFT, 256 ends, hand jacquard or pick-up\n"
    "Threading: straight draw, end n on hook n (1-256).\n"
    "Tie-up: direct, no treadles.\n"
    "Lift plan, one pick per line, ends 1-256 left to right.\n"
    "Each hex digit is 4 ends; raise those whose bit (8 4 2 1) is set.\n\n"
)


def _value(line: str) -> int:
    if not re.fullmatch(f"[0-9a-f]{{{ENDS // 4}}}", line):
        return -1
    value = int(line, 16)
    return value ^ MASK if 0 < value < (1 << ENDS) - 1 else -1


def encode(data: bytes, out: Path) -> None:
    out.write_text(DRAFT + "".join(f"{u ^ MASK:064x}\n" for u in CODE.encode(data)))


def decode(src: Path) -> bytes:
    return CODE.decode(map(_value, src.read_text(errors="replace").splitlines()))
