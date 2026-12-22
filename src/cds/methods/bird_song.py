"""Bird song: eight birds in a forest. Each chirp is one byte.

WAV, 32 kHz, 8-bit mono. Wind runs through the whole file (fixed seed). After LEAD seconds one
loud falling call gives the time zero. Each bird then sings in its own pitch band, with its own
chirp shape, in slots of SLOT seconds. In every slot the pitch (32 steps), the length (2) and
the gap before the chirp (4) are the data. Phrases, rests and loudness follow a fixed seed, so
the decoder rebuilds the same timetable and matches every possible chirp against every slot.
The 24 header bytes of protect() are sent a second time HEAD_AT bytes in.
"""

import random
import wave
from functools import cache
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from cds.ecc import STREAM_HEADER, protect, recover
from cds.frame import DecodeError

Signal = NDArray[np.float32]

RATE = 32_000
LEAD = RATE  # one second of wind: the damage test cuts half of it
PITCHES, LENGTHS, GAPS = 32, (0.020, 0.032), 4
GAP = 0.006  # seconds between two gap choices
SLOT = 0.056
PARITY = 0.07
HEAD_AT = 300
DOUBT = 1.04  # a best match this close to the second best is marked as an erasure

# One row per bird: lowest pitch, pitch step, sweep, wiggle depth (all Hz), wiggle rate, level.
# A positive sweep rises, "bend" (last) goes up and comes down again.
BIRDS = (
    (1500, 22, 0, 25, 40, 17.0, 0),  # low whistle
    (2550, 22, 220, 0, 0, 14.0, 0),  # rising "tweet"
    (3650, 22, -240, 0, 0, 13.0, 0),  # falling "tsiu"
    (4650, 22, 0, 110, 75, 12.0, 0),  # trill
    (5650, 22, -60, 0, 0, 11.0, 220),  # hooked call
    (6750, 22, 280, 30, 55, 10.0, 0),  # rough upsweep
    (7800, 21, 0, 45, 30, 8.0, 120),  # thin "seep"
    (8850, 19, -200, 0, 0, 7.0, 0),  # high "tik"
)


def _shape(t: NDArray[np.float64], length: float, bird: tuple[float, ...]) -> NDArray[np.complex64]:
    """The complex chirp of pitch step 0, over the times t measured from its onset."""
    low, _, sweep, depth, speed, _, bend = bird
    u = np.clip(t / length, 0, 1)
    phase = low * t + sweep * (u - 0.5) * t / 2 + bend * length / np.pi * (1 - np.cos(np.pi * u))
    if speed:
        phase += depth / (2 * np.pi * speed) * np.sin(2 * np.pi * speed * t)
    envelope = np.where((t >= 0) & (t < length), np.sin(np.pi * u) ** 1.2, 0)
    return np.asarray(envelope * np.exp(2j * np.pi * phase), np.complex64)


@cache
def _chirps(bird: int) -> NDArray[np.complex64]:
    """Every chirp of one bird, (pitch * lengths * gaps, samples of one slot), complex."""
    t = np.arange(round(SLOT * RATE)) / RATE
    step = BIRDS[bird][1]
    shapes = np.stack(
        [_shape(t - g * GAP, length, BIRDS[bird]) for length in LENGTHS for g in range(GAPS)]
    )
    shifts = np.exp(2j * np.pi * step * np.arange(PITCHES)[:, None] * t).astype(np.complex64)
    return np.asarray((shifts[:, None] * shapes[None]).reshape(-1, len(t)), np.complex64)


