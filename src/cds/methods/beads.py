"""Bead strings: the data is the order of the bead colours. One string per line, 45 beads.

A letter is one of 26 colours. Uppercase is the opaque bead, lowercase the frosted one.
"""

from pathlib import Path
from string import ascii_letters

from cds.ecc import UnitCode, from_digits, to_digits

BEADS = 45  # 52**45 is a little over 2**255
BASES = [52] * BEADS
CODE = UnitCode(255)
LEGEND = (
    "Thread 45 beads per string. Capital = opaque, small = frosted.\n"
    "A amber B blue C coral D denim E ecru F fern G gold H honey I indigo J jade K khaki "
    "L lime M mauve N navy O ochre P pink Q quartz R red S sage T teal U umber V violet "
    "W white X onyx Y yellow Z zinc\n\n"
)


def _value(line: str) -> int:
    if len(line) != BEADS or not set(line) <= set(ascii_letters):
        return -1
    return from_digits([ascii_letters.index(c) for c in line], BASES)


def encode(data: bytes, out: Path) -> None:
    rows = ("".join(ascii_letters[d] for d in to_digits(u, BASES)) for u in CODE.encode(data))
    out.write_text(LEGEND + "".join(r + "\n" for r in rows))


def decode(src: Path) -> bytes:
    return CODE.decode(map(_value, src.read_text(errors="replace").splitlines()))
