"""Shared adapter code for carriers in which one text line is one unit."""

import random
from pathlib import Path


def split(src: Path) -> list[str]:
    return src.read_text().splitlines()


def join(units: list[str], dst: Path, src: Path) -> None:
    dst.write_text("".join(u + "\n" for u in units))


def replace_token(unit: str, symbols: list[str], rng: random.Random) -> str:
    """Change one space-separated token of the unit to another valid symbol."""
    tokens = unit.split(" ")
    at = rng.randrange(len(tokens))
    tokens[at] = rng.choice([s for s in symbols if s != tokens[at]])
    return " ".join(tokens)
