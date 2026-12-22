"""DNA: a FASTA file of 175-base reads, 2 bits per base. One read holds one numbered unit."""

import hashlib
from pathlib import Path

from cds.ecc import UnitCode, to_digits

BASES = "ACGT"
LENGTH, LINE = 175, 70
CODE = UnitCode(2 * LENGTH, parity=0.04)
# The length units are mostly zero bits. The mask keeps them from showing as runs within a unit.
MASK = int.from_bytes(hashlib.shake_256(b"cds/dna").digest(44), "big") >> 2


def encode(data: bytes, out: Path) -> None:
    records = []
    for number, unit in enumerate(CODE.encode(data), 1):
        read = "".join(BASES[d] for d in to_digits(unit ^ MASK, [4] * LENGTH))
        lines = "\n".join(read[i : i + LINE] for i in range(0, LENGTH, LINE))
        records.append(f">seq_{number:05d} length={LENGTH}\n{lines}\n")
    out.write_text("".join(records), encoding="ascii")


def decode(src: Path) -> bytes:
    # The read is the end of each record, so a header that got merged into it does no harm.
    text = "".join(src.read_text(encoding="utf-8").split()).upper()
    reads = (chunk[-LENGTH:] for chunk in text.split(">"))
    return CODE.decode(
        sum(BASES.index(c) << 2 * i for i, c in enumerate(read)) ^ MASK
        for read in reads
        if len(read) == LENGTH and set(read) <= set(BASES)
    )
