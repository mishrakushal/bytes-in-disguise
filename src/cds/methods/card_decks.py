"""Card decks: the order of 52 cards holds 225 bits. One deck per line."""

from pathlib import Path

from cds.ecc import UnitCode

CARDS = [rank + suit for suit in "SHDC" for rank in "A23456789TJQK"]
CODE = UnitCode(225)  # 52! is a little over 2**225


def _shuffle(value: int) -> list[str]:
    left, deck = CARDS.copy(), []
    for size in range(52, 0, -1):
        value, pick = divmod(value, size)
        deck.append(left.pop(pick))
    return deck


def _rank(deck: list[str]) -> int:
    left, value, scale = CARDS.copy(), 0, 1
    for card in deck:
        pick = left.index(card)
        value += pick * scale
        scale *= len(left)
        left.pop(pick)
    return value


def encode(data: bytes, out: Path) -> None:
    out.write_text("".join(" ".join(_shuffle(u)) + "\n" for u in CODE.encode(data)))


def decode(src: Path) -> bytes:
    decks = (line.split() for line in src.read_text().splitlines())
    return CODE.decode(_rank(d) for d in decks if sorted(d) == sorted(CARDS))
