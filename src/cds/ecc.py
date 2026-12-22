"""Reed-Solomon error correction in two shapes.

protect / recover       one byte stream, for sound, image and video.
UnitCode                numbered units that can be lost, copied, changed or reordered,
                        for chess games, card decks, chart rows, calendar events.
Both take and return plain data: the frame (length, checksum, scramble) is included.
"""

import math
import zlib
from collections.abc import Iterable, Sequence

import numpy as np
import reedsolo
from numpy.typing import NDArray

from cds.frame import DecodeError, pack, unpack

Bytes = NDArray[np.uint8]

_EXP = np.zeros(1024, np.uint8)  # zeros past 510 so that LOG[0] = 511 multiplies to 0
_LOG = np.full(256, 511, np.int64)
_x = 1
for _i in range(255):
    _EXP[_i] = _EXP[_i + 255] = _x
    _LOG[_x] = _i
    _x = (_x << 1) ^ (0x11D if _x & 0x80 else 0)


def _rs_encode(rows: Bytes, nsym: int) -> Bytes:
    """Append nsym parity bytes to every row. Same code as reedsolo with its defaults."""
    gen = _LOG[np.frombuffer(bytes(reedsolo.rs_generator_poly(nsym)), np.uint8)[1:]]
    rem = np.zeros((len(rows), nsym + 1), np.uint8)
    for col in rows.T:
        lead = _LOG[col ^ rem[:, 0]]
        rem[:, :-1] = rem[:, 1:] ^ _EXP[lead[:, None] + gen]
    return np.hstack([rows, rem[:, :-1]])


def _rs_correct(rows: Bytes, nsym: int, erased: NDArray[np.bool_]) -> Bytes:
    """Correct every row and return the message part. Only damaged rows cost time."""
    rows = np.where(erased, 0, rows).astype(np.uint8)
    synd = np.zeros((len(rows), nsym), np.uint8)
    powers = np.arange(nsym)
    for col in rows.T:
        synd = _EXP[_LOG[synd] + powers] ^ col[:, None]
    for i in np.flatnonzero(synd.any(axis=1)):
        lost = np.flatnonzero(erased[i]).tolist()
        if len(lost) > nsym:
            raise DecodeError("too much of the carrier is missing")
        try:
            fixed = reedsolo.rs_correct_msg(bytearray(rows[i].tobytes()), nsym, erase_pos=lost)
        except (reedsolo.ReedSolomonError, ZeroDivisionError, IndexError) as exc:
            raise DecodeError("too many errors to correct") from exc
        rows[i] = np.frombuffer(bytes(fixed[0] + fixed[1]), np.uint8)
    return rows[:, :-nsym]


reedsolo.init_tables(0x11D)


def _shape(symbols: int, parity: float) -> tuple[int, int, int]:
    """Split symbols into codewords: (codewords, message length, parity length)."""
    kmax = int(255 / (1 + parity))
    while kmax + max(4, math.ceil(kmax * parity)) > 255:
        kmax -= 1
    count = max(1, math.ceil(symbols / kmax))
    k = max(1, math.ceil(symbols / count))
    return count, k, max(4, math.ceil(k * parity))


# ---------------------------------------------------------------- byte stream

STREAM_HEADER = 24  # 4 bytes of frame length + 20 parity bytes: 10 wrong bytes are fine


def protect(data: bytes, parity: float = 0.25) -> bytes:
    """Frame data and add parity. Any byte burst is spread over all codewords."""
    frame = pack(data)
    m, k, p = _shape(len(frame), parity)
    head = _rs_encode(np.frombuffer(len(frame).to_bytes(4, "big"), np.uint8)[None], 20)
    rows = np.frombuffer(frame.ljust(m * k, b"\0"), np.uint8).reshape(k, m).T
    return head.tobytes() + _rs_encode(rows, p).T.tobytes()


def _frame_size(coded: bytes, erased: Sequence[int]) -> int:
    if len(coded) < STREAM_HEADER:
        raise DecodeError("no data found")
    lost = np.zeros((1, STREAM_HEADER), bool)
    lost[0, [i for i in erased if 0 <= i < STREAM_HEADER]] = True
    head = np.frombuffer(coded[:STREAM_HEADER], np.uint8)[None]
    size = int.from_bytes(_rs_correct(head, STREAM_HEADER - 4, lost).tobytes(), "big")
    if size > 1 << 28:
        raise DecodeError("length header is damaged")
    return size


def stream_length(coded: bytes, parity: float = 0.25, erased: Sequence[int] = ()) -> int:
    """Total length that protect() produced, read from the first STREAM_HEADER bytes."""
    m, k, p = _shape(_frame_size(coded, erased), parity)
    return STREAM_HEADER + m * (k + p)


