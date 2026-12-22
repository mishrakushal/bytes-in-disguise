"""Unit: one string of beads, one line. Symbol: one bead, changed to another of the 52 beads.

Parser: lines after the first blank line. The legend above it is not a unit and is kept.
split and join are shared by the other physical methods with the same file shape.
"""

import random
from pathlib import Path
from string import ascii_letters

__all__ = ["join", "mutate", "split"]


def split(src: Path) -> list[str]:
    return src.read_text().split("\n\n", 1)[1].splitlines()


def join(units: list[str], dst: Path, src: Path) -> None:
    head = src.read_text().split("\n\n", 1)[0]
    dst.write_text(head + "\n\n" + "".join(u + "\n" for u in units))


def change_char(unit: str, at: int, symbols: str, rng: random.Random) -> str:
    """Replace the character at one position with another of the symbols."""
    new = rng.choice([s for s in symbols if s != unit[at]])
    return unit[:at] + new + unit[at + 1 :]


def mutate(unit: str, rng: random.Random) -> str:
    return change_char(unit, rng.randrange(len(unit)), ascii_letters, rng)
