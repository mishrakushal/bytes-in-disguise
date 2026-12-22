"""Christmas lights: a house at night with strings of bulbs. The bulb colours are the data.

MP4, 960x540, 30 fps. Every bulb takes one of eight states (off and seven colours, 3 bits) and
changes it once every HOLD video frames: one such step is a symbol. Each bulb changes at its own
fixed moment in the first STAGGER frames, the index bulbs last. So when a new index appears, every
bulb has settled. The first SETTLED frames of an index are averaged, and lost symbols become
erasures. The scene and the bulb positions are fixed drawings. In each symbol the first bulbs
spell its index and a quarter of the protect() header (both Reed-Solomon protected), the others
one chunk of the protected stream.
"""

import math
import random
import subprocess
from collections.abc import Iterator
from functools import cache
from pathlib import Path

import numpy as np
import reedsolo
from numpy.typing import NDArray
from PIL import Image, ImageDraw

from cds.ecc import STREAM_HEADER, protect, recover, stream_length
from cds.frame import DecodeError

Floats = NDArray[np.float32]

WIDTH, HEIGHT = 960, 540
RADIUS, HALO, SPACING = 4.6, 8.0, 13.0  # pixels
HOLD = 10
STAGGER = 5  # frames over which the bulbs change, one after another
SETTLED = 4  # frames of a symbol that are read, counted from when its index appears
CRF = 40
PARITY = 0.08
SLICE = STREAM_HEADER // 4
META = reedsolo.RSCodec(8)
META_BYTES = 2 + SLICE + 8
COLOURS = (  # off, red, green, blue, yellow, magenta, cyan, white
    (70, 62, 58),
    (255, 30, 30),
    (20, 225, 40),
    (40, 70, 255),
    (255, 220, 0),
    (255, 40, 230),
    (0, 225, 255),
    (255, 255, 255),
)


def _yuv(rgb: NDArray[np.float32]) -> Floats:
    matrix = np.array(
        [[0.257, 0.504, 0.098], [-0.148, -0.291, 0.439], [0.439, -0.368, -0.071]], np.float32
    )
    return np.asarray(rgb @ matrix.T + np.array([16, 128, 128], np.float32), np.float32)


PALETTE = _yuv(np.array(COLOURS, np.float32))

# ---------------------------------------------------------------- the drawing

Point = tuple[float, float]
WINDOWS = [(x, y, 74, 62) for y in (270, 385) for x in (225, 345, 545, 665)]
DOOR = (452, 385, 60, 112)
TREES = ((88, 150, 505, 80), (872, 190, 505, 74))  # centre, top, bottom, half width


def _box(x: float, y: float, w: float, h: float) -> list[Point]:
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)]


def _sag(a: Point, b: Point, drop: float) -> list[Point]:
    return [
        (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u + drop * 4 * u * (1 - u))
        for u in (i / 16 for i in range(17))
    ]


def _strings() -> list[list[Point]]:
    """The wires, most important first. Bulbs go along them wherever there is room."""
    lines: list[list[Point]] = [
        [(170, 232), (480, 72), (790, 232)],  # roof
        [(170, 249), (790, 249)],  # eaves
        [(196, 232), (480, 90), (764, 232), (196, 232)],
        _box(*DOOR),
        *(_box(x - 9, y - 9, w + 18, h + 18) for x, y, w, h in WINDOWS),
        [(196, 253), (196, 500)],
        [(764, 253), (764, 500)],
        _box(606, 88, 46, 62),  # chimney
        [(196, 366), (764, 366)],
    ]
    for x, top, bottom, half in TREES:
        for i in range(1, 12):
            y = top + (bottom - top - 20) * i / 11
            w = half * i / 11 + 8
            lines.append(_sag((x - w, y), (x + w, y + 8), 12))
    for x in range(0, 960, 120):
        lines.append(_sag((x, 508), (x + 120, 508), 16))  # fence
        lines.append(_sag((x, 14), (x + 120, 14), 26))  # across the top of the picture
        lines.append(_sag((x + 60, 52), (x + 180, 52), 22))
    lines += [_sag((0, 100), (170, 232), 25), _sag((790, 232), (960, 100), 25)]
    for y in (195, 215):
        lines.append(_sag((390, y), (570, y), 8))  # gable
    lines.append(_sag((322, 150 + 20), (638, 150 + 20), 10))
    for y in (351, 478):
        lines += [_sag((x, y), (x + 95, y), 9) for x in range(195, 750, 95)]
    return lines


