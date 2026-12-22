"""Unit: one cube, a line of 54 stickers. Symbol: one sticker, changed to another colour."""

import random

from bench.adapters._lines import join, split

__all__ = ["join", "mutate", "split"]


def mutate(unit: str, rng: random.Random) -> str:
    at = rng.randrange(len(unit))
    return unit[:at] + rng.choice([c for c in "URFDLB" if c != unit[at]]) + unit[at + 1 :]
