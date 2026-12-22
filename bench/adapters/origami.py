"""Unit: one sheet, one line. Symbol: one hex digit, the creases of two cells.

Parser: lines after the first blank line. The legend above it is not a unit and is kept.
"""

import random

from bench.adapters.beads import change_char, join, split

__all__ = ["join", "mutate", "split"]


def mutate(unit: str, rng: random.Random) -> str:
    at = rng.choice([i for i, c in enumerate(unit) if c != "/"])
    return change_char(unit, at, "0123456789abcdef", rng)
