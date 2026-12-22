"""Pixel-grid video: every data frame is a grid of cells with four grey levels (2 bits).

A data frame holds its own index and a copy of the stream header (both Reed-Solomon
protected), then one chunk of the protected stream. Each data frame is shown twice, so the
24 fps conversion cannot remove it. A lost data frame becomes erasures.

The ffmpeg pipe helpers here are shared with color_blinks and morse_blinks.
"""

import subprocess
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

import numpy as np
import reedsolo
from numpy.typing import NDArray

from cds.ecc import STREAM_HEADER, protect, recover, stream_length
from cds.frame import DecodeError

Plane = NDArray[np.uint8]

WIDTH, HEIGHT = 640, 352
CELL = 4  # pixels
ACROSS, DOWN = WIDTH // CELL, HEIGHT // CELL
LEVELS = np.array([16, 89, 162, 235], np.uint8)  # luma of the four cell values
FRAME_BYTES = ACROSS * DOWN // 4
CRF = 30
HOLD = 2  # video frames per data frame
PARITY = 0.24
META = reedsolo.RSCodec(12)
META_BYTES = 2 + STREAM_HEADER + 12


def write_video(
    frames: Iterable[tuple[Plane, Plane, Plane]], out: Path, width: int, height: int, crf: int
) -> None:
    """Encode (Y, U, V) frames, chroma at half size, as a 30 fps H.264 file."""
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
    cmd += ["-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", f"{width}x{height}", "-r", "30"]
    cmd += ["-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", str(crf), "-bf", "0"]
    cmd += ["-g", "600", "-threads", "4", "-flags:v", "+bitexact", "-fflags", "+bitexact"]
    cmd += ["-bsf:v", "filter_units=remove_types=6", str(out)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as process:
        assert process.stdin
        for planes in frames:
            for plane in planes:
                process.stdin.write(plane.tobytes())
    if process.returncode:
        raise OSError("ffmpeg could not write the video")


def read_video(src: Path, width: int, height: int) -> Iterator[tuple[Plane, Plane, Plane]]:
    """Yield every frame scaled to width x height (chroma at half of that)."""
    cmd = ["ffmpeg", "-loglevel", "quiet", "-nostdin", "-i", str(src)]
    cmd += ["-fps_mode", "passthrough", "-vf", f"scale={width}:{height}:flags=area"]
    cmd += ["-pix_fmt", "yuv420p", "-f", "rawvideo", "-"]
    luma, chroma = width * height, width * height // 4
    shape = (height // 2, width // 2)
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as process:
        assert process.stdout
        while len(raw := process.stdout.read(luma + 2 * chroma)) == luma + 2 * chroma:
            flat = np.frombuffer(raw, np.uint8)
            y = flat[:luma].reshape(height, width)
            u = flat[luma : luma + chroma].reshape(shape)
            yield y, u, flat[luma + chroma :].reshape(shape)


def round_lamps(levels: Plane, size: int) -> Plane:
    """Draw one size x size lamp per value, with dark corners so that it looks round."""
    dark = np.zeros((size, size), bool)
    for row, col in ((0, 0), (0, 1), (1, 0)):
        dark[[row, row, -1 - row, -1 - row], [col, -1 - col, col, -1 - col]] = True
    plane = levels.repeat(size, 0).repeat(size, 1)
    return np.where(np.tile(dark, levels.shape), 16, plane).astype(np.uint8)


def block_mean(plane: Plane, size: int, margin: int = 0) -> NDArray[np.float32]:
    """Mean of every size x size block, without a margin at each block edge."""
    rows, cols = plane.shape[0] // size, plane.shape[1] // size
    blocks = plane.reshape(rows, size, cols, size)
    inner = blocks[:, margin : size - margin, :, margin : size - margin]
    return np.asarray(inner.mean(axis=(1, 3), dtype=np.float32))


def pairs(data: bytes) -> NDArray[np.uint8]:
    """Two bits per symbol, as a level 0..3 in Gray order: a small error flips one bit."""
    bits = np.unpackbits(np.frombuffer(data, np.uint8)).reshape(-1, 2)
    gray: NDArray[np.uint8] = np.array([0, 1, 3, 2], np.uint8)[bits[:, 0] * 2 + bits[:, 1]]
    return gray


def unpairs(values: NDArray[np.floating], low: int, step: int) -> NDArray[np.uint8]:
    """Nearest level of each measured value, back to two bits per symbol."""
    level = np.clip(np.rint((values - low) / step), 0, 3).astype(np.uint8)
    code = level ^ (level >> 1)
    return np.stack([code >> 1, code & 1], axis=-1)


def data_frames(data: bytes, size: int, parity: float) -> Iterator[bytes]:
    """Cut the protected stream into frames of size bytes: index, header copy, chunk."""
    coded = protect(data, parity)
    step = size - META_BYTES
    for index, at in enumerate(range(0, len(coded), step)):
        meta = META.encode(index.to_bytes(2, "big") + coded[:STREAM_HEADER])
        yield (bytes(meta) + coded[at : at + step]).ljust(size, b"\0")


def join_frames(
    seen: Iterable[NDArray[np.float32]],
    read: Callable[[NDArray[np.float32]], bytes],
    size: int,
    parity: float,
) -> bytes:
    """Undo data_frames(). seen holds the measured symbols of every video frame.

    Copies of one data frame are averaged before read() turns them into bytes.
    """
    found: dict[int, tuple[NDArray[np.float32], int]] = {}
    heads: list[bytes] = []
    for values in seen:
        try:
            message = bytes(META.decode(read(values)[:META_BYTES])[0])
        except reedsolo.ReedSolomonError:
            continue
        index = int.from_bytes(message[:2], "big")
        total, copies = found.get(index, (0, 0))
        found[index] = total + values, copies + 1
        heads.append(message[2:])
    if not heads:
        raise DecodeError("no data frame found")
    head = max(set(heads), key=heads.count)
    step = size - META_BYTES
    count = -(-stream_length(head, parity) // step)
    if count > 2 * len(found) + 2:
        raise DecodeError("too many frames are missing")
    stream = bytearray(count * step)
    erased: list[int] = []
    for index in range(count):
        if index in found:
            total, copies = found[index]
            mean = total / np.float32(copies)
            stream[index * step : (index + 1) * step] = read(mean)[META_BYTES:]
        else:
            erased += range(index * step, (index + 1) * step)
    stream[:STREAM_HEADER] = head
    return recover(bytes(stream), parity, [i for i in erased if i >= STREAM_HEADER])


def _frames(data: bytes) -> Iterator[tuple[Plane, Plane, Plane]]:
    grey = np.full((HEIGHT // 2, WIDTH // 2), 128, np.uint8)
    for frame in data_frames(data, FRAME_BYTES, PARITY):
        cells = LEVELS[pairs(frame)].reshape(DOWN, ACROSS)
        y = cells.repeat(CELL, 0).repeat(CELL, 1)
        for _ in range(HOLD):
            yield y, grey, grey


def encode(data: bytes, out: Path) -> None:
    write_video(_frames(data), out, WIDTH, HEIGHT, CRF)


def _bytes(cells: NDArray[np.float32]) -> bytes:
    # Blur and compression pull the outer levels inwards, so read with a narrower scale.
    return np.packbits(unpairs(cells, 31, 63)).tobytes()


def decode(src: Path) -> bytes:
    frames = read_video(src, WIDTH // 2, HEIGHT // 2)
    seen = (block_mean(y, CELL // 2).ravel() for y, _, _ in frames)
    return join_frames(seen, _bytes, FRAME_BYTES, PARITY)
