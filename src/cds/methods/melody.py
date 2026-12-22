"""Melody: two tunes over a bass line, with a soft sparkle on top. The notes played are the data.

WAV, 32 kHz, 8-bit mono: 0.6 s of silence, a swoop (the sync chirp), then 40 ms steps. The low
voice (C4 D4 E4 G4) picks one note every 4 steps and the middle voice (C5 D5 E5 G5) one every 2
steps: 2 bits each. The sparkle plays any of 21 notes of C major, C6 to B8, in every step: one
note, one bit. A bass line and the accents of the beat are fixed and carry nothing.
The 24 header bytes of protect() are sent a second time HEAD_AT bytes in.
"""

from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from cds.ecc import protect
from cds.frame import DecodeError
from cds.methods.modem import (
    CHIRP,
    LEAD,
    RATE,
    add_header_copy,
    find_sync,
    read_wav,
    recover_either,
    write_wav,
)

STEP = RATE // 25
BLOCK = 4  # steps: one low note, two middle notes, four sparkle chords
PARITY = 0.1
HEAD_AT = 200
PENTA, MAJOR = (0, 2, 4, 7), (0, 2, 4, 5, 7, 9, 11)
NOTES = 261.626 * 2 ** (  # Hz: 4 low, 4 middle, 21 sparkle
    np.array([*PENTA, *(12 + s for s in PENTA), *(12 * o + s for o in (2, 3, 4) for s in MAJOR)])
    / 12
)
LOW, MID, HIGH = slice(0, 4), slice(4, 8), slice(8, None)
SPARKS = len(NOTES) - 8
HOLD = np.repeat([4, 2, 1], [4, 4, SPARKS])  # steps per note
LOUD = np.repeat([20.0, 15.0, 5.0], [4, 4, SPARKS])
DECAY = np.repeat([0.25, 0.15, 0.09], [4, 4, SPARKS])  # seconds
BITS = 2 + 2 * 2 + BLOCK * SPARKS  # per block
ACCENT = np.array([1.0, 0.7, 0.85, 0.7, 0.92, 0.7, 0.85, 0.7])  # the rhythm, one beat
BASS = 65.406 * 2 ** (np.array([0, 9, 2, 7]) / 12)  # C A D G, one bar of 4 beats each
SHIFT = 8  # sparkle rotation per step, so that one weak note hits changing codewords

_t = np.arange(STEP) / RATE


def _tones(position: int) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """(phase, envelope), note by sample, for one step of a block. A held note rings on."""
    time = (position % HOLD)[:, None] * STEP / RATE + _t
    left = (HOLD * STEP / RATE)[:, None] - time
    envelope = np.minimum(1, np.minimum(time, left) / 0.004) * np.exp(-time / DECAY[:, None])
    phase = 2 * np.pi * (NOTES[:, None] * time + (np.arange(len(NOTES)) * 0.618 % 1)[:, None])
    return phase, envelope


TONES = np.stack([np.sin(p) * e * LOUD[:, None] for p, e in map(_tones, range(BLOCK))]).astype(
    np.float32
)
WINDOW = slice(STEP // 10, STEP - STEP // 10)  # the middle 32 ms of a step


def _places(steps: int) -> NDArray[np.int64]:
    """For every step, the sparkle note of each of its bits."""
    return (np.arange(SPARKS) + SHIFT * np.arange(steps)[:, None]) % SPARKS


def _bass(first: int, count: int) -> NDArray[np.float32]:
    """The fixed bass: one note on every beat of 8 steps."""
    steps = np.arange(first, first + count)
    time = (steps % 8 * STEP + np.arange(STEP)[:, None]) / RATE
    wave_ = np.sin(2 * np.pi * BASS[steps // 32 % 4] * time) * np.exp(-time / 0.25)
    wave_ *= np.minimum(1, np.minimum(time / 0.01, (8 * STEP / RATE - time) / 0.01))
    bass: NDArray[np.float32] = (22 * wave_.T).astype(np.float32)
    return bass


def encode(data: bytes, out: Path) -> None:
    coded = add_header_copy(protect(data, PARITY), HEAD_AT)
    bits = np.unpackbits(np.frombuffer(coded, np.uint8))
    blocks = -(-len(bits) // BITS)
    bits = np.resize(bits, (blocks, BITS))
    on = np.zeros((blocks, BLOCK, len(NOTES)), np.float32)
    rows = np.arange(blocks)
    on[rows, :, LOW.start + 2 * bits[:, 0] + bits[:, 1]] = 1
    for half in range(2):
        note = MID.start + 2 * bits[:, 2 + 2 * half] + bits[:, 3 + 2 * half]
        on[rows, 2 * half, note] = on[rows, 2 * half + 1, note] = 1
    sparks = np.empty((blocks * BLOCK, SPARKS), np.float32)
    values = bits[:, 6:].reshape(-1, SPARKS).astype(np.float32)
    np.put_along_axis(sparks, _places(len(sparks)), values, axis=1)
    on[:, :, HIGH] = sparks.reshape(blocks, BLOCK, SPARKS)
    parts = [np.zeros(LEAD, np.float32), (45 * CHIRP).astype(np.float32)]
    for at in range(0, blocks, 250):
        chunk = np.einsum("bsn,snt->bst", on[at : at + 250], TONES, optimize=True)
        chunk = chunk.reshape(-1, STEP) + _bass(at * BLOCK, chunk.shape[0] * BLOCK)
        parts.append((chunk * ACCENT[np.arange(len(chunk)) % 8, None]).ravel())
    parts.append(np.zeros(RATE // 10, np.float32))
    write_wav(out, np.concatenate(parts).astype(np.float32))


def _fit(position: int) -> NDArray[np.float32]:
    """Least squares fit of every note's sine and cosine, so that close notes do not leak."""
    phase, envelope = _tones(position)
    basis = np.vstack([np.sin(phase) * envelope, np.cos(phase) * envelope]).T
    return np.linalg.pinv(basis[WINDOW]).T.astype(np.float32)


def decode(src: Path) -> bytes:
    x = read_wav(src)
    start = find_sync(x, CHIRP)
    blocks = (len(x) - start) // (STEP * BLOCK)
    if blocks < 1:
        raise DecodeError("no notes found")
    frames = x[start : start + blocks * BLOCK * STEP].reshape(blocks, BLOCK, STEP)
    loud = np.empty((blocks, BLOCK, len(NOTES)))
    for position in range(BLOCK):
        parts = frames[:, position, WINDOW] @ _fit(position)
        loud[:, position] = np.hypot(parts[:, : len(NOTES)], parts[:, len(NOTES) :])
    loud /= LOUD * ACCENT[np.arange(blocks * BLOCK) % 8].reshape(blocks, BLOCK, 1)
    low = loud[:, :, LOW].sum(axis=1).argmax(axis=1)
    mid = loud[:, :, MID].reshape(blocks, 2, 2, 4).sum(axis=2).argmax(axis=2)
    tune = np.column_stack([low, mid])[:, :, None] >> np.array([1, 0]) & 1
    sparks = np.take_along_axis(
        loud[:, :, HIGH].reshape(-1, SPARKS) > 0.5, _places(blocks * BLOCK), axis=1
    )
    bits = np.hstack([tune.reshape(blocks, 6), sparks.reshape(blocks, BLOCK * SPARKS)])
    return recover_either(np.packbits(bits.astype(np.uint8)).tobytes(), PARITY, HEAD_AT)