def recover(coded: bytes, parity: float = 0.25, erased: Sequence[int] = ()) -> bytes:
    """Undo protect(). Extra bytes at the end are ignored and missing ones are erasures.

    erased lists byte positions known to be unreliable. An erasure costs half as much
    parity as an unknown error, so pass the positions whenever the carrier shows them.
    """
    size = _frame_size(coded, erased)
    total = stream_length(coded, parity, erased)
    if total > 2 * len(coded) + 1024:
        raise DecodeError("too much of the carrier is missing")
    m, k, p = _shape(size, parity)
    body = np.frombuffer(coded[STREAM_HEADER:total].ljust(total - STREAM_HEADER, b"\0"), np.uint8)
    lost = np.zeros(len(body), bool)
    lost[max(0, len(coded) - STREAM_HEADER) :] = True
    marks = np.asarray(erased, np.int64) - STREAM_HEADER
    lost[marks[(marks >= 0) & (marks < len(body))]] = True
    lost_rows = lost.reshape(k + p, m).T.copy()
    lost_rows[lost_rows.sum(axis=1) > p] = False  # too many marks: try them as plain errors
    msg = _rs_correct(body.reshape(k + p, m).T, p, lost_rows)
    return unpack(msg.T.tobytes()[:size])


# ---------------------------------------------------------------- numbered units


class UnitCode:
    """Turn data into integers below 2**bits that survive as an unordered, lossy set.

    Every unit holds an index, a check value and payload bytes. Index and check are masked
    with a hash of the payload, so that no digit of a unit stays constant. A damaged unit
    fails its check and becomes an erasure.
    """

    def __init__(self, bits: int, parity: float = 0.16, index_bits: int = 16) -> None:
        self.bits, self.parity, self.index_bits = bits, parity, index_bits
        self.width = (bits - index_bits - 8) // 8
        if self.width < 3:
            raise ValueError("a unit needs at least index_bits + 32 bits")
        self.check_bits = min(32, bits - index_bits - 8 * self.width)
        self._top = (1 << index_bits) - 1

    def _mask(self, body: bytes) -> int:
        return zlib.crc32(body, 0x5EED) << 16 ^ zlib.crc32(body, 0xC0DE)

    def _join(self, index: int, body: bytes) -> int:
        check = zlib.crc32(body, index) & ((1 << self.check_bits) - 1)
        tag_bits = self.index_bits + self.check_bits
        tag = (index << self.check_bits | check) ^ (self._mask(body) & ((1 << tag_bits) - 1))
        return tag << 8 * self.width | int.from_bytes(body, "big")

    def _split(self, unit: int) -> tuple[int, bytes] | None:
        tag_bits = self.index_bits + self.check_bits
        if not 0 <= unit < 1 << (tag_bits + 8 * self.width):
            return None
        body = (unit & ((1 << 8 * self.width) - 1)).to_bytes(self.width, "big")
        tag = (unit >> 8 * self.width) ^ (self._mask(body) & ((1 << tag_bits) - 1))
        index, check = tag >> self.check_bits, tag & ((1 << self.check_bits) - 1)
        good = check == zlib.crc32(body, index) & ((1 << self.check_bits) - 1)
        return (index, body) if good else None

    def encode(self, data: bytes) -> list[int]:
        """Return the units in carrier order. Data units come first, then parity units."""
        frame = pack(data)
        s, k, p = _shape(math.ceil(len(frame) / self.width), self.parity)
        if s * (k + p) > self._top - 8:
            raise ValueError("data is too large for this unit size")
        cube = np.frombuffer(frame.ljust(s * k * self.width, b"\0"), np.uint8)
        rows = cube.reshape(k, s * self.width).T
        coded = _rs_encode(rows, p).T.reshape(-1, self.width)
        units = [self._join(i, row.tobytes()) for i, row in enumerate(coded)]
        # Three copies of the length, spread out, use the highest index values.
        size = len(frame).to_bytes(self.width, "big")
        for copy, at in enumerate((0, len(units) // 2, len(units) * 4 // 5)):
            units.insert(at + copy, self._join(self._top - copy, size))
        return units

    def decode(self, units: Iterable[int]) -> bytes:
        """Undo encode(). Units can be missing, repeated, damaged or in any order."""
        found: dict[int, bytes] = {}
        sizes: list[int] = []
        for unit in units:
            part = self._split(unit)
            if part is None:
                continue
            if part[0] > self._top - 3:
                sizes.append(int.from_bytes(part[1], "big"))
            else:
                found.setdefault(*part)
        if not sizes:
            raise DecodeError("no length unit found")
        size = max(set(sizes), key=sizes.count)
        if size > (len(found) + 8) * self.width * 2:
            raise DecodeError("too many units are missing")
        s, k, p = _shape(math.ceil(size / self.width), self.parity)
        n = k + p
        coded = np.zeros((s * n, self.width), np.uint8)
        lost = np.ones(s * n, bool)
        for index, body in found.items():
            if index < s * n:
                coded[index] = np.frombuffer(body, np.uint8)
                lost[index] = False
        rows = coded.reshape(n, s * self.width).T
        gone = np.repeat(lost.reshape(n, s), self.width, axis=1).T
        return unpack(_rs_correct(rows, p, gone).T.tobytes()[:size])


# ---------------------------------------------------------------- number helpers


def to_digits(value: int, bases: Sequence[int]) -> list[int]:
    """Write value in a mixed-radix system, least significant digit first."""
    out = []
    for base in bases:
        value, digit = divmod(value, base)
        out.append(digit)
    if value:
        raise ValueError("value does not fit in these bases")
    return out


def from_digits(digits: Sequence[int], bases: Sequence[int]) -> int:
    """Undo to_digits()."""
    value = 0
    for digit, base in zip(reversed(digits), reversed(bases), strict=True):
        if not 0 <= digit < base:
            raise DecodeError("digit out of range")
        value = value * base + digit
    return value
