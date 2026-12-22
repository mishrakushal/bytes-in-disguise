"""Multi-tone modem: the data is the phase step of 289 carriers from one symbol to the next.

WAV, 32 kHz, 8-bit mono: 0.6 s of silence, a sync chirp, a reference symbol, then OFDM symbols
with a cyclic guard. The 24 header bytes of protect() are sent a second time, HEAD_AT bytes in.
"""

import hashlib
import wave
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from cds.ecc import STREAM_HEADER, protect, recover
from cds.frame import DecodeError

RATE = 32_000
FFT, GUARD = 1024, 128
BINS = np.arange(16, 305)  # 500 Hz to 9.5 kHz
BITS = 3  # per carrier and symbol: 8 phase steps
LEVEL = 32.0  # RMS of the 8-bit signal
LEAD = int(0.6 * RATE)
CHIRP_LEN = RATE // 10
_t = np.arange(CHIRP_LEN) / RATE
CHIRP = np.sin(2 * np.pi * (1000 * _t + 30_000 * _t**2)) * np.hanning(CHIRP_LEN) ** 0.25
PARITY = 0.35  # AAC 96k needs it on the shortest carriers
HEAD_AT = 1000  # byte position of the second header
SHIFT = 101  # carrier rotation per symbol, so that a weak carrier hits changing codewords


def write_wav(out: Path, samples: NDArray[np.float32]) -> None:
    """samples are around 0, full scale 127."""
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(1)
        w.setframerate(RATE)
        w.writeframes(np.clip(np.rint(samples) + 128, 0, 255).astype(np.uint8).tobytes())


def read_wav(src: Path) -> NDArray[np.float32]:
    with wave.open(str(src)) as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (RATE, 1, 1):
            raise DecodeError("not a 32 kHz 8-bit mono carrier")
        raw = w.readframes(w.getnframes())
    return np.frombuffer(raw, np.uint8).astype(np.float32) - 128


def find_sync(x: NDArray[np.float32], chirp: NDArray[np.float64]) -> int:
    """Position of the first sample after the chirp, searched in the first 3 seconds."""
    head = x[: 3 * RATE]
    if len(head) < len(chirp):
        raise DecodeError("recording is too short")
    size = 1 << (len(head) + len(chirp)).bit_length()
    match = np.fft.irfft(np.fft.rfft(head, size) * np.conj(np.fft.rfft(chirp, size)), size)
    return int(np.argmax(match[: len(head) - len(chirp) + 1])) + len(chirp)


def add_header_copy(coded: bytes, at: int = HEAD_AT) -> bytes:
    body = coded[STREAM_HEADER:]
    if len(body) < at:
        body += hashlib.shake_256(b"modem/pad").digest(at - len(body))
    cut = at - STREAM_HEADER
    return coded[:STREAM_HEADER] + body[:cut] + coded[:STREAM_HEADER] + body[cut:]


def recover_either(raw: bytes, parity: float, at: int = HEAD_AT) -> bytes:
    """recover() with the first header, then with the second."""
    copy = raw[at : at + STREAM_HEADER]
    body = raw[STREAM_HEADER:at] + raw[at + STREAM_HEADER :]
    try:
        return recover(raw[:STREAM_HEADER] + body, parity)
    except DecodeError:
        return recover(copy + body, parity)


def _carriers(symbols: int) -> NDArray[np.int64]:
    """For every symbol, the carrier index of each group of bits."""
    return (np.arange(len(BINS)) + SHIFT * np.arange(symbols)[:, None]) % len(BINS)


def _reference() -> NDArray[np.floating]:
    raw = np.frombuffer(hashlib.shake_256(b"modem/reference").digest(len(BINS)), np.uint8)
    return raw * (2 * np.pi / 256)


def encode(data: bytes, out: Path) -> None:
    bits = np.unpackbits(np.frombuffer(add_header_copy(protect(data, PARITY)), np.uint8))
    per_symbol = len(BINS) * BITS
    count = -(-len(bits) // per_symbol)
    groups = np.resize(bits, count * per_symbol).reshape(count, len(BINS), BITS)
    gray = groups @ (1 << np.arange(BITS)[::-1])
    step = gray.copy()  # Gray code to binary: neighbouring phases differ in one bit
    for shift in range(1, BITS):
        step ^= gray >> shift
    turns = np.empty_like(step)
    np.put_along_axis(turns, _carriers(count), step, axis=1)
    phase = np.vstack([_reference(), turns * (2 * np.pi / 2**BITS)]).cumsum(axis=0)
    scale = LEVEL * FFT / np.sqrt(2 * len(BINS))
    parts = [np.zeros(LEAD, np.float32), (LEVEL * 1.4 * CHIRP).astype(np.float32)]
    for at in range(0, len(phase), 512):
        spectrum = np.zeros((len(phase[at : at + 512]), FFT // 2 + 1), np.complex128)
        spectrum[:, BINS] = scale * np.exp(1j * phase[at : at + 512])
        wave_ = np.fft.irfft(spectrum, FFT).astype(np.float32)
        parts.append(np.hstack([wave_[:, -GUARD:], wave_]).ravel())
    parts.append(np.zeros(RATE // 10, np.float32))
    write_wav(out, np.concatenate(parts))


def decode(src: Path) -> bytes:
    x = read_wav(src)
    # The window starts a little inside the guard: a fixed offset cancels in the phase steps.
    start = find_sync(x, CHIRP) + GUARD - 32
    count = (len(x) - start) // (FFT + GUARD)
    if count < 2:
        raise DecodeError("no symbols found")
    frames = np.lib.stride_tricks.sliding_window_view(x[start:], FFT)[:: FFT + GUARD][:count]
    spectrum = np.vstack(
        [np.fft.rfft(frames[at : at + 512])[:, BINS] for at in range(0, count, 512)]
    )
    turns = np.angle(spectrum[1:] * np.conj(spectrum[:-1])) / (2 * np.pi / 2**BITS)
    step = np.rint(turns).astype(np.int64) % 2**BITS
    step = np.take_along_axis(step, _carriers(count - 1), axis=1)
    gray = step ^ (step >> 1)
    bits = (gray[:, :, None] >> np.arange(BITS)[::-1]) & 1
    return recover_either(np.packbits(bits.astype(np.uint8)).tobytes(), PARITY)
