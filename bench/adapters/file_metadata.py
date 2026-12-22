"""Unit: one tar member. Symbol: its header (no change_symbol test for structured files).

Parser: tarfile, which writes the GNU format on resave. Rounding step: the modification time
goes to a multiple of 10 seconds. Permission bits and owner and group numbers are codes
(identifiers, not measurements). Every member is empty, so there is no size to round.
"""

import io
import tarfile
from collections.abc import Callable
from pathlib import Path

Member = tuple[tarfile.TarInfo, bytes]


def split(src: Path) -> list[Member]:
    with tarfile.open(src, "r:") as tar:
        return [(m, f.read() if (f := tar.extractfile(m)) else b"") for m in tar]


def join(units: list[Member], dst: Path, src: Path, format: int = tarfile.USTAR_FORMAT) -> None:
    with tarfile.open(dst, "w", format=format) as tar:
        for info, content in units:
            tar.addfile(info, io.BytesIO(content))


def resave(src: Path, dst: Path) -> None:
    join(split(src), dst, src, tarfile.GNU_FORMAT)


def _edit(src: Path, dst: Path, change: Callable[[int, tarfile.TarInfo], None]) -> None:
    units = split(src)
    for i, (info, _) in enumerate(units, 1):
        change(i, info)
    join(units, dst, src)


def round_numbers(src: Path, dst: Path) -> None:
    def change(i: int, info: tarfile.TarInfo) -> None:
        info.mtime = round(int(info.mtime), -1)

    _edit(src, dst, change)


def strip_names(src: Path, dst: Path) -> None:
    def change(i: int, info: tarfile.TarInfo) -> None:
        info.name, info.uname, info.gname = f"{i:08d}", "", ""

    _edit(src, dst, change)
