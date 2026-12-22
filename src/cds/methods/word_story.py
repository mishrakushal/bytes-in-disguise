"""Word story: the words chosen for each sentence are the data.

A paragraph is one numbered unit: five kinds of sentence in a fixed order, which also shows the
decoder where a unit starts. The words and the phrasing of each sentence are mixed-radix digits.
"""

import math
from pathlib import Path

from cds.ecc import UnitCode, from_digits, to_digits
from cds.methods._words import BASES, KINDS, read, write

_ALL = [base for bases in BASES for base in bases]
CODE = UnitCode(math.prod(_ALL).bit_length() - 1, parity=0.04)


def encode(data: bytes, out: Path) -> None:
    text = "".join(write(to_digits(unit, _ALL)) + "\n\n" for unit in CODE.encode(data))
    out.write_text(text.rstrip() + "\n", encoding="utf-8")


def decode(src: Path) -> bytes:
    # Words are never longer than a line, so re-wrapping only changes the space between them.
    text = " ".join(src.read_text(encoding="utf-8").lower().split())
    found = [read(sentence.strip()) for sentence in text.split(".")]
    units = []
    for at in range(len(found) - KINDS + 1):
        run = [f for f in found[at : at + KINDS] if f is not None]
        if [kind for kind, _ in run] == list(range(KINDS)):
            units.append(from_digits([d for _, digits in run for d in digits], _ALL))
    return CODE.decode(units)
