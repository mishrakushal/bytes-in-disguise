"""Morse blinks: thousands of lamps in one video, each blinking one word in Morse code.

A dot lasts one unit (two video frames), a dash three, the gap inside a letter one and the
gap between letters three. Sixteen short Morse letters stand for the values 0..15, so a lamp
sends half a byte per letter. Lamp number gives the position of its bytes in the protected
stream. A lamp that does not spell a whole word is erased. The last lamps hold a second
copy of the stream header.
"""

import itertools
import math
from collections.abc import Iterator
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from cds.ecc import STREAM_HEADER, protect, recover, stream_length
from cds.frame import DecodeError
from cds.methods.pixel_video import Plane, block_mean, read_video, round_lamps, write_video

WIDTH, HEIGHT = 640, 352
LAMP = 8  # pixels
ACROSS, DOWN = WIDTH // LAMP, HEIGHT // LAMP
OFF, ON = 40, 215  # luma
UNIT = 2  # video frames
CRF = 32
PARITY = 0.04
MIN_LETTERS = 8

# E T I A N S M U R D H W K V F L: the sixteen letters that are quickest to send.
CODES = ". - .. .- -. ... -- ..- .-. -.. .... .-- -.- ...- ..-. .-..".split()
VALUES = {code: value for value, code in enumerate(CODES)}


def _timeline(word: list[int]) -> list[bool]:
    units: list[bool] = []
    for value in word:
        for mark in CODES[value]:
            units += [True] * (1 if mark == "." else 3) + [False]
        units += [False, False]
    return units


def _frames(data: bytes) -> Iterator[tuple[Plane, Plane, Plane]]:
    coded = protect(data, PARITY)
    total = len(coded) + STREAM_HEADER
    size = max(MIN_LETTERS // 2, math.ceil(total / (ACROSS * DOWN)))  # bytes per lamp
    lamps = math.ceil(total / size)
    stream = coded.ljust(lamps * size - STREAM_HEADER, b"\0") + coded[:STREAM_HEADER]
    words = [_timeline([n for b in chunk for n in divmod(b, 16)]) for chunk in _cut(stream, size)]
    state = np.zeros((max(map(len, words)) + 1, ACROSS * DOWN), bool)
    for lamp, word in enumerate(words):
        state[1 : len(word) + 1, lamp] = word
    amber = [np.full((HEIGHT // 2, WIDTH // 2), c, np.uint8) for c in (80, 160)]
    for row in state:
        levels = np.where(row, ON, OFF).astype(np.uint8).reshape(DOWN, ACROSS)
        y = round_lamps(levels, LAMP)
        for _ in range(UNIT):
            yield y, amber[0], amber[1]


def _cut(stream: bytes, size: int) -> Iterator[bytes]:
    return (stream[i : i + size] for i in range(0, len(stream), size))


def encode(data: bytes, out: Path) -> None:
    write_video(_frames(data), out, WIDTH, HEIGHT, CRF)


def _read_word(lit: NDArray[np.bool_]) -> list[int | None]:
    """The letters of one lamp, from the lengths of its flashes and pauses in frames."""
    edges = np.flatnonzero(np.diff(lit, prepend=False, append=False)).tolist()
    letters: list[str] = [""]
    last = None
    for start, stop in itertools.batched(edges, 2, strict=True):
        if last is not None and start - last > 3 * UNIT // 2:
            letters.append("")
        letters[-1] += "." if stop - start <= 3 * UNIT // 2 else "-"
        last = stop
    return [VALUES.get(letter) for letter in letters]


def decode(src: Path) -> bytes:
    half = LAMP // 2
    rows = [
        block_mean(y, half, 1).ravel() > (OFF + ON) / 2
        for y, _, _ in read_video(src, WIDTH // 2, HEIGHT // 2)
    ]
    if not rows:
        raise DecodeError("no video frame found")
    state = np.array(rows).T
    used = np.flatnonzero(state.any(axis=1))
    if not len(used):
        raise DecodeError("no lamp ever lights up")
    words = [_read_word(lamp) for lamp in state[: used[-1] + 1]]
    lengths = [len(w) for w in words]
    letters = max(set(lengths), key=lengths.count)
    if letters % 2:
        raise DecodeError("the lamps do not spell whole bytes")
    size = letters // 2
    stream = bytearray(len(words) * size)
    erased: list[int] = []
    for lamp, word in enumerate(words):
        values = [v for v in word if v is not None]
        if len(values) == letters:
            stream[lamp * size : (lamp + 1) * size] = bytes(
                16 * high + low for high, low in itertools.batched(values, 2, strict=True)
            )
        else:
            erased += range(lamp * size, (lamp + 1) * size)
    try:
        stream_length(bytes(stream), PARITY, erased)
    except DecodeError:  # the first header is damaged: use the copy in the last lamps
        tail = len(stream) - STREAM_HEADER
        stream[:STREAM_HEADER] = stream[tail:]
        erased = [i for i in erased if i >= STREAM_HEADER]
        erased += [i - tail for i in erased if i >= tail]
    return recover(bytes(stream), PARITY, erased)
