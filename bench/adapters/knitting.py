"""Unit: one round, a line "Rnd n: ...". Symbol: one instruction, changed to another one.

Parser: lines after the first blank line. The introduction above it is not a unit.
The round number is not a symbol: the data does not depend on it.
"""

import random

from bench.adapters.beads import join, split

__all__ = ["join", "mutate", "split"]

STITCHES = "P1 P2 P3 K1 K2 K3 YO K2tog SSK C4F C4B C2F C2B".split()


def mutate(unit: str, rng: random.Random) -> str:
    head, body = unit.split(": ", 1)
    names = body.split(", ")
    at = rng.randrange(len(names))
    names[at] = rng.choice([s for s in STITCHES if s != names[at]])
    return head + ": " + ", ".join(names)
