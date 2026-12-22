"""Unit: one deck, a line of 52 cards. Symbol: one card, changed to another card."""

import random

from bench.adapters._lines import join, replace_token, split

__all__ = ["join", "mutate", "split"]

CARDS = [rank + suit for suit in "SHDC" for rank in "A23456789TJQK"]


def mutate(unit: str, rng: random.Random) -> str:
    return replace_token(unit, CARDS, rng)
