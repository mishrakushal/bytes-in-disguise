"""Written knitting pattern: the data is the choice of stitches. One round per line.

A round is 13 panels of 10 stitches (130 stitches). Every panel is one of 16,384 short
instruction groups, so it carries 14 bits. A panel starts with a purl, ends without one,
and has as many yarn overs as decreases, so the stitch count never changes.
"""

from functools import cache
from hashlib import sha256
from pathlib import Path

from cds.ecc import UnitCode, from_digits, to_digits

PANEL, PANELS, CHOICES = 10, 13, 1 << 14
CODE = UnitCode(CHOICES.bit_length() * PANELS - PANELS)  # 182 bits
# Public scramble: the three length units are mostly zero bits and would show as one repeated panel.
MASK = int.from_bytes(sha256(b"knitting").digest()) >> (256 - CODE.bits)
# name: (stitches used, stitches made minus used, kind)
STITCHES = {
    "P1": (1, 0, "P"),
    "P2": (2, 0, "P"),
    "P3": (3, 0, "P"),
    "K1": (1, 0, "K"),
    "K2": (2, 0, "K"),
    "K3": (3, 0, "K"),
    "YO": (0, 1, "Y"),
    "K2tog": (2, -1, "D"),
    "SSK": (2, -1, "D"),
    "C4F": (4, 0, "C"),
    "C4B": (4, 0, "C"),
    "C2F": (2, 0, "C"),
    "C2B": (2, 0, "C"),
}
INTRO = (
    "Sampler Cowl, worked in the round. Cast on 130 sts and join.\n"
    "K knit, P purl, YO yarn over, K2tog and SSK decreases, C4F/C4B and C2F/C2B cables.\n\n"
)


@cache
def _panels() -> tuple[list[str], dict[str, int]]:
    """The CHOICES shortest panels, and the number of each."""
    found: list[str] = []

    def grow(text: str, kind: str, used: int, extra: int) -> None:
        if used == PANEL and extra == 0 and kind != "P":
            found.append(text)
            return
        for name, (take, change, new) in STITCHES.items():
            if new == kind and new in "PKY":  # a knitter writes K2, not K1, K1
                continue
            if used + take <= PANEL and abs(extra + change) <= 1 and (text or new == "P"):
                grow(f"{text}, {name}" if text else name, new, used + take, extra + change)

    grow("", "", 0, 0)
    best = sorted(found, key=lambda s: (len(s), s))[:CHOICES]
    return best, {panel: i for i, panel in enumerate(best)}


def _value(line: str) -> int:
    """Read one round. The round number carries nothing."""
    head, _, body = line.partition(": ")
    if not head.startswith("Rnd ") or not body:
        return -1
    numbers = _panels()[1]
    digits: list[int] = []
    group: list[str] = []
    used = extra = 0
    for name in body.split(", "):
        if name not in STITCHES:
            return -1
        group.append(name)
        used += STITCHES[name][0]
        extra += STITCHES[name][1]
        if used >= PANEL and extra == 0:
            number = numbers.get(", ".join(group))
            if number is None:
                return -1
            digits.append(number)
            group, used = [], 0
    if group or len(digits) != PANELS:
        return -1
    return from_digits(digits, [CHOICES] * PANELS) ^ MASK


def encode(data: bytes, out: Path) -> None:
    panels = _panels()[0]
    rounds = (
        f"Rnd {n}: " + ", ".join(panels[d] for d in to_digits(u ^ MASK, [CHOICES] * PANELS)) + "\n"
        for n, u in enumerate(CODE.encode(data), 1)
    )
    out.write_text(INTRO + "".join(rounds))


def decode(src: Path) -> bytes:
    return CODE.decode(map(_value, src.read_text(errors="replace").splitlines()))
