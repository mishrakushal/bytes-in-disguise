"""Letter traces for the methods that store one byte stream (cds.ecc.protect)."""

import io
import subprocess
from collections.abc import Callable, Iterable
from itertools import islice
from pathlib import Path

import numpy as np
import reedsolo
from numpy.typing import NDArray
from PIL import Image, ImageDraw, ImageFont

from cds.methods import (
    bird_song,
    christmas_lights,
    color_blinks,
    landscape,
    melody,
    mesh,
    modem,
    morse_blinks,
    pixel_grid,
    pixel_video,
    star_map,
    weather_log,
)
from dashboard.trace import (
    Letter,
    Piece,
    Symbol,
    Trace,
    Tracer,
    coded_bytes,
    picture,
    stream_places,
    unit_places,
)

DARK, PALE, DIM = "#181915", "#f8f8f2", "#75715e"
Coded = list[tuple[int, Letter]]


def _trace(rule: str, pieces: list[Piece], coded: Coded) -> Trace:
    return Trace(kind="bits", rule=rule, pieces=pieces, letters=[x for _, x in coded], units=[])


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    return ImageFont.load_default(size)


def _crop(
    boxes: Iterable[tuple[int, int, int, int]], size: tuple[int, int], margin: int
) -> tuple[int, int, int, int]:
    """The smallest part of a picture that holds all boxes (x, y, w, h), with a margin."""
    x, y, w, h = zip(*boxes, strict=True)
    right = max(a + b for a, b in zip(x, w, strict=True))
    low = max(a + b for a, b in zip(y, h, strict=True))
    return (
        max(0, min(x) - margin),
        max(0, min(y) - margin),
        min(size[0], right + margin),
        min(size[1], low + margin),
    )


def _enlarge(
    image: Image.Image, spots: dict[int, tuple[int, int, int, int]], margin: int, zoom: int
) -> tuple[Image.Image, dict[int, list[float]]]:
    """Cut out the part with all spots, enlarge it, and move the spots with it."""
    box = _crop(spots.values(), image.size, margin)
    part = image.crop(box)
    big = part.resize((part.width * zoom, part.height * zoom), Image.Resampling.NEAREST)
    moved = {
        n: [(x - box[0]) * zoom, (y - box[1]) * zoom, w * zoom, h * zoom]
        for n, (x, y, w, h) in spots.items()
    }
    return big, {n: [float(v) for v in at] for n, at in moved.items()}


