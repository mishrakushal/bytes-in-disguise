"""Unit: one pick of the lift plan, one line. Symbol: one hex digit (four warp ends).

Parser: lines after the first blank line. The threading and tie-up above it are kept.
"""

import random

from bench.adapters.beads import change_char, join, split

__all__ = ["join", "mutate", "split"]


def mutate(unit: str, rng: random.Random) -> str:
    return change_char(unit, rng.randrange(len(unit)), "0123456789abcdef", rng)
