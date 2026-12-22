"""Rubik's Cube: the state of one scrambled cube holds 65 bits. One cube per line.

A line is the 54 stickers in face order U R F D L B, each face read row by row (Kociemba's
facelet string). The data is the rank of the corner and edge arrangement. A line that no
sequence of turns can reach is skipped.
"""

from math import factorial
from pathlib import Path

from cds.ecc import UnitCode

CODE = UnitCode(65)  # a cube has a little over 2**65 states
MASK = 0x1_9E37_79B9_7F4A_7C15  # fixed, so that no unit looks like a nearly solved cube
FACES = "URFDLB"
# Sticker positions of every slot, corners all listed in the same turning direction.
CORNERS = [(8, 9, 20), (6, 18, 38), (0, 36, 47), (2, 45, 11),
           (29, 26, 15), (27, 44, 24), (33, 53, 42), (35, 17, 51)]  # fmt: skip
EDGES = [(5, 10), (7, 19), (3, 37), (1, 46), (32, 16), (28, 25),
         (30, 43), (34, 52), (23, 12), (21, 41), (50, 39), (48, 14)]  # fmt: skip
BASES = (factorial(8), factorial(12) // 2, 3**7, 2**11)

Piece = tuple[int, int]  # which cubie, and how it is twisted


def _unrank(rank: int, size: int) -> list[int]:
    left, out = list(range(size)), []
    for i in range(size - 1, -1, -1):
        pick, rank = divmod(rank, factorial(i))
        out.append(left.pop(pick))
    return out


def _rank(perm: list[int]) -> int:
    left, value = sorted(perm), 0
    for item in perm:
        pick = left.index(item)
        value += pick * factorial(len(left) - 1)
        left.pop(pick)
    return value


def _odd(perm: list[int]) -> bool:
    return sum(a > b for i, a in enumerate(perm) for b in perm[i + 1 :]) % 2 == 1


def _twists(free: int, base: int, count: int) -> list[int]:
    """The last twist is fixed by the others: the sum is a multiple of base."""
    out = []
    for _ in range(count - 1):
        free, twist = divmod(free, base)
        out.append(twist)
    return [*out, -sum(out) % base]


def _state(value: int) -> str:
    digits = []
    for base in BASES:
        value, digit = divmod(value, base)
        digits.append(digit)
    corners = _unrank(digits[0], 8)
    edges = _unrank(2 * digits[1], 12)
    if _odd(edges) != _odd(corners):  # ranks 2r and 2r+1 differ by the last two edges
        edges[-2:] = edges[:-3:-1]
    stickers = [FACES[i // 9] for i in range(54)]
    for slots, perm, twists in (
        (CORNERS, corners, _twists(digits[2], 3, 8)),
        (EDGES, edges, _twists(digits[3], 2, 12)),
    ):
        for slot, piece, twist in zip(slots, perm, twists, strict=True):
            for k in range(len(slot)):
                stickers[slot[(k + twist) % len(slot)]] = FACES[slots[piece][k] // 9]
    return "".join(stickers)


def _pieces(stickers: str, slots: list[tuple[int, ...]]) -> tuple[list[int], list[int]]:
    """Cubie and twist in every slot. KeyError: no such cubie."""
    names: dict[str, Piece] = {}
    for piece, slot in enumerate(slots):
        home = "".join(FACES[p // 9] for p in slot)
        for twist in range(len(slot)):
            names[home[-twist:] + home[:-twist] if twist else home] = (piece, twist)
    found = [names["".join(stickers[p] for p in slot)] for slot in slots]
    return [p for p, _ in found], [t for _, t in found]


def _value(stickers: str) -> int | None:
    """The number of a reachable cube, else None."""
    if len(stickers) != 54 or stickers[4::9] != FACES:
        return None
    try:
        corners, twists = _pieces(stickers, CORNERS)  # type: ignore[arg-type]
        edges, flips = _pieces(stickers, EDGES)  # type: ignore[arg-type]
    except KeyError:
        return None
    if len(set(corners)) != 8 or len(set(edges)) != 12:
        return None
    if sum(twists) % 3 or sum(flips) % 2 or _odd(corners) != _odd(edges):
        return None
    digits = (
        _rank(corners),
        _rank(edges) // 2,
        sum(t * 3**i for i, t in enumerate(twists[:-1])),
        sum(f << i for i, f in enumerate(flips[:-1])),
    )
    value, scale = 0, 1
    for digit, base in zip(digits, BASES, strict=True):
        value += digit * scale
        scale *= base
    return value


def encode(data: bytes, out: Path) -> None:
    out.write_text("".join(_state(u ^ MASK) + "\n" for u in CODE.encode(data)))


def decode(src: Path) -> bytes:
    values = (_value(line.strip()) for line in src.read_text(errors="replace").splitlines())
    return CODE.decode(v ^ MASK for v in values if v is not None)
