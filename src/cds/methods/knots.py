"""Knotted cords, like a quipu: colour, twist and 33 knots per cord, one cord per line.

A knot is two characters. The letter a-i is the gap before it (1-9 half centimetres);
a capital letter means the knot is tied Z-wise, a small one S-wise. The second character is
the knot: S single, E figure-eight, 2-9 a long knot with that many turns.
"""

from pathlib import Path

from cds.ecc import UnitCode, from_digits, to_digits

KNOTS = 33
COLOURS = "WBRNGYOPKTLMCVDU"
TWISTS = "SZ"
GAPS = "abcdefghiABCDEFGHI"
TYPES = "SE23456789"
BASES = [len(COLOURS), len(TWISTS)] + [len(GAPS), len(TYPES)] * KNOTS
ALPHABETS = [COLOURS, TWISTS] + [GAPS, TYPES] * KNOTS
CODE = UnitCode(252)
LEGEND = (
    "CORDS: colour, ply twist, space, knots from the top. Knot: gap a-i = 1-9 half cm "
    "(capital: tie Z, small: tie S), then S single, E figure-eight, 2-9 long knot turns.\n"
    "Colours: W white B brown R red N navy G green Y yellow O ochre P pink K black T tan "
    "L lilac M maroon C cream V violet D grey U rust\n\n"
)


def _cord(value: int) -> str:
    chars = [a[d] for a, d in zip(ALPHABETS, to_digits(value, BASES), strict=True)]
    return "".join(chars[:2]) + " " + "".join(chars[2:])


def _value(line: str) -> int:
    chars = line[:2] + line[3:]
    if len(chars) != len(BASES) or line[2] != " ":
        return -1
    if any(c not in a for c, a in zip(chars, ALPHABETS, strict=True)):
        return -1
    return from_digits([a.index(c) for c, a in zip(chars, ALPHABETS, strict=True)], BASES)


def encode(data: bytes, out: Path) -> None:
    out.write_text(LEGEND + "".join(_cord(u) + "\n" for u in CODE.encode(data)))


def decode(src: Path) -> bytes:
    return CODE.decode(map(_value, src.read_text(errors="replace").splitlines()))