@cache
def _bulbs() -> NDArray[np.int64]:
    """(x, y) of every bulb, in reading order along the wires."""
    found: list[tuple[int, int]] = []
    for line in _strings():
        for a, b in zip(line, line[1:], strict=False):
            steps = max(1, int(math.dist(a, b)))
            for i in range(steps + 1):
                x = round((a[0] + (b[0] - a[0]) * i / steps) / 2) * 2
                y = round((a[1] + (b[1] - a[1]) * i / steps) / 2) * 2
                inside = 8 <= x <= WIDTH - 8 and 8 <= y <= HEIGHT - 8
                if inside and all((x - p) ** 2 + (y - q) ** 2 >= SPACING**2 for p, q in found):
                    found.append((x, y))
    return np.array(found, np.int64)


def _background() -> NDArray[np.float32]:
    """The still scene, (HEIGHT, WIDTH, YUV)."""
    image = Image.new("RGB", (WIDTH, HEIGHT))
    draw = ImageDraw.Draw(image)
    for y in range(HEIGHT):
        draw.line([(0, y), (WIDTH, y)], fill=(8 + y // 40, 12 + y // 30, 34 + y // 16))
    rng = random.Random("snow and stars")
    for _ in range(90):
        x, y = rng.randrange(WIDTH), rng.randrange(150)
        draw.point((x, y), fill=(190, 190, 210))
    draw.ellipse((716, 70, 756, 110), fill=(232, 230, 200))  # moon
    draw.ellipse((-300, 470, 560, 700), fill=(196, 206, 228))  # snow banks
    draw.ellipse((260, 476, 1300, 720), fill=(208, 218, 238))
    draw.rectangle((606, 88, 652, 180), fill=(96, 48, 44))  # chimney
    draw.rectangle((600, 82, 658, 92), fill=(226, 232, 244))
    draw.rectangle((190, 240, 770, 500), fill=(92, 56, 50))  # walls
    draw.polygon([(190, 240), (480, 90), (770, 240)], fill=(78, 46, 44))
    draw.line([(166, 236), (480, 74), (794, 236)], fill=(132, 148, 188), width=16, joint="curve")
    draw.rectangle((170, 236, 790, 246), fill=(132, 148, 188))  # snow on the eaves
    for x, y, w, h in WINDOWS:
        draw.rectangle((x, y, x + w, y + h), fill=(214, 160, 74), outline=(50, 30, 24), width=4)
        draw.line([(x + w // 2, y), (x + w // 2, y + h)], fill=(50, 30, 24), width=4)
        draw.line([(x, y + h // 2), (x + w, y + h // 2)], fill=(50, 30, 24), width=4)
        draw.rectangle((x - 4, y + h, x + w + 4, y + h + 5), fill=(228, 234, 246))
    x, y, w, h = DOOR
    draw.rectangle((x, y, x + w, y + h), fill=(48, 88, 56), outline=(30, 20, 18), width=4)
    draw.ellipse((x + w - 16, y + h // 2, x + w - 9, y + h // 2 + 7), fill=(220, 180, 70))
    for x, top, bottom, half in TREES:
        draw.rectangle((x - 8, bottom - 12, x + 8, bottom + 8), fill=(66, 44, 30))
        for i in range(4):
            high = top + (bottom - top) * i / 6
            low = top + (bottom - top) * (i + 3) / 6
            wide = half * (i + 3) / 6 + 8
            draw.polygon([(x, high), (x - wide, low), (x + wide, low)], fill=(20, 68, 42))
    for line in _strings():
        draw.line(line, fill=(30, 36, 34), width=1)
    return _yuv(np.asarray(image, np.float32))


@cache
def _sprites(
    scale: int,
) -> tuple[NDArray[np.int64], NDArray[np.int64], Floats, Floats]:
    """(pixel, bulb, weight of the colour, distance) for every bulb pixel of a plane."""
    reach = int(HALO / scale) + 1
    dy, dx = np.mgrid[-reach : reach + 1, -reach : reach + 1]
    offset = 0.5 / scale - 0.5  # a chroma sample sits between two luma pixels
    centre = _bulbs() / scale + offset
    base = np.rint(centre).astype(np.int64)
    px = base[:, 0, None] + dx.ravel()
    py = base[:, 1, None] + dy.ravel()
    far = np.hypot(px - centre[:, 0, None], py - centre[:, 1, None]) * scale
    weight = np.where(far <= RADIUS, 1.0, 0.55 * np.clip((HALO - far) / (HALO - RADIUS), 0, 1))
    keep = (weight > 0) & (px >= 0) & (py >= 0) & (px < WIDTH // scale) & (py < HEIGHT // scale)
    bulb = np.broadcast_to(np.arange(len(base))[:, None], px.shape)
    return (
        (py * (WIDTH // scale) + px)[keep],
        bulb[keep],
        weight[keep].astype(np.float32),
        far[keep].astype(np.float32),
    )


# ---------------------------------------------------------------- video


def _capacity() -> int:
    """Stream bytes in one symbol."""
    return len(_bulbs()) * 3 // 8


def _symbols(data: bytes) -> Iterator[NDArray[np.int64]]:
    """The state of every bulb, one array per symbol."""
    coded = protect(data, PARITY)
    step = _capacity() - META_BYTES
    order = np.array([0, 1, 3, 2, 6, 7, 5, 4])  # Gray code along the palette
    # The header is cut in four, so even a tiny payload needs four symbols.
    for index in range(max(4, -(-len(coded) // step))):
        at = index * step
        part = index % 4 * SLICE
        meta = META.encode(index.to_bytes(2, "big") + coded[part : part + SLICE])
        chunk = bytes(meta) + coded[at : at + step]
        # Filler after the end of the stream still twinkles.
        chunk += random.Random(index).randbytes(_capacity() - len(chunk))
        bits = np.zeros(len(_bulbs()) * 3, np.uint8)
        bits[: len(chunk) * 8] = np.unpackbits(np.frombuffer(chunk, np.uint8))
        yield order[bits.reshape(-1, 3) @ np.array([4, 2, 1])]


def _planes(data: bytes) -> Iterator[bytes]:
    scene = _background()
    still = [scene[..., 0], *(scene[1::2, 1::2, c] for c in (1, 2))]
    planes = [np.rint(p).astype(np.uint8).ravel() for p in still]
    sprites = [_sprites(1), _sprites(2), _sprites(2)]

    def draw(states: NDArray[np.int64]) -> bytes:
        colour = PALETTE[states]
        for channel, (plane, base, (pixel, bulb, weight, far)) in enumerate(
            zip(planes, still, sprites, strict=True)
        ):
            under = base.ravel()[pixel]
            value = under + weight * (colour[bulb, channel] - under)
            if channel == 0:
                value += np.where(far < 2, 18, 0)  # the glint on the glass
            plane[pixel] = np.clip(np.rint(value), 0, 255)
        return b"".join(p.tobytes() for p in planes)

    rng = random.Random("twinkle")
    delay = np.array([rng.randrange(STAGGER) for _ in _bulbs()])
    delay[: -(-META_BYTES * 8 // 3)] = STAGGER - 1  # the index changes last
    old = None
    for new in _symbols(data):
        before = new if old is None else old
        for k in range(HOLD):
            if k < STAGGER:
                frame = draw(np.where(delay <= k, new, before))
            yield frame
        old = new


def encode(data: bytes, out: Path) -> None:
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
    cmd += ["-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", f"{WIDTH}x{HEIGHT}", "-r", "30"]
    cmd += ["-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", str(CRF), "-bf", "0"]
    cmd += ["-g", "900", "-threads", "2", "-flags:v", "+bitexact", "-fflags", "+bitexact"]
    cmd += ["-bsf:v", "filter_units=remove_types=6", str(out)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as process:
        assert process.stdin
        for frame in _planes(data):
            process.stdin.write(frame)
    if process.returncode:
        raise OSError("ffmpeg could not write the video")


def _read(src: Path) -> Iterator[Floats]:
    """(bulb, YUV) of every frame, measured at the middle of each bulb."""
    cores = []
    for scale in (1, 2):
        pixel, bulb, _, far = _sprites(scale)
        core = far <= (RADIUS - 1.5 if scale == 1 else RADIUS - 1)
        cores.append((pixel[core], bulb[core], np.bincount(bulb[core], minlength=len(_bulbs()))))
    luma, chroma = WIDTH * HEIGHT, WIDTH * HEIGHT // 4
    cmd = ["ffmpeg", "-loglevel", "quiet", "-nostdin", "-i", str(src)]
    cmd += ["-fps_mode", "passthrough", "-vf", f"scale={WIDTH}:{HEIGHT}:flags=bilinear"]
    cmd += ["-pix_fmt", "yuv420p", "-f", "rawvideo", "-"]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as process:
        assert process.stdout
        while len(raw := process.stdout.read(luma + 2 * chroma)) == luma + 2 * chroma:
            flat = np.frombuffer(raw, np.uint8)
            values = []
            for start, (pixel, bulb, count) in zip(
                (0, luma, luma + chroma), (cores[0], cores[1], cores[1]), strict=True
            ):
                values.append(np.bincount(bulb, flat[start:][pixel]) / count)
            yield np.stack(values, axis=1).astype(np.float32)


def _bytes(seen: Floats) -> bytes:
    """Nearest colour of every bulb. The colours are first re-measured from this picture."""
    weight = np.array([1.0, 1.4, 1.4], np.float32)
    centre = PALETTE
    for _ in range(2):
        states = (((seen[:, None] - centre[None]) * weight) ** 2).sum(axis=2).argmin(axis=1)
        centre = np.stack(
            [
                seen[states == s].mean(axis=0) if np.count_nonzero(states == s) > 8 else PALETTE[s]
                for s in range(8)
            ]
        )
    code = np.array([0, 1, 3, 2, 7, 6, 4, 5], np.uint8)[states]  # undo the Gray order
    bits = np.stack([code >> 2 & 1, code >> 1 & 1, code & 1], axis=1)
    return np.packbits(bits.ravel()[: _capacity() * 8]).tobytes()


def decode(src: Path) -> bytes:
    found: dict[int, tuple[Floats, int]] = {}
    heads: list[list[bytes]] = [[], [], [], []]
    for values in _read(src):
        try:
            message = bytes(META.decode(_bytes(values)[:META_BYTES])[0])
        except reedsolo.ReedSolomonError:
            continue
        index = int.from_bytes(message[:2], "big")
        total, copies = found.get(index, (np.float32(0), 0))
        if copies == SETTLED:  # later frames may already show bulbs of the next symbol
            continue
        found[index] = total + values, copies + 1
        heads[index % 4].append(message[2:])
    if not all(heads):
        raise DecodeError("no complete header found")
    head = b"".join(max(set(part), key=part.count) for part in heads)
    step = _capacity() - META_BYTES
    count = -(-stream_length(head, PARITY) // step)
    if count > 2 * len(found) + 2:
        raise DecodeError("too many symbols are missing")
    stream = bytearray(count * step)
    erased: list[int] = []
    for index in range(count):
        if index in found:
            total, copies = found[index]
            stream[index * step : (index + 1) * step] = _bytes(total / np.float32(copies))[
                META_BYTES:
            ]
        else:
            erased += range(index * step, (index + 1) * step)
    stream[:STREAM_HEADER] = head
    return recover(bytes(stream), PARITY, [i for i in erased if i >= STREAM_HEADER])
