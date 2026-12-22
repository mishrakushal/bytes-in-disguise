"""Unit: one cord, one line. Symbol: one of colour, twist, gap or knot type of one knot.

Parser: lines after the first blank line. The legend above it is not a unit and is kept.
"""

import random

from bench.adapters.beads import change_char, join, split

__all__ = ["join", "mutate", "split"]


def mutate(unit: str, rng: random.Random) -> str:
    at = rng.choice([i for i, c in enumerate(unit) if c != " "])
    if at == 0:
        symbols = "WBRNGYOPKTLMCVDU"
    elif at == 1:
        symbols = "SZ"
    else:  # knots start at column 3: gap, then type
        symbols = "abcdefghiABCDEFGHI" if at % 2 else "SE23456789"
    return change_char(unit, at, symbols, rng)
