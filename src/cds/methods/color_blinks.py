"""Colour blinks: an array of round lamps, each showing one of 64 colours at a time.

A lamp holds 6 bits: four levels of luma and of each chroma channel. The clock is in the
lamps themselves: each data frame starts with its index and a copy of the stream header.
Each colour is shown for two video frames. Framing and frame loss are as in pixel_video.
"""

from collections.abc import Iterator
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from cds.methods.pixel_video import (
    Plane,
    block_mean,
    data_frames,
    join_frames,
    pairs,
    read_video,
    round_lamps,
    unpairs,
    write_video,
)

WIDTH, HEIGHT = 640, 352
LAMP = 8  # pixels
ACROSS, DOWN = WIDTH // LAMP, HEIGHT // LAMP
FRAME_BYTES = ACROSS * DOWN * 6 // 8
LUMA = np.array([48, 107, 166, 225], np.uint8)
CHROMA = np.array([32, 96, 160, 224], np.uint8)
CRF = 32
HOLD = 2
PARITY = 0.1


def _frames(data: bytes) -> Iterator[tuple[Plane, Plane, Plane]]:
    for frame in data_frames(data, FRAME_BYTES, PARITY):
        y, u, v = pairs(frame).reshape(3, DOWN, ACROSS)
        planes = (
            round_lamps(LUMA[y], LAMP),
            CHROMA[u].repeat(LAMP // 2, 0).repeat(LAMP // 2, 1),
            CHROMA[v].repeat(LAMP // 2, 0).repeat(LAMP // 2, 1),
        )
        for _ in range(HOLD):
            yield planes


def encode(data: bytes, out: Path) -> None:
    write_video(_frames(data), out, WIDTH, HEIGHT, CRF)


def _bytes(lamps: NDArray[np.float32]) -> bytes:
    y, u, v = lamps.reshape(3, -1)
    bits = [unpairs(y, 48, 59), unpairs(u, 32, 64), unpairs(v, 32, 64)]
    return np.packbits(np.concatenate(bits)).tobytes()


def decode(src: Path) -> bytes:
    half = LAMP // 2
    seen = (
        # The luma margin keeps the dark corners of a lamp out of its mean.
        np.concatenate(
            [
                block_mean(y, half, 1).ravel(),
                block_mean(u, half // 2).ravel(),
                block_mean(v, half // 2).ravel(),
            ]
        )
        for y, u, v in read_video(src, WIDTH // 2, HEIGHT // 2)
    )
    return join_frames(seen, _bytes, FRAME_BYTES, PARITY)