def _timetable(end: float) -> tuple[NDArray[np.int64], NDArray[np.int64], Signal]:
    """(bird, first sample, loudness) of every slot that ends before `end`, in time order."""
    slots: list[tuple[int, int, float]] = []
    width = round(SLOT * RATE)
    for bird in range(len(BIRDS)):
        rng = random.Random(f"birds/{bird}")
        at = LEAD + round(0.4 * RATE) + rng.randrange(RATE // 2)
        while at + width <= end:
            loud = rng.uniform(0.7, 1.0)
            for _ in range(rng.randint(5, 16)):
                if at + width > end:
                    break
                slots.append((at, bird, loud * rng.uniform(0.85, 1.0)))
                at += width
            at += rng.randrange(width, 6 * width)  # the bird draws breath
    slots.sort()
    start = np.array([s[0] for s in slots], np.int64)
    birds = np.array([s[1] for s in slots], np.int64)
    return birds, start, np.array([s[2] for s in slots], np.float32)


def _forest(samples: int) -> Signal:
    """Wind in the leaves: low noise that swells, and a faint rustle. It loops every 8 s."""
    n = 8 * RATE
    rng = np.random.default_rng(1913)
    f = np.fft.rfftfreq(n, 1 / RATE)
    colour = 1 / (1 + (f / 350) ** 2) + 0.012 * np.exp(-(((f - 5000) / 2500) ** 2))
    noise = np.fft.irfft(np.fft.rfft(rng.standard_normal(n)) * colour, n)
    swell = 1 + 0.5 * np.sin(2 * np.pi * np.arange(n) / n * 3) * np.sin(
        2 * np.pi * np.arange(n) / n
    )
    loop = (noise / noise.std() * swell * 2.2).astype(np.float32)
    return np.asarray(np.resize(loop, samples), np.float32)


def _call() -> Signal:
    """The falling call that opens the recording."""
    t = np.arange(round(0.35 * RATE)) / RATE
    wave_ = np.sin(2 * np.pi * (5200 * t - 4000 * t**2)) * np.sin(np.pi * t / t[-1]) ** 0.6
    return np.asarray(wave_, np.float32)


def encode(data: bytes, out: Path) -> None:
    coded = protect(data, PARITY)
    at = min(HEAD_AT, len(coded))
    symbols = np.frombuffer(coded[:at] + coded[:STREAM_HEADER] + coded[at:], np.uint8)
    end = LEAD + RATE + len(symbols) * round(SLOT * RATE) // 4
    while len((table := _timetable(end))[0]) < len(symbols):
        end += RATE + end // 10
    birds, starts, loud = (
        table[0][: len(symbols)],
        table[1][: len(symbols)],
        table[2][: len(symbols)],
    )
    width = round(SLOT * RATE)
    x = _forest(int(starts[-1]) + width + RATE // 2)
    x[LEAD : LEAD + len(_call())] += 25 * _call()
    for bird in range(len(BIRDS)):
        mine = np.flatnonzero(birds == bird)
        sound = _chirps(bird).imag * BIRDS[bird][5]
        for chunk in np.array_split(mine, len(mine) // 2000 + 1):
            # The slots of one bird never overlap, so plain fancy-index addition is safe.
            x[starts[chunk, None] + np.arange(width)] += sound[symbols[chunk]] * loud[chunk, None]
    with wave.open(str(out), "wb") as w:
        w.setframerate(RATE)
        w.setnchannels(1)
        w.setsampwidth(1)
        w.writeframes(np.clip(np.rint(x) + 128, 0, 255).astype(np.uint8).tobytes())


def _sync(x: Signal) -> int:
    """Sample where the opening call begins."""
    head, call = x[: 4 * RATE], _call()
    if len(head) < len(call):
        raise DecodeError("the recording is too short")
    n = len(head) + len(call)
    match = np.fft.irfft(np.fft.rfft(head, n) * np.conj(np.fft.rfft(call, n)), n)
    return int(np.argmax(np.abs(match[: len(head) - len(call) + 1])))


def decode(src: Path) -> bytes:
    with wave.open(str(src)) as w:
        if w.getframerate() != RATE or w.getnchannels() != 1 or w.getsampwidth() != 1:
            raise DecodeError("not a bird song recording")
        x = np.frombuffer(w.readframes(w.getnframes()), np.uint8).astype(np.float32) - 128
    shift = _sync(x) - LEAD
    width = round(SLOT * RATE)
    birds, starts, _ = _timetable(len(x) - shift + width)
    starts = starts + shift
    x = np.pad(x, (RATE, RATE))
    starts = np.clip(starts + RATE, 0, len(x) - width)
    symbols = np.zeros(len(starts), np.uint8)
    doubt = np.zeros(len(starts), bool)
    for bird in range(len(BIRDS)):
        chirps = _chirps(bird)
        norm = np.sqrt((np.abs(chirps) ** 2).sum(axis=1))
        cos, sin = (chirps.real / norm[:, None]).T, (chirps.imag / norm[:, None]).T
        mine = np.flatnonzero(birds == bird)
        for chunk in np.array_split(mine, len(mine) // 2000 + 1):
            heard = x[starts[chunk, None] + np.arange(width)]
            score = np.hypot(heard @ cos, heard @ sin)
            best = score.argmax(axis=1)
            rows = np.arange(len(chunk))
            top = score[rows, best]
            score[rows, best] = 0
            symbols[chunk] = best
            doubt[chunk] = top < DOUBT * score.max(axis=1)
    coded, lost = symbols.tobytes(), np.flatnonzero(doubt)
    cut = slice(HEAD_AT, HEAD_AT + STREAM_HEADER)
    body = coded[: cut.start] + coded[cut.stop :]
    marks = np.concatenate([lost[lost < cut.start], lost[lost >= cut.stop] - STREAM_HEADER])
    try:
        return recover(body, PARITY, marks.tolist())
    except DecodeError:
        spare = coded[cut]
        return recover(spare + body[STREAM_HEADER:], PARITY, marks[marks >= STREAM_HEADER].tolist())