def _groups(at: int, size: int) -> list[tuple[int, list[int | None]]]:
    """The groups of size stream bits that hold the byte at: (group, places)."""
    return [
        (group, stream_places(group * size, size, at))
        for group in range(8 * at // size, (8 * at + 7) // size + 1)
    ]


# ---------------------------------------------------------------- image


def _pixel_grid(path: Path, data: bytes) -> Trace:
    image = Image.open(path / "grid.png").convert("L")
    pixels = np.asarray(image)
    cell = pixel_grid.CELL
    # The black frame starts after the white margin.
    edge = int(np.flatnonzero((pixels < 128).mean(axis=1) > 0.5)[0]) // cell
    left = edge + pixel_grid.BORDER
    side = image.width // cell - 2 * left
    coded = coded_bytes(data)
    spots = {
        n: ((left + n % side) * cell, (left + 1 + n // side) * cell, cell, cell)
        for at, _ in coded
        for n in range(8 * at, 8 * at + 8)
    }
    big, places = _enlarge(image, spots, 3 * cell, 4)
    for at, letter in coded:
        letter["where"] = f"Row {8 * at // side + 1}, from cell {8 * at % side + 1}"
        for n, place in _groups(at, 1):
            x, y = spots[n][:2]
            bit = int(pixels[y + cell // 2, x + cell // 2] > 128)
            letter["symbols"].append(
                Symbol(
                    text="white" if bit else "black",
                    at=[0, *places[n]],
                    bits=str(bit),
                    places=place,
                )
            )
    return _trace(
        "Each cell holds one bit: white is 1 and black is 0.",
        [picture(big.convert("1"), "A part of the pixel grid, enlarged")],
        coded,
    )


def _landscape(path: Path, data: bytes) -> Trace:
    first = min(path.iterdir())
    image = Image.open(first).convert("RGB")
    bits, _ = landscape._read(first)
    pixels = np.asarray(image, np.float64)
    size = landscape.BLOCK
    # The mat is as wide as in dashboard.examples.painting: the smallest one that fits.
    mat = next(
        m
        for m in range(size, 200, size)
        if (image.height - 2 * m) % (2 * size) == 0 and m >= 0.03 * (image.width - 2 * m) + 2 * size
    )
    cols = (image.width - 2 * mat) // size
    coded = coded_bytes(data)
    spots = {
        n: (mat + n % cols * size, mat + n // cols * size, size, size)
        for at, _ in coded
        for n, _ in _groups(at, 3)
    }
    inner = pixels[mat:-mat, mat:-mat]
    high, wide = inner.shape[0] // size, inner.shape[1] // size
    mean = inner.reshape(high, size, wide, size, 3).mean(axis=(1, 3))
    flat = mean.repeat(size, axis=0).repeat(size, axis=1)
    strong = pixels.copy()
    strong[mat:-mat, mat:-mat] = np.clip(flat + 8 * (inner - flat), 0, 255)
    plain, places = _enlarge(image, spots, 2 * size, 5)
    loud, _ = _enlarge(Image.fromarray(strong.astype(np.uint8)), spots, 2 * size, 5)
    for at, letter in coded:
        letter["where"] = f"Picture 1, from block {8 * at // 3 + 1}"
        for n, place in _groups(at, 3):
            left, top, slant = (int(b) for b in bits[3 * n : 3 * n + 3])
            tone = ("lighter", "darker")
            letter["symbols"].append(
                Symbol(
                    text=f"left side {tone[left]}, top {tone[top]}, falling diagonal {tone[slant]}",
                    at=[1, *places[n]],
                    bits=f"{left}{top}{slant}",
                    places=place,
                )
            )
    return _trace(
        "Each block of 8 by 8 pixels holds three bits. Is the left side lighter than the right? "
        "Is the top lighter than the bottom? Is the falling diagonal lighter than the other one? "
        "Each yes is 0 and each no is 1.",
        [
            picture(plain, "A small part of the painting, enlarged"),
            picture(
                loud, "The same part, with the shading of each block made eight times stronger"
            ),
        ],
        coded,
    )


# ---------------------------------------------------------------- video


def _still(path: Path, number: int) -> Image.Image:
    data = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-i", str(path), "-vf", f"select=eq(n\\,{number})"]
        + ["-frames:v", "1", "-c:v", "png", "-f", "image2pipe", "-"],
        capture_output=True,
        check=True,
    ).stdout
    return Image.open(io.BytesIO(data)).convert("RGB")


def _lamps(
    path: Path,
    coded: Coded,
    seen: Iterable[NDArray[np.float32]],
    read: Callable[[NDArray[np.float32]], bytes],
    across: int,
    size: int,
    names: tuple[str, ...],
) -> Piece:
    """Symbols of two bits, for the first data frame of the two grid videos."""
    bits = np.unpackbits(np.frombuffer(read(np.mean(list(seen), axis=0)), np.uint8))
    skip = 4 * pixel_video.META_BYTES
    spots = {
        n: ((n + skip) % across * size, (n + skip) // across * size, size, size)
        for at, _ in coded
        for n, _ in _groups(at, 2)
    }
    big, places = _enlarge(_still(path, 0), spots, 2 * size, 96 // size)
    for at, letter in coded:
        cell = 4 * at + skip
        letter["where"] = f"First data frame, row {cell // across + 1}, column {cell % across + 1}"
        for n, place in _groups(at, 2):
            high, low = (int(b) for b in bits[2 * (n + skip) : 2 * (n + skip) + 2])
            letter["symbols"].append(
                Symbol(
                    text=names[2 * high + low],
                    at=[0, *places[n]],
                    bits=f"{high}{low}",
                    places=place,
                )
            )
    return picture(big, "A part of the first video frame, enlarged", "JPEG")


def _pixel_video(path: Path, data: bytes) -> Trace:
    coded = coded_bytes(data)
    frames = pixel_video.read_video(path, pixel_video.WIDTH // 2, pixel_video.HEIGHT // 2)
    cell = pixel_video.CELL
    seen = (pixel_video.block_mean(y, cell // 2).ravel() for y, _, _ in frames)
    names = ("black", "dark gray", "white", "light gray")  # Gray code: 00 01 11 10
    piece = _lamps(
        path,
        coded,
        islice(seen, pixel_video.HOLD),
        pixel_video._bytes,
        pixel_video.ACROSS,
        cell,
        names,
    )
    return _trace(
        "Each cell holds two bits: black is 00, dark gray is 01, light gray is 11 and white is 10.",
        [piece],
        coded,
    )


def _color_blinks(path: Path, data: bytes) -> Trace:
    coded = coded_bytes(data)
    size = color_blinks.LAMP
    frames = pixel_video.read_video(path, color_blinks.WIDTH // 2, color_blinks.HEIGHT // 2)
    seen = (
        np.concatenate(
            [
                pixel_video.block_mean(y, size // 2, 1).ravel(),
                pixel_video.block_mean(u, size // 4).ravel(),
                pixel_video.block_mean(v, size // 4).ravel(),
            ]
        )
        for y, u, v in frames
    )
    names = ("dark", "rather dark", "bright", "rather bright")
    piece = _lamps(
        path,
        coded,
        islice(seen, color_blinks.HOLD),
        color_blinks._bytes,
        color_blinks.ACROSS,
        size,
        names,
    )
    return _trace(
        "Each lamp holds six bits: two in its brightness and four in its color. "
        "The brightness of all lamps comes first, and these letters are there. "
        "From dark to bright, the four levels are 00, 01, 11 and 10.",
        [piece],
        coded,
    )


def _christmas_lights(path: Path, data: bytes) -> Trace:
    lights = christmas_lights
    coded = coded_bytes(data)
    step = lights._capacity() - lights.META_BYTES
    index = coded[0][0] // step
    assert coded[-1][0] // step == index
    total, copies, last = np.zeros((len(lights._bulbs()), 3), np.float32), 0, 0
    for number, values in enumerate(lights._read(path)):
        try:
            head = bytes(lights.META.decode(lights._bytes(values)[: lights.META_BYTES])[0])
        except reedsolo.ReedSolomonError:
            continue
        if int.from_bytes(head[:2], "big") == index:
            total, copies, last = total + values, copies + 1, number
            if copies == lights.SETTLED:
                break
    bits = np.unpackbits(np.frombuffer(lights._bytes(total / np.float32(copies)), np.uint8))
    names = ("off", "red", "green", "blue", "yellow", "magenta", "cyan", "white")
    order = [0, 1, 3, 2, 6, 7, 5, 4]
    skip = lights.META_BYTES - index * step
    half = int(lights.RADIUS) + 1
    bulbs = lights._bulbs().tolist()
    spots = {
        n: (bulbs[n][0] - half, bulbs[n][1] - half, 2 * half, 2 * half)
        for at, _ in coded
        for n, _ in _groups(at + skip, 3)
    }
    big, places = _enlarge(_still(path, last), spots, 16, 3)
    for at, letter in coded:
        first = 8 * (at + skip) // 3
        letter["where"] = f"Pattern {index + 1} of the lights, from bulb {first + 1} on the wires"
        for n, place in _groups(at + skip, 3):
            code = "".join(map(str, bits[3 * n : 3 * n + 3]))
            letter["symbols"].append(
                Symbol(text=names[order[int(code, 2)]], at=[0, *places[n]], bits=code, places=place)
            )
    table = ", ".join(f"{names[order[v]]} is {v:03b}" for v in range(8))
    return _trace(
        f"Each bulb holds three bits: {table}.",
        [picture(big, "A part of the house with its lights, enlarged", "JPEG")],
        coded,
    )


def _morse_blinks(path: Path, data: bytes) -> Trace:
    coded = coded_bytes(data)
    half = morse_blinks.LAMP // 2
    frames = pixel_video.read_video(path, morse_blinks.WIDTH // 2, morse_blinks.HEIGHT // 2)
    middle = (morse_blinks.OFF + morse_blinks.ON) / 2
    state = np.array([pixel_video.block_mean(y, half, 1).ravel() > middle for y, _, _ in frames]).T
    size = len(morse_blinks._read_word(state[0])) // 2
    used = sorted({at // size for at, _ in coded})
    unit, row, left, top = 22, 76, 8, 30
    longest = max(int(np.flatnonzero(state[lamp])[-1]) for lamp in used) // morse_blinks.UNIT + 2
    image = Image.new("RGB", (2 * left + longest * unit, row * len(used)), DARK)
    draw = ImageDraw.Draw(image)
    signs: dict[int, list[tuple[str, list[int]]]] = {}
    for line, lamp in enumerate(used):
        y = row * line + top
        draw.text((left, y - 24), f"Lamp {lamp + 1}", PALE, _font(16))
        edges = np.flatnonzero(np.diff(state[lamp], prepend=False, append=False)).tolist()
        signs[lamp] = [("", [])]
        last = None
        for a, b in zip(edges[::2], edges[1::2], strict=True):
            start, stop = a // morse_blinks.UNIT, b // morse_blinks.UNIT
            if last is not None and start - last > 1:
                signs[lamp].append(("", []))
            x = left + start * unit
            draw.rectangle((x, y, x + (stop - start) * unit - 1, y + 30), "#e8a33d")
            code, spans = signs[lamp][-1]
            signs[lamp][-1] = (
                code + ("." if stop - start == 1 else "-"),
                [*spans, x, (stop - start) * unit],
            )
            last = stop
    for at, letter in coded:
        lamp, place = at // size, at % size
        letter["where"] = f"Lamp {lamp + 1}, signs {2 * place + 1} and {2 * place + 2}"
        for i in (0, 1):
            code, spans = signs[lamp][2 * place + i]
            x, width = spans[0], spans[-2] + spans[-1] - spans[0]
            letter["symbols"].append(
                Symbol(
                    text=code.replace(".", "\u2022").replace("-", "\u2014"),
                    at=[0, x - 3, row * used.index(lamp) + top - 3, width + 6, 37],
                    bits=f"{morse_blinks.VALUES[code]:04b}",
                    places=[7 - 4 * i - j for j in range(4)],
                )
            )
    return _trace(
        "Each lamp blinks Morse code. The code uses the sixteen shortest signs, "
        "so each sign holds four bits. The picture shows time from left to right.",
        [picture(image.quantize(8), "The flashes of the lamps over time")],
        coded,
    )


# ---------------------------------------------------------------- sound


def _bird_song(path: Path, data: bytes) -> Trace:
    song = bird_song
    coded = coded_bytes(data)
    assert coded[-1][0] < song.HEAD_AT
    x = modem.read_wav(path)
    birds, starts, _ = song._timetable(len(x))
    slots = {at: (int(birds[at]), int(starts[at]) + song._sync(x) - song.LEAD) for at, _ in coded}
    width = round(song.SLOT * song.RATE)
    window, zoom, step = 512, 3, 32
    begin = min(s for _, s in slots.values()) - 1200
    end = max(s for _, s in slots.values()) + width + 1200
    parts = np.lib.stride_tricks.sliding_window_view(x[begin - window // 2 :], window)
    parts = parts[: end - begin : step]
    level = np.abs(np.fft.rfft(parts * np.hanning(window), 2 * window, axis=1))
    hertz = song.RATE / (2 * window)
    top = round(9700 / hertz)
    decibel = 20 * np.log10(level[:, :top].T[::-1] + 1)
    shade = np.clip((decibel - decibel.max() + 38) / 38, 0, 1) ** 1.3
    image = Image.fromarray((24 + 224 * shade).astype(np.uint8))
    size = image.width * zoom, 420
    image = image.resize(size, Image.Resampling.BICUBIC)
    for at, letter in coded:
        bird, start = slots[at]
        chirps = song._chirps(bird)
        heard = np.abs(chirps.conj() @ x[start : start + width]) / np.linalg.norm(chirps, axis=1)
        best = int(heard.argmax())
        pitch, late = divmod(best, len(song.LENGTHS) * song.GAPS)
        length, gap = divmod(late, song.GAPS)
        low, rise = song.BIRDS[bird][:2]
        letter["where"] = f"Bird {bird + 1}, {(start / song.RATE):.2f} seconds after the start"
        y = size[1] * (1 - (low + 32 * rise + 150) / (top * hertz))
        box = [
            (start - begin) / step * zoom,
            y,
            width / step * zoom,
            size[1] * (32 * rise + 300) / (top * hertz),
        ]
        spot = [0, *(round(v, 1) for v in box)]
        code = f"{best:08b}"
        for text, a, b in (
            (f"pitch {pitch + 1} of 32 ({low + rise * pitch:,} Hz)", 0, 5),
            (("short", "long")[length], 5, 6),
            (f"starts {gap * song.GAP * 1000:.0f} ms late" if gap else "starts on time", 6, 8),
        ):
            letter["symbols"].append(
                Symbol(text=text, at=spot, bits=code[a:b], places=list(range(7 - a, 7 - b, -1)))
            )
    return _trace(
        "Each chirp holds eight bits, so one chirp is one letter. The pitch holds five bits, "
        "the length holds one bit, and the short wait before the chirp holds two bits.",
        [
            picture(
                image.quantize(32), "Spectrogram of the chirps: time to the right, pitch upwards"
            )
        ],
        coded,
    )


def _modem(path: Path, data: bytes) -> Trace:
    coded = coded_bytes(data)
    assert coded[-1][0] < modem.HEAD_AT
    x = modem.read_wav(path)
    size = modem.FFT + modem.GUARD
    start = modem.find_sync(x, modem.CHIRP) + modem.GUARD - 32
    groups = sorted({n for at, _ in coded for n, _ in _groups(at, 3)})
    cell, across = 100, 8
    image = Image.new("RGB", (cell * across, 124 * -(-len(groups) // across)), DARK)
    draw = ImageDraw.Draw(image)
    read: dict[int, tuple[str, int, list[float], int]] = {}
    for i, n in enumerate(groups):
        symbol, group = divmod(n, len(modem.BINS))
        carrier = int(modem.BINS[modem._carriers(symbol + 1)[symbol, group]])
        before, after = (
            np.fft.rfft(x[start + (symbol + k) * size :][: modem.FFT])[carrier] for k in (0, 1)
        )
        turn = float(np.angle(after * np.conj(before)))
        eighth = round(turn / (np.pi / 4)) % 8
        left, top = i % across * cell, i // across * 124
        middle, radius = (left + 50, top + 50), 36
        draw.ellipse((left + 14, top + 14, left + 86, top + 86), None, DIM, 2)
        draw.line((*middle, middle[0], middle[1] - radius), DIM, 2)
        tip = middle[0] + radius * np.sin(turn), middle[1] - radius * np.cos(turn)
        draw.line((*middle, *tip), PALE, 4)
        hertz = carrier * modem.RATE // modem.FFT
        draw.text((left + 50, top + 104), f"{hertz:,} Hz", PALE, _font(14), "mm")
        read[n] = (f"{eighth ^ eighth >> 1:03b}", 45 * eighth, [left + 4, top + 4, 92, 114], hertz)
    for at, letter in coded:
        letter["where"] = f"Step {8 * at // 3 // len(modem.BINS) + 1} of the sound"
        for n, place in _groups(at, 3):
            code, angle, spot, hertz = read[n]
            letter["symbols"].append(
                Symbol(
                    text=f"tone of {hertz:,} Hz turns {angle}\u00b0",
                    at=[0, *spot],
                    bits=code,
                    places=place,
                )
            )
    return _trace(
        "The sound is 289 tones at once. From one step to the next, each tone turns its wave by "
        "a multiple of 45 degrees. There are eight possible turns, so each turn holds three bits.",
        [picture(image.quantize(16), "A dial for each tone, with the turn measured in the file")],
        coded,
    )


def _melody(path: Path, data: bytes) -> Trace:
    tune = 6  # bits of the low and middle notes at the start of each block
    coded = coded_bytes(data)
    assert coded[-1][0] < melody.HEAD_AT
    blocks = sorted({n // melody.BITS for at, _ in coded for n in range(8 * at, 8 * at + 8)})
    # shortcut: reads only the high notes, trace the low ones when a letter falls on them.
    assert all(8 * at % melody.BITS in range(tune, melody.BITS - 7) for at, _ in coded)
    x = modem.read_wav(path)
    start = modem.find_sync(x, modem.CHIRP)
    steps = [melody.BLOCK * b + i for b in blocks for i in range(melody.BLOCK)]
    loud = {}
    for step in steps:
        part = x[start + step * melody.STEP :][: melody.STEP][melody.WINDOW]
        fit = part @ melody._fit(step % melody.BLOCK)
        notes = len(melody.NOTES)
        level = np.hypot(fit[:notes], fit[notes:]) / (melody.LOUD * melody.ACCENT[step % 8])
        loud[step] = level[melody.HIGH]
    wide, high, left = 130, 24, 44
    names = [f"{'CDEFGAB'[i % 7]}{6 + i // 7}" for i in range(melody.SPARKS)]
    image = Image.new("RGB", (left + wide * len(steps), high * melody.SPARKS), DARK)
    draw = ImageDraw.Draw(image)
    spots = {}
    for note, name in enumerate(names):
        y = high * (melody.SPARKS - 1 - note)
        draw.text((left - 8, y + high / 2), name, PALE, _font(14), "rm")
        for column, step in enumerate(steps):
            tone = 40 + int(200 * min(1.0, float(loud[step][note])))
            spots[step, note] = [left + wide * column, y, wide, high]
            box = (left + wide * column + 1, y + 1, left + wide * (column + 1) - 2, y + high - 2)
            draw.rectangle(box, (tone, tone, tone - 10))
    for at, letter in coded:
        letter["where"] = f"{(start + steps[0] * melody.STEP) / modem.RATE:.2f} seconds in"
        for n, place in _groups(at, 1):
            block, bit = divmod(n, melody.BITS)
            step = block * melody.BLOCK + (bit - tune) // melody.SPARKS
            note = int(melody._places(step + 1)[step, (bit - tune) % melody.SPARKS])
            on = int(loud[step][note] > 0.5)
            letter["symbols"].append(
                Symbol(
                    text=f"{names[note]} {'plays' if on else 'is silent'}",
                    at=[0, *spots[step, note]],
                    bits=str(on),
                    places=place,
                )
            )
    return _trace(
        "The high notes hold these letters. In each step of 40 milliseconds, "
        "each of the 21 high notes holds one bit: it plays for 1 and is silent for 0.",
        [picture(image.quantize(32), "Loudness of the 21 high notes, step by step")],
        coded,
    )


# ---------------------------------------------------------------- structured files


def _table(
    coded: Coded, width: int, line: Callable[[int], str], head: str, what: str
) -> tuple[Piece, list[tuple[int, Letter, str, int]]]:
    """A text with the lines that hold the letters: (offset in the line, Letter, line, start)."""
    used = sorted({at // width for at, _ in coded})
    text, starts = head, {}
    for n in used:
        starts[n] = len(text)
        text += line(n) + "\n"
    rows = []
    for at, letter in coded:
        n = at // width
        letter["where"] = f"{what} {n + 1}"
        rows.append((at % width, letter, line(n), starts[n]))
    return Piece(text=text.rstrip("\n")), rows


def _number(row: str, start: int, text: str, before: int, bits: str, offset: int) -> Symbol:
    """A printed number that holds two bytes, or one, beginning at byte before of its line."""
    at = start + row.index(text)
    places = [7 - n + 8 * (offset - before) for n in range(len(bits))]
    return Symbol(
        text=text,
        at=[0, at, at + len(text)],
        bits=bits,
        places=[p if 0 <= p < 8 else None for p in places],
    )


def _mesh(path: Path, data: bytes) -> Trace:
    coded = coded_bytes(data)
    lines = [t for t in path.read_text().splitlines() if t.startswith("v ")]
    piece, rows = _table(coded, 6, lines.__getitem__, "", "Corner")
    for offset, letter, row, start in rows:
        text = row.split()[1 + offset // 2]
        bits = f"{round(float(text) * 1e5) % mesh.STEPS:016b}"
        letter["symbols"] = [_number(row, start, text, offset // 2 * 2, bits, offset)]
    return _trace(
        "Each corner of the terrain has three numbers, and each number holds two letters. "
        "Take the number times 100,000, rounded, and divide it by 65,536. "
        "The remainder is the 16 bits.",
        [piece],
        coded,
    )


def _star_map(path: Path, data: bytes) -> Trace:
    coded = coded_bytes(data)
    lines = [t for t in path.read_text().splitlines() if t.startswith("<circle")]
    piece, rows = _table(coded, 6, lines.__getitem__, "", "Star")
    for offset, letter, row, start in rows:
        x, y, r, fill = row.split('"')[1:8:2]
        if offset < 4:
            text, before = (x, y)[offset // 2], offset // 2 * 2
            bits = f"{round(float(text) * 100) % 65536:016b}"
        elif offset == 4:
            text, before, bits = r, 4, f"{round(float(r) * 100) % 256:08b}"
        else:
            red, green, blue = star_map._rgb(fill)
            text, before, bits = fill, 5, f"{red & 7:03b}{green & 7:03b}{blue & 3:02b}"
        letter["symbols"] = [_number(row, start, text, before, bits, offset)]
    return _trace(
        "Each star holds six letters: two in its distance from the left, two in its distance "
        "from the top, one in its size and one in the last bits of its color. For a distance, "
        "take the number times 100, rounded, and divide it by 65,536. The remainder is the 16 "
        "bits. For the size, divide by 256.",
        [piece],
        coded,
    )


def _weather_log(path: Path, data: bytes) -> Trace:
    coded = coded_bytes(data)
    text = path.read_text().splitlines()
    piece, rows = _table(coded, weather_log.ROW, text[2:].__getitem__, text[1] + "\n", "Data row")
    for offset, letter, row, start in rows:
        cells, shift = row.split(","), 0
        for column, (_, scale, size, _) in enumerate(weather_log.FIELDS, 1):
            places = unit_places(range(shift, shift + size)[::-1], weather_log.ROW, offset)
            shift += size
            if any(p is not None for p in places):
                cell = cells[column]
                at = start + len(",".join(cells[:column])) + 1
                letter["symbols"].append(
                    Symbol(
                        text=cell,
                        at=[0, at, at + len(cell)],
                        bits=f"{round(float(cell) * scale) % (1 << size):0{size}b}",
                        places=places,
                    )
                )
    return _trace(
        "Each row of the log holds five letters. The last digits of each reading hold five to "
        "seven bits. Take the reading times 100, rounded, and divide it by 64 or by 32. The "
        "remainder is the bits. For the wind direction, use times 10 and 128.",
        [piece],
        coded,
    )


TRACERS: dict[str, Tracer] = {
    "modem": _modem,
    "melody": _melody,
    "bird_song": _bird_song,
    "pixel_video": _pixel_video,
    "color_blinks": _color_blinks,
    "morse_blinks": _morse_blinks,
    "christmas_lights": _christmas_lights,
    "pixel_grid": _pixel_grid,
    "landscape": _landscape,
    "mesh": _mesh,
    "star_map": _star_map,
    "weather_log": _weather_log,
}
