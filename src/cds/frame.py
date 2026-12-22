"""The frame that every method stores: length + checksum + data, then a public scramble."""

import hashlib

import numpy as np

HEADER = 12  # 4 bytes length, 8 bytes SHA-256 prefix


class DecodeError(Exception):
    """The carrier does not hold a complete, undamaged frame."""


def _scramble(raw: bytes) -> bytes:
    # Disguise, not encryption: the sequence is fixed and public.
    key = hashlib.shake_256(b"creative-data-storage/frame/v1").digest(len(raw))
    return (np.frombuffer(raw, np.uint8) ^ np.frombuffer(key, np.uint8)).tobytes()


def pack(data: bytes) -> bytes:
    """Return the scrambled frame, HEADER bytes longer than data."""
    return _scramble(len(data).to_bytes(4, "big") + hashlib.sha256(data).digest()[:8] + data)


def unpack(frame: bytes) -> bytes:
    """Return the data. Extra bytes after the frame are ignored."""
    raw = _scramble(frame)
    size = int.from_bytes(raw[:4], "big")
    data = raw[HEADER : HEADER + size]
    if len(raw) < HEADER or len(data) != size:
        raise DecodeError("frame is incomplete")
    if hashlib.sha256(data).digest()[:8] != raw[4:HEADER]:
        raise DecodeError("checksum mismatch")
    return data
