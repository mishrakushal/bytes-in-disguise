"""File metadata: a tar of empty job marker files. All data is in the member headers.

One member holds a 72-bit unit: modification time in tens of seconds (26 bits, 2001 to 2022),
one of 16 permission modes (4 bits), owner number (21 bits) and group number (21 bits).
The unit holds its own index, so member order and file names carry nothing.
"""

import io
import random
import tarfile
from pathlib import Path

from cds.ecc import UnitCode

CODE = UnitCode(72, parity=0.06)
EPOCH = 1_000_000_000
MODES = [0o400, 0o440, 0o444, 0o500, 0o550, 0o555, 0o600, 0o640]
MODES += [0o644, 0o660, 0o664, 0o700, 0o744, 0o750, 0o755, 0o775]


def encode(data: bytes, out: Path) -> None:
    rng = random.Random(data[:64])
    with tarfile.open(out, "w", format=tarfile.USTAR_FORMAT) as tar:
        for i, unit in enumerate(CODE.encode(data)):
            info = tarfile.TarInfo(f"jobs/{i + 1:06d}.done")
            info.mtime = EPOCH + (unit >> 46) * 10 + rng.randint(-4, 4)
            info.mode = MODES[unit >> 42 & 15]
            info.uid, info.gid = unit >> 21 & 0x1FFFFF, unit & 0x1FFFFF
            tar.addfile(info, io.BytesIO())


def decode(src: Path) -> bytes:
    with tarfile.open(src, "r:") as tar:
        return CODE.decode(
            round((m.mtime - EPOCH) / 10) << 46 | MODES.index(m.mode) << 42 | m.uid << 21 | m.gid
            for m in tar
            if m.mode in MODES and max(m.uid, m.gid) < 1 << 21
        )
