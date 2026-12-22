"""Letter traces for the methods that store numbered units (cds.ecc.UnitCode)."""

import re
import stat
import tarfile
import time
from collections.abc import Callable, Collection, Iterable
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from string import ascii_letters

import chess
import mido
import numpy as np
import zxingcpp
from PIL import Image, ImageDraw, ImageFont

from cds.ecc import UnitCode, from_digits, to_digits
from cds.methods import (
    _words,
    barcodes,
    beads,
    bookshelf,
    calendar,
    card_decks,
    chess_games,
    dna,
    emoji,
    file_metadata,
    gpx,
    knitting,
    knots,
    maze,
    midi,
    origami,
    qr_codes,
    recipes,
    rubiks_cube,
    source_code,
    sudoku,
    typography,
    weaving,
    word_story,
    zero_width,
)
from dashboard import examples
from dashboard.trace import (
    Letter,
    Piece,
    Step,
    Symbol,
    Trace,
    Tracer,
    Unit,
    frame_bytes,
    picture,
    unit_places,
)

INK, PAPER, LINE = "#2b2a24", "#f5efe0", "#8d8874"
# lowest bit in the unit, number of bits, what the reader sees, where it is in the piece
Field = tuple[int, int, str, list[float] | None]
Show = Callable[[int, int], tuple[Piece, list[Field]]]  # (place of the unit, low bit of the byte)


def find(code: UnitCode, data: bytes, units: Iterable[int]) -> list[tuple[int, int, Letter]]:
    """For each letter: the place of its unit among the units read, its offset, the Letter."""
    parts = [code._split(unit) for unit in units]
    places = {part[0]: place for place, part in enumerate(parts) if part}
    return [(places[at // code.width], at % code.width, letter) for at, letter in frame_bytes(data)]


def numbers(
    code: UnitCode, data: bytes, units: list[int], where: str
) -> tuple[list[Letter], list[int]]:
    """Letters of the kind "number", and the places of the units that hold them, in order.

    where is a text with {} for the number of the unit in the file, counted from 1.
    """
    found = find(code, data, units)
    used = sorted({place for place, _, _ in found})
    digits = -(-code.bits // 4)
    for place, offset, letter in found:
        start = digits - 2 * (code.width - offset)
        letter["unit"] = used.index(place)
        letter["mark"] = [start, start + 2]
        letter["where"] = where.format(place + 1)
    return [letter for _, _, letter in found], used


def _bits(
    rule: str,
    code: UnitCode,
    data: bytes,
    raw: list[int],
    masks: int | list[int],
    where: str,
    show: Show,
) -> Trace:
    """raw holds the units as the carrier shows them, before the second XOR (masks) is undone."""
    second = masks if isinstance(masks, list) else [masks] * len(raw)
    pieces: list[Piece] = []
    letters = []
    units = [u ^ m for u, m in zip(raw, second, strict=True)]
    for place, offset, letter in find(code, data, units):
        low = 8 * (code.width - 1 - offset)
        letter["mask"] = second[place] >> low & 255
        letter["where"] = where.format(place + 1)
        piece, fields = show(place, low)
        if piece not in pieces:
            pieces.append(piece)
        for bit, size, text, at in sorted(fields, key=lambda f: f[0], reverse=True):
            if bit < low + 8 and bit + size > low:
                letter["symbols"].append(
                    Symbol(
                        text=text,
                        at=None if at is None else [pieces.index(piece), *at],
                        bits=f"{raw[place] >> bit & ((1 << size) - 1):0{size}b}",
                        places=unit_places(range(bit + size - 1, bit - 1, -1), code.width, offset),
                    )
                )
        letters.append(letter)
    return Trace(kind="bits", rule=rule, pieces=pieces, letters=letters, units=[])


# unit number, place of the unit in the file -> piece, number written, sentence, steps
Big = Callable[[int, int], tuple[Piece, str, str | None, list[Step]]]


def _big(rule: str, code: UnitCode, data: bytes, read: list[int], where: str, show: Big) -> Trace:
    letters, used = numbers(code, data, read, where)
    pieces, units = [], []
    for i, place in enumerate(used):
        piece, number, mixed, steps = show(i, place)
        pieces.append(piece)
        digits = -(-code.bits // 4)
        units.append(
            Unit(hex=f"{read[place]:0{digits}x}", decimal=number, mixed=mixed, steps=steps)
        )
    return Trace(kind="number", rule=rule, pieces=pieces, letters=letters, units=units)


def _span(piece: int, start: int, end: int) -> list[float]:
    return [piece, start, end]


def _box(x: float, y: float, w: float, h: float) -> list[float]:
    return [float(x), float(y), float(w), float(h)]


def _canvas(width: int, height: int, fill: str = PAPER) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = Image.new("RGB", (width, height), fill)
    return image, ImageDraw.Draw(image)


def _write(
    draw: ImageDraw.ImageDraw, x: float, y: float, text: str, size: int = 16, fill: str = INK
) -> None:
    draw.text((x, y), text, fill, ImageFont.load_default(size), anchor="mm")


# ---------------------------------------------------------------- kind "bits"


def _emoji(path: Path, data: bytes) -> Trace:
    lines = path.read_text(encoding="utf-8").splitlines()
    raw = [sum(emoji._VALUE[c] << 10 * i for i, c in enumerate(t[1:])) for t in lines]

    def show(place: int, low: int) -> tuple[Piece, list[Field]]:
        line = lines[place]
        return Piece(text=line), [(10 * i, 10, c, [1 + i, 2 + i]) for i, c in enumerate(line[1:])]

    rule = "Each emoji after the check mark stands for one of 1,024 values, so it holds 10 bits."
    return _bits(rule, emoji.CODE, data, raw, emoji.MASK, "Line {}", show)


def _midi(path: Path, data: bytes) -> Trace:
    bars: dict[int, list[tuple[int, int, int]]] = {}
    for track in mido.MidiFile(path).tracks:
        tick = 0
        for msg in track:
            tick += msg.time
            if msg.type == "note_on" and msg.velocity:
                voice, pitch = divmod(midi.SCALE.index(msg.note), 8)
                digit = pitch + 8 * midi.VELOCITIES.index(msg.velocity)
                bars.setdefault(tick // midi.BAR, []).append((voice, tick % midi.BAR, digit))
    ordered = [sorted(bars[b]) for b in sorted(bars)]
    raw = [sum(d << 6 * i for i, (_, _, d) in enumerate(notes)) for notes in ordered]

    def show(place: int, low: int) -> tuple[Piece, list[Field]]:
        image, draw = _canvas(600, 336, "#272822")
        fields: list[Field] = []
        for i, (voice, tick, digit) in enumerate(ordered[place]):
            step = 8 * voice + digit % 8
            loud = midi.VELOCITIES[digit // 8]
            x = 4 + tick * 592 // midi.BAR
            wide = midi.STEPS[voice] * 592 // midi.BAR - 3
            y = 8 + (31 - step) * 10
            draw.rectangle((x, y, x + wide - 1, y + 8), (90 + loud, 90 + loud, 78 + loud))
            name = f"{'CDEFGAB'[step % 7]}{2 + step // 7}, loudness {loud}"
            fields.append((6 * i, 6, name, _box(x, y, wide, 9)))
        alt = f"Piano roll of bar {place + 1}: time to the right, pitch up, louder is brighter"
        return picture(image, alt), fields

    rule = (
        "Each note holds 6 bits: its loudness gives the first 3 and its pitch in the scale "
        "gives the last 3."
    )
    return _bits(rule, midi.CODE, data, raw, 0, "Bar {}", show)


def _typography(path: Path, data: bytes) -> Trace:
    word = re.compile(rf"<([{typography.TAGS}]) c=(.)(.)>[^<]*</\1>")
    lines = [t for t in path.read_text().splitlines() if t.startswith("<p>")]
    words = [list(word.finditer(t)) for t in lines]
    raw = [
        sum(
            (
                typography.TAGS.index(m[1]) << 8
                | typography.MARKS.index(m[2]) << 4
                | typography.MARKS.index(m[3])
            )
            << 12 * n
            for n, m in enumerate(found)
        )
        for found in words
    ]

    def show(place: int, low: int) -> tuple[Piece, list[Field]]:
        first, last = low // 12, (low + 7) // 12
        found = words[place]
        start = found[first].start()
        fields: list[Field] = []
        for n in range(first, last + 1):
            for group, bit in ((1, 8), (2, 4), (3, 0)):
                m = found[n]
                at = m.start(group) - start
                fields.append((12 * n + bit, 4, m[group], [at, at + 1]))
        return Piece(text=lines[place][start : found[last].end()]), fields

    rule = (
        "Each word has three hidden style letters of 4 bits each. The first sets letter spacing "
        "and boldness, the second sets the ink shade, and the third sets size and height."
    )
    return _bits(rule, typography.CODE, data, raw, 0, "Paragraph {}", show)


COLORS = (
    "red orange yellow cream olive green teal sky-blue blue purple pink rose brown gray slate mint"
).split()


def _bookshelf(path: Path, data: bytes) -> Trace:
    shelves: list[tuple[Path, int]] = []
    raw, masks = [], []
    for number, file in enumerate(sorted(path.iterdir())):
        case, count = bookshelf._load(file)
        for i in range(count):
            top = bookshelf.FRAME + i * bookshelf.PITCH
            opening = case[top : top + bookshelf.OPENING, bookshelf.FRAME : -bookshelf.FRAME]
            light = opening.sum(axis=2, dtype=np.int16) > sum(bookshelf.BACK) + 48
            unit = bookshelf._read_shelf(opening, light)
            shelves.append((file, i))
            raw.append(-1 if unit is None else unit)
            masks.append(bookshelf._mask(number, i))

    def show(place: int, low: int) -> tuple[Piece, list[Field]]:
        file, shelf = shelves[place]
        books = bookshelf._fields(raw[place])
        widths = [bookshelf.THIN + bookshelf.WIDER * b[0] for b in books]
        lefts = [
            bookshelf.WALL_EDGE + bookshelf.FRAME + 8 + sum(widths[:n]) + bookshelf.GAP * n
            for n in range(len(books))
        ]
        one = bookshelf.BOOKS - 1 - low // 16
        first = max(0, min(one - 3, bookshelf.BOOKS - 7))
        x0, x1 = lefts[first] - 4, lefts[first + 6] + widths[first + 6] + 4
        base = bookshelf.WALL_EDGE + bookshelf.FRAME + shelf * bookshelf.PITCH + bookshelf.OPENING
        y0, zoom = base - bookshelf.OPENING, 3
        with Image.open(file) as sheet:
            part = sheet.convert("RGB").crop((x0, y0, x1, base + 8))
        part = part.resize((part.width * zoom, part.height * zoom), Image.Resampling.NEAREST)

        _, height, color, label, spot, band = books[one]
        wide, high = widths[one], bookshelf.LOW + bookshelf.TALLER * height
        left, top = lefts[one], base - high
        foot = base - bookshelf.LABEL_AT - bookshelf.LABEL_STEP * spot

        def box(y: int, h: int) -> list[float]:
            return _box((left - x0) * zoom, (y - y0) * zoom, wide * zoom, h * zoom)

        bit = 16 * (bookshelf.BOOKS - 1 - one)
        stripe = ["no", "white", "black", "yellow"][band]
        fields: list[Field] = [
            (bit + 14, 2, f"{wide} px wide", box(base - 5, 5)),
            (bit + 11, 3, f"{high} px tall", box(top, high)),
            (bit + 7, 4, f"{COLORS[color]} spine", box(top + 18, foot - 18 - top - 18)),
            (bit + 4, 3, f"{COLORS[(color + 1 + label) % 16]} label", box(foot - 18, 18)),
            (bit + 2, 2, f"label {base - foot} px above the shelf", box(foot, base - foot - 6)),
            (bit, 2, f"{stripe} band", box(top + 7, 10)),
        ]
        return picture(part, "A few books of one shelf, enlarged"), fields

    rule = (
        "Each book holds 16 bits: width 2, height 3, spine color 4, label color 3, label height 2 "
        "and the band near the top 2."
    )
    return _bits(rule, bookshelf.CODE, data, raw, masks, "Shelf {}", show)


def _weaving(path: Path, data: bytes) -> Trace:
    lines = [t for t in path.read_text().splitlines() if re.fullmatch("[0-9a-f]{64}", t)]
    raw = [int(t, 16) for t in lines]

    def show(place: int, low: int) -> tuple[Piece, list[Field]]:
        digit = (weaving.ENDS - 8 - low) // 4  # the left one of the two hex digits
        first = max(0, min(digit - 2, 58))
        cell, top = 24, max(0, min(place - 2, len(lines) - 5))
        image, draw = _canvas(24 * cell + 1, 5 * cell + 1)
        for r in range(5):
            bits = f"{raw[top + r]:0256b}"[4 * first : 4 * first + 24]
            for c, bit in enumerate(bits):
                x, y = c * cell, r * cell
                draw.rectangle((x, y, x + cell, y + cell), INK if bit == "1" else "#ece2c8", LINE)
        fields: list[Field] = []
        for d in (digit, digit + 1):
            value = int(lines[place][d], 16)
            ups = " ".join("up" if value >> n & 1 else "down" for n in (3, 2, 1, 0))
            at = _box((d - first) * 4 * cell, (place - top) * cell, 4 * cell, cell)
            fields.append((252 - 4 * d, 4, ups, at))
        alt = "Part of the cloth: a dark square is a raised thread"
        return picture(image, alt), fields

    rule = (
        "Each pick is one line of cloth across 256 threads. A raised thread is 1 and a lowered "
        "thread is 0, shown here in groups of 4."
    )
    return _bits(rule, weaving.CODE, data, raw, weaving.MASK, "Pick {}", show)


def _zero_width(path: Path, data: bytes) -> Trace:
    text = path.read_text(encoding="utf-8")
    hidden = [(i, c) for i, c in enumerate(text) if c == zero_width.MARK or c in zero_width._VALUE]
    chunks: list[list[tuple[int, str]]] = []
    for i, c in hidden:
        if c == zero_width.MARK:
            chunks.append([])
        else:
            chunks[-1].append((i, c))
    raw = [int.from_bytes(bytes(zero_width._VALUE[c] for _, c in chunk), "big") for chunk in chunks]
    invisible = f"[{zero_width.MARK}{''.join(zero_width.SELECTORS)}]"

    def show(place: int, low: int) -> tuple[Piece, list[Field]]:
        at = chunks[place][zero_width.LENGTH - 1 - low // 8][0]
        letter = at - 1
        while not text[letter].isalpha():
            letter -= 1
        before = re.sub(invisible, "", text[:letter]).split(" ")[-1].split("\n")[-1]
        after = re.split(r"\s", re.sub(invisible, "", text[letter + 1 : letter + 200]))[0]
        image, draw = _canvas(600, 200)
        _write(draw, 300, 25, f"The word: {before}{text[letter]}{after}", 22)
        _write(draw, 60, 125, text[letter], 72)
        _write(draw, 60, 180, f"letter {len(before) + 1} of the word", 13)
        _write(draw, 355, 65, f"4 invisible characters after this {text[letter]}", 16)
        field: list[Field] = []
        n = letter + 1
        for slot in range(zero_width.PER_LETTER):
            c, x = text[n + slot], 125 + slot * 116
            start = c == zero_width.MARK
            name = "start" if start else f"VS{zero_width._VALUE[c] + 1}"
            draw.rounded_rectangle((x, 90, x + 108, 160), 8, "#fffdf6", INK, 2)
            _write(draw, x + 54, 115, name, 24)
            _write(draw, x + 54, 145, f"U+{ord(c):04X}", 13, LINE)
            if n + slot == at:
                field.append((low, 8, name, _box(x, 90, 109, 71)))
        alt = f"One letter of the text and the hidden characters after it. {field[0][2]} is marked."
        return picture(image.quantize(16), alt), field

    rule = (
        "Invisible characters follow the letters of an ordinary text. Each one is one of 256 "
        "variation selectors (VS1 to VS256), so it holds 8 bits."
    )
    return _bits(rule, zero_width.CODE, data, raw, 0, "Hidden block {}", show)


def _maze(path: Path, data: bytes) -> Trace:
    values = [maze._value(m[1]) for m in maze.ROW.finditer(path.read_text())]
    raw = [-1 if v is None else v for v in values]
    cells = maze.WIDTH - 1

    def show(place: int, low: int) -> tuple[Piece, list[Field]]:
        row, one = place + 1, 1 + cells - 8 - low  # one: the left cell of the byte
        x0 = max(0, min(one - 3, maze.WIDTH - 14))
        y0 = max(0, row - 2)
        cell = 42
        image, draw = _canvas(14 * cell + 4, 5 * cell + 4, "#ffffff")

        def line(x: float, y: float, x2: float, y2: float) -> None:
            ends = [(x - x0) * cell + 2, (y - y0) * cell + 2]
            ends += [(x2 - x0) * cell + 2, (y2 - y0) * cell + 2]
            draw.line(ends, "#000000", 4)

        fields: list[Field] = []
        for c in range(8):
            x, y = (one + c - x0) * cell + 2, (row - y0) * cell + 2
            draw.rectangle((x, y, x + cell, y + cell), "#ffd9e6")
            bit = low + 7 - c
            opens = "opens west" if raw[place] >> bit & 1 else "opens north"
            fields.append((bit, 1, opens, _box(x, y, cell, cell)))
        for y in range(y0, min(y0 + 5, len(raw) + 1)):
            for x in range(x0, x0 + 14):
                if y == 0:
                    line(x, 0, x + 1, 0)
                elif x > 0 and raw[y - 1] >> (cells - x) & 1:
                    line(x, y, x + 1, y)
                elif x > 0:
                    line(x, y, x, y + 1)
        for x, edge in ((0, 0), (maze.WIDTH, maze.WIDTH)):
            if x0 <= edge <= x0 + 14:
                line(x, y0, x, y0 + 5)
        return picture(image, "A small part of the maze, with eight cells shaded"), fields

    rule = (
        "Each cell of the maze holds 1 bit. A cell that opens to the west (wall on top) is 1 and "
        "a cell that opens to the north (wall on the left) is 0."
    )
    return _bits(rule, maze.CODE, data, raw, maze.MASK, "Maze row {}", show)


def _origami(path: Path, data: bytes) -> Trace:
    lines = [t for t in path.read_text().splitlines() if t.count("/") == origami.N - 1]
    values = [origami._value(t) for t in lines]
    raw = [-1 if v < 0 else v ^ origami.MASK for v in values]

    def crease(bit: int) -> tuple[int, int, int, int]:
        """The crease as grid points (x, y, x2, y2)."""
        i = origami.CODE.bits - 1 - bit
        if i < 240:
            r, c = divmod(i, origami.N)
            return c, r + 1, c + 1, r + 1
        return i - 239, 0, i - 239, 1

    def show(place: int, low: int) -> tuple[Piece, list[Field]]:
        marked = [crease(bit) for bit in range(low, low + 8)]
        x0 = max(0, min(c[0] for c in marked) - 1)
        y0 = max(0, min(c[1] for c in marked) - 1)
        across = min(origami.N, max(c[2] for c in marked) + 1) - x0
        down = min(origami.N, max(c[3] for c in marked) + 1) - y0
        cell = min(56, 576 // across)
        image, draw = _canvas(across * cell + 24, down * cell + 24, "#fffdf6")

        def at(x: int, y: int) -> tuple[int, int]:
            return (x - x0) * cell + 12, (y - y0) * cell + 12

        for ends in marked:
            (x, y), (x2, y2) = at(ends[0], ends[1]), at(ends[2], ends[3])
            draw.line((x, y, x2, y2), "#ffd9e6", 14)
        for r, group in enumerate(lines[place].split("/")):
            bits = f"{int(group, 16):032b}"
            for c in range(origami.N):
                (x, y) = at(c + 1, r + 1)
                if c < origami.N - 1:
                    examples._crease(draw, (x, y - cell, x, y), bits[2 * c] == "1")
                if r < origami.N - 1:
                    examples._crease(draw, (x - cell, y, x, y), bits[2 * c + 1] == "1")
        fields: list[Field] = []
        for bit, ends in zip(range(low, low + 8), marked, strict=True):
            x, y = at(ends[0], ends[1])
            flat = ends[1] == ends[3]
            box = _box(x + 3, y - 7, cell - 6, 14) if flat else _box(x - 7, y + 3, 14, cell - 6)
            up = "fold up" if raw[place] >> bit & 1 else "fold down"
            fields.append((bit, 1, up, box))
        alt = "Part of a crease pattern: solid lines fold up, dashed lines fold down"
        return picture(image, alt), fields

    rule = "Each free crease holds 1 bit: fold up (solid line) is 1 and fold down (dashed) is 0."
    return _bits(rule, origami.CODE, data, raw, origami.MASK, "Sheet {}", show)


def _knitting(path: Path, data: bytes) -> Trace:
    lines = [t for t in path.read_text().splitlines() if t.startswith("Rnd ")]
    values = [knitting._value(t) for t in lines]
    raw = [-1 if v < 0 else v ^ knitting.MASK for v in values]
    panels = knitting._panels()[0]

    def show(place: int, low: int) -> tuple[Piece, list[Field]]:
        texts = [panels[d] for d in to_digits(raw[place], [knitting.CHOICES] * knitting.PANELS)]
        head = lines[place].index(": ") + 2
        starts = [head + sum(len(t) + 2 for t in texts[:n]) for n in range(len(texts))]
        wanted = range(low // 14, (low + 7) // 14 + 1)
        start, end = starts[wanted[0]], starts[wanted[-1]] + len(texts[wanted[-1]])
        fields: list[Field] = [
            (14 * n, 14, texts[n], [starts[n] - start, starts[n] - start + len(texts[n])])
            for n in wanted
        ]
        return Piece(text=lines[place][start:end]), fields

    rule = (
        "Each group of 10 stitches is picked from a list of 16,384 ways to knit it, so one "
        "group holds 14 bits."
    )
    return _bits(rule, knitting.CODE, data, raw, knitting.MASK, "Round {}", show)


def _gpx(path: Path, data: bytes) -> Trace:
    lines = [t.strip() for t in path.read_text().splitlines() if "<trkpt" in t]
    found = [
        list(re.finditer(r'(?:lat="|lon="|<ele>)([-\d.]+)', t)) for t in lines
    ]  # latitude, longitude, elevation
    raw = [
        from_digits(
            [
                int(Decimal(m[1]).scaleb(places).to_integral_value(ROUND_HALF_UP)) % base
                for m, base, places in zip(point, gpx.BASES, gpx.PLACES, strict=True)
            ],
            gpx.BASES,
        )
        for point in found
    ]

    def show(place: int, low: int) -> tuple[Piece, list[Field]]:
        fields: list[Field] = [
            (bit, size, m[1], [m.start(1), m.end(1)])
            for m, bit, size in zip(found[place], (0, 25, 54), (25, 29, 35), strict=True)
        ]
        return Piece(text=lines[place]), fields

    rule = (
        "The digits near the end of each value are the data: 25 bits in the latitude, 29 in the "
        "longitude and 35 in the elevation. They move the point by only a few meters. The very "
        "last digit is random and holds nothing."
    )
    return _bits(rule, gpx.CODE, data, raw, 0, "Track point {}", show)


def _calendar(path: Path, data: bytes) -> Trace:
    text = path.read_text()
    events = [
        dict(line.split(":", 1) for line in block.strip().split("\n"))
        for block in re.findall(r"^BEGIN:VEVENT$(.*?)^END:VEVENT$", text, re.M | re.S)
    ]
    raw = [calendar._unit(e) for e in events]

    def show(place: int, low: int) -> tuple[Piece, list[Field]]:
        event = events[place]
        keys = ("SUMMARY", "DTSTART", "DTEND", "CREATED")
        body = "\n".join(f"{k}:{event[k]}" for k in keys)

        def span(key: str, start: int, end: int) -> tuple[str, list[float]]:
            at = body.index(f"{key}:") + len(key) + 1
            return event[key][start:end], [at + start, at + end]

        fields: list[Field] = [
            (0, 10, *span("DTSTART", 0, 8)),
            (10, 6, *span("DTSTART", 9, 15)),
            (16, 3, *span("DTEND", 9, 15)),
            (19, 6, *span("CREATED", 9, 15)),
        ]
        return Piece(text=body), fields

    rule = (
        "One event holds several numbers: the workday (10 bits), the start time (6), the length, "
        "seen in the end time (3), and the time of day when it was created (6)."
    )
    return _bits(rule, calendar.CODE, data, raw, 0, "Event {}", show)


def _file_metadata(path: Path, data: bytes) -> Trace:
    with tarfile.open(path) as tar:
        members = list(tar)
    raw = [
        round((m.mtime - file_metadata.EPOCH) / 10) << 46
        | file_metadata.MODES.index(m.mode) << 42
        | m.uid << 21
        | m.gid
        for m in members
    ]

    def show(place: int, low: int) -> tuple[Piece, list[Field]]:
        m = members[place]
        date = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(m.mtime))
        mode = stat.filemode(stat.S_IFREG | m.mode)
        line = f"{mode} {m.uid}/{m.gid} 0 {date} {m.name}"
        fields: list[Field] = []
        for bit, size, word, after in (
            (46, 26, date, 0),
            (42, 4, mode, 0),
            (21, 21, str(m.uid), len(mode)),
            (0, 21, str(m.gid), line.index("/")),
        ):
            at = line.index(word, after)
            fields.append((bit, size, word, [at, at + len(word)]))
        return Piece(text=line), fields

    rule = (
        "The data is in the details of an empty file: the date (26 bits), the permissions (4), "
        "the owner number (21) and the group number (21)."
    )
    return _bits(rule, file_metadata.CODE, data, raw, 0, "File {}", show)


# ---------------------------------------------------------------- kind "number"


def _sheets(
    folder: Path, shape: tuple[int, int], cols: int, gap: tuple[int, int]
) -> list[tuple[Image.Image, str]]:
    """Every code of the sheets with its quiet zone, and the digits that it holds."""
    high, wide = (n * qr_codes.PIXEL for n in shape)
    side, top = (n // 2 * qr_codes.PIXEL for n in gap)
    out = []
    for file in sorted(folder.iterdir()):
        sheet = Image.open(file).convert("L")
        dark = np.asarray(sheet) < 128
        x0, y0 = int(dark.any(axis=0).argmax()), int(dark.any(axis=1).argmax())
        for y in range(y0, sheet.height - high + 1, high + gap[1] * qr_codes.PIXEL):
            for x in range(x0, x0 + cols * (wide + gap[0] * qr_codes.PIXEL), wide + side * 2):
                part = sheet.crop((x - side, y - top, x + wide + side, y + high + top))
                if dark[y : y + high, x : x + wide].any():
                    big = part.resize((part.width * 2, part.height * 2), Image.Resampling.NEAREST)
                    found = zxingcpp.read_barcodes(big)
                    out.append((part, found[0].text if found else ""))
    return out


def _codes(
    rule: str,
    code: UnitCode,
    data: bytes,
    codes: list[tuple[Image.Image, str]],
    size: Callable[[Image.Image], tuple[int, int]],
    where: str,
) -> Trace:
    def show(i: int, place: int) -> tuple[Piece, str, str | None, list[Step]]:
        part, digits = codes[place]
        image = part.resize(size(part), Image.Resampling.NEAREST)
        return picture(image, f"{where.format(place + 1)}, enlarged"), digits, None, []

    read = [int(text) if text else -1 for _, text in codes]
    return _big(rule, code, data, read, where, show)


def _qr_codes(path: Path, data: bytes) -> Trace:
    side = (qr_codes.SIDE, qr_codes.SIDE)
    codes = _sheets(path, side, qr_codes.COLS, (qr_codes.GAP, qr_codes.GAP))
    rule = (
        "One QR code holds the whole number, written as 322 decimal digits. No single square "
        "stands for a letter."
    )
    return _codes(
        rule, qr_codes.CODE, data, codes, lambda p: (p.width * 4, p.height * 4), "QR code {}"
    )


def _barcodes(path: Path, data: bytes) -> Trace:
    codes = _sheets(path, (barcodes.HIGH, barcodes.WIDE), barcodes.COLS, barcodes.GAP)
    rule = (
        "One barcode holds the whole number, written as 80 decimal digits. No single bar stands "
        "for a letter."
    )
    return _codes(rule, barcodes.CODE, data, codes, lambda p: (p.width, 160), "Barcode {}")


def _word_story(path: Path, data: bytes) -> Trace:
    paragraphs = [t for t in path.read_text(encoding="utf-8").split("\n\n") if t.strip()]

    def read(paragraph: str) -> list[tuple[int, int, int, int]]:
        """(base, digit, start, end) of every choice, in the order of the number."""
        out = []
        for sentence in re.finditer(r"[^.\s][^.]*", paragraph.lower()):
            for kind, phrasing, pattern in _words._PATTERNS:
                match = pattern.fullmatch(sentence[0])
                if not match:
                    continue
                slots = _words._SLOTS[kind]
                if any(match[s] not in _words._INDEX[s] for s in slots):
                    continue
                out.append((2, phrasing, -1, -1))
                for base, slot in zip(_words.BASES[kind][1:], slots, strict=True):
                    start, end = (sentence.start() + n for n in match.span(slot))
                    out.append((base, _words._INDEX[slot][match[slot]], start, end))
                break
        return out

    found = [read(t) for t in paragraphs]
    values = [from_digits([c[1] for c in f], [c[0] for c in f]) for f in found]

    def show(i: int, place: int) -> tuple[Piece, str, str | None, list[Step]]:
        text = paragraphs[place].rstrip()
        steps = [
            Step(
                by=base,
                digit=digit,
                text=text[start:end] if start >= 0 else f"sentence order {digit + 1} of 2",
                at=_span(i, start, end) if start >= 0 else None,
            )
            for base, digit, start, end in found[place]
        ]
        return Piece(text=text), str(values[place]), None, steps

    rule = (
        "The writer picks the main words from lists, and each pick is one digit of a big number. "
        "A list of 64 words holds 6 bits."
    )
    return _big(rule, word_story.CODE, data, values, "Paragraph {}", show)


def _chess_games(path: Path, data: bytes) -> Trace:
    parts = re.split(r"^(?:\[.*\n)+", path.read_text(), flags=re.M)
    games = [g.strip() for g in parts if g.strip()]
    units = [chess_games._read(g) for g in games]
    read = [-1 if u is None else u for u in units]

    def show(i: int, place: int) -> tuple[Piece, str, str | None, list[Step]]:
        text = games[place]
        board, value, scale = chess.Board(), 0, 1
        steps = []
        for token in re.finditer(r"\S+", text):
            if token[0].endswith("."):
                continue
            if scale >= chess_games.LIMIT:
                break
            legal = chess_games._moves(board)
            sans = [chess_games._san(board, m, legal) for m in legal]
            pick = sans.index(token[0].rstrip("+#"))
            steps.append(Step(by=len(legal), digit=pick, text=token[0], at=_span(i, *token.span())))
            value += pick * scale
            scale *= len(legal)
            board.push(legal[pick])
        nonce = value % (1 << chess_games.NONCE_BITS)
        mixed = (
            "The writer first mixes this number with a public mask. Then it adds 5 bits at the "
            f"end, here with the value {nonce}. They say which mask it used."
        )
        return Piece(text=text), str(value), mixed, steps

    rule = (
        "Each move is a choice among all legal moves in that position. The choices together "
        "spell one big number."
    )
    return _big(rule, chess_games.CODE, data, read, "Game {}", show)


STICKERS = {"U": "#f8f8f2", "R": "#c23a3a", "F": "#3f9a4b"}
STICKERS |= {"D": "#e6c93f", "L": "#d97a2b", "B": "#3a64b8"}


def _rubiks_cube(path: Path, data: bytes) -> Trace:
    lines = [t.strip() for t in path.read_text().splitlines() if t.strip()]
    values = [rubiks_cube._value(t) for t in lines]
    read = [-1 if v is None else v ^ rubiks_cube.MASK for v in values]
    names = (
        "which corner piece sits in which place",
        "which edge piece sits in which place",
        "how the corner pieces are twisted",
        "which edge pieces are flipped",
    )

    def show(i: int, place: int) -> tuple[Piece, str, str | None, list[Step]]:
        image, draw = _canvas(596, 452, "#272822")
        nets = {"U": (3, 0), "L": (0, 3), "F": (3, 3), "R": (6, 3), "B": (9, 3), "D": (3, 6)}
        for f, face in enumerate(rubiks_cube.FACES):
            fx, fy = nets[face]
            for n, sticker in enumerate(lines[place][9 * f : 9 * f + 9]):
                x = 10 + (fx + n % 3) * 47 + fx // 3 * 4
                y = 10 + (fy + n // 3) * 47 + fy // 3 * 4
                draw.rounded_rectangle((x, y, x + 43, y + 43), 6, STICKERS[sticker])
        value = read[place] ^ rubiks_cube.MASK
        digits = to_digits(value, rubiks_cube.BASES)
        steps = [
            Step(by=base, digit=digit, text=name, at=None)
            for base, digit, name in zip(rubiks_cube.BASES, digits, names, strict=True)
        ]
        mixed = "The writer first mixes this number with a fixed public mask."
        return picture(image, "One scrambled cube, unfolded"), str(value), mixed, steps

    rule = (
        "The position of all the pieces of the cube is one number of 65 bits. No single "
        "sticker stands for a letter."
    )
    return _big(rule, rubiks_cube.CODE, data, read, "Cube {}", show)


def _sudoku(path: Path, data: bytes) -> Trace:
    grids = sudoku._grids(path.read_text())
    read = [sudoku.from_grid(g) if sudoku.is_valid(g) else -1 for g in grids]

    def show(i: int, place: int) -> tuple[Piece, str, str | None, list[Step]]:
        cell = 48
        image, draw = _canvas(9 * cell + 12, 9 * cell + 12, "#ffffff")
        for r, row in enumerate(grids[place]):
            for c, digit in enumerate(row):
                _write(draw, 6 + c * cell + 24, 6 + r * cell + 24, digit, 28)
        for n in range(10):
            at, width = 6 + n * cell, 4 if n % 3 == 0 else 1
            draw.line((at, 6, at, 9 * cell + 6), INK, width)
            draw.line((6, at, 9 * cell + 6, at), INK, width)
        rest, top = divmod(read[place], sudoku.TOP)
        rest, middle = divmod(rest, 56 * 56)
        last = -(-(1 << sudoku.BITS) // (sudoku.TOP * 56 * 56))
        steps = [
            Step(
                by=sudoku.TOP,
                digit=top,
                text="the top three rows",
                at=[i, 6.0, 6.0, 9.0 * cell, 3.0 * cell],
            ),
            Step(
                by=56 * 56,
                digit=middle,
                text="the columns of the left and middle boxes in the middle band",
                at=[i, 6.0, 6.0 + 3 * cell, 6.0 * cell, 3.0 * cell],
            ),
            Step(by=last, digit=rest, text="which way the rest of the grid is finished", at=None),
        ]
        return picture(image, "One solved sudoku grid"), str(read[place]), None, steps

    rule = (
        "The choice of the solved grid is one number of 71 bits. No single cell stands "
        "for a letter."
    )
    return _big(rule, sudoku.CODE, data, read, "Grid {}", show)


BEAD_NAMES = dict(
    w.split() for w in re.split(r"(?<=[a-z]) (?=[A-Z] )", beads.LEGEND.split("\n")[1])
)


def _beads(path: Path, data: bytes) -> Trace:
    lines = [t for t in path.read_text().splitlines() if len(t) == beads.BEADS and t.isalpha()]
    read = [beads._value(t) for t in lines]

    def show(i: int, place: int) -> tuple[Piece, str, str | None, list[Step]]:
        image, draw = _canvas(600, 3 * 56)
        steps = []
        for n, bead in enumerate(lines[place]):
            row, col = divmod(n, 15)
            x, y = 20 + col * 40, 28 + row * 56
            draw.line((0 if col == 0 else x - 20, y, x + 20, y), LINE, 2)
            draw.ellipse((x - 18, y - 18, x + 18, y + 18), examples.BEADS[bead.lower()], INK)
            if bead.islower():
                draw.ellipse((x - 11, y - 11, x + 11, y + 11), None, PAPER, 4)
            else:
                draw.ellipse((x - 10, y - 11, x - 3, y - 5), "#ffffff")
            kind = "frosted" if bead.islower() else "opaque"
            steps.append(
                Step(
                    by=52,
                    digit=ascii_letters.index(bead),
                    text=f"{BEAD_NAMES[bead.upper()]}, {kind}",
                    at=[i, x - 19.0, y - 19.0, 38.0, 38.0],
                )
            )
        alt = "One string of 45 beads in three rows, read from left to right"
        return picture(image, alt), str(read[place]), None, steps

    rule = (
        "Each bead is one of 52 kinds (26 colors, opaque or frosted), and the string of 45 beads "
        "is one big number."
    )
    return _big(rule, beads.CODE, data, read, "String {}", show)


def _knots(path: Path, data: bytes) -> Trace:
    lines = [t for t in path.read_text().splitlines() if knots._value(t) >= 0]
    read = [knots._value(t) for t in lines]
    paint = dict(
        zip(
            knots.COLOURS,
            "#f6f4ec #6f4a2d #b8323a #26356b #3f8a4c #e6c93f #b8862f #e58fb0 #1d1d1f #c0a070 "
            "#a993d0 #7a2438 #e4d8b4 #6b46b0 #8a8d90 #a8532a".split(),
            strict=True,
        )
    )
    names = (
        "white brown red navy green yellow ochre pink black tan lilac maroon cream violet gray rust"
    ).split()

    def show(i: int, place: int) -> tuple[Piece, str, str | None, list[Step]]:
        line = lines[place]
        color = paint[line[0]]
        image, draw = _canvas(600, 760)
        _write(draw, 100, 22, f"{names[knots.COLOURS.index(line[0])]} cord", 18)
        _write(draw, 300, 22, f"twist {line[1]}", 18)
        digits = to_digits(read[place], knots.BASES)
        shown = [f"{names[digits[0]]} cord", f"twist {line[1]}"]
        boxes = [_box(30, 8, 140, 28), _box(255, 8, 90, 28)]
        for n in range(knots.KNOTS):
            col, row = divmod(n, 11)
            gap_mark, kind = line[3 + 2 * n], line[4 + 2 * n]
            gap = "abcdefghi".index(gap_mark.lower()) + 1
            turns = {"S": 1, "E": 2}.get(kind) or int(kind)
            x, top = (
                40 + col * 200,
                46
                + sum(
                    4 * ("abcdefghi".index(c.lower()) + 1)
                    + 18
                    + 3 * ({"S": 1, "E": 2}.get(k) or int(k))
                    for c, k in zip(
                        line[3 + 22 * col : 3 + 2 * n : 2],
                        line[4 + 22 * col : 4 + 2 * n : 2],
                        strict=True,
                    )
                ),
            )
            knot = top + 4 * gap + 10
            tall = 8 + 3 * turns
            draw.line((x, top, x, knot), color, 5)
            draw.rounded_rectangle((x - 12, knot, x + 12, knot + tall), 4, color, INK, 2)
            tie = "Z" if gap_mark.isupper() else "S"
            short = {"S": "single", "E": "figure-eight"}.get(kind, f"{turns} turns")
            what = {"S": "single knot", "E": "figure-eight knot"}.get(
                kind, f"long knot, {turns} turns"
            )
            _write(
                draw, x + 88, knot + tall / 2, f"{n + 1}: {gap / 2:g} cm, tied {tie}, {short}", 11
            )
            shown += [f"gap {gap / 2:g} cm, tied {tie}", what]
            boxes += [_box(x - 8, top, 16, knot - top), _box(x - 13, knot, 27, tall + 1)]
        steps = [
            Step(by=base, digit=digit, text=text, at=[i, *box])
            for base, digit, text, box in zip(knots.BASES, digits, shown, boxes, strict=True)
        ]
        alt = "One knotted cord in three columns, read down each column from the left"
        return picture(image, alt), str(read[place]), None, steps

    rule = (
        "The cord color, its twist, and each gap and knot are all choices. Together they spell "
        "one big number."
    )
    return _big(rule, knots.CODE, data, read, "Cord {}", show)


class _Picks(recipes.Reader):
    """A reader that notes every choice: (base, digit, start, end) in the squashed text."""

    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.choices: list[tuple[int, int, int, int]] = []

    def pick(self, options: tuple[str, ...], skip: Collection[str] = ()) -> str:
        value, scale = self.value, self.scale
        word = super().pick(options, skip)
        start = self.at - len(recipes._squash(word))
        self.choices.append((self.scale // scale, (self.value - value) // scale, start, self.at))
        return word


def _script(
    rule: str,
    code: UnitCode,
    script: recipes.Script,
    first: str,
    where: str,
    path: Path,
    data: bytes,
) -> Trace:
    text = path.read_text()
    starts = [m.start() for m in re.finditer(rf"(?<!\S){first}(?!\S)", text.lower())]
    chunks = [text[a:b] for a, b in zip(starts, [*starts[1:], len(text)], strict=True)]
    readers = [_Picks(c.lower()) for c in chunks]
    for reader in readers:
        script(reader)
    read = [r.value % (1 << code.bits) for r in readers]

    def show(i: int, place: int) -> tuple[Piece, str, str | None, list[Step]]:
        chunk, reader = chunks[place], readers[place]
        real = [n for n, c in enumerate(chunk) if not c.isspace()]
        body = chunk[: real[reader.at - 1] + 1]
        steps = []
        for by, digit, start, end in reader.choices:
            a, b = real[start], real[end - 1] + 1
            steps.append(Step(by=by, digit=digit, text=body[a:b], at=_span(i, a, b)))
        mixed = (
            "The text has room for a larger number, so the writer adds noise above the lowest "
            f"{code.bits} bits."
        )
        return Piece(text=body), str(reader.value), mixed, steps

    return _big(rule, code, data, read, where, show)


def _recipes(path: Path, data: bytes) -> Trace:
    rule = (
        "Every ingredient, amount and wording is picked from a list, and each pick is one digit "
        "of a big number."
    )
    return _script(rule, recipes.CODE, recipes._recipe, "serves", "Recipe {}", path, data)


def _source_code(path: Path, data: bytes) -> Trace:
    rule = (
        "Every name, number and line order is picked from a list, and each pick is one digit of "
        "a big number."
    )
    return _script(rule, source_code.CODE, source_code._function, "def", "Function {}", path, data)


def _dna(path: Path, data: bytes) -> Trace:
    records = path.read_text().split(">")[1:]
    reads = ["".join(r.split("\n")[1:]) for r in records]
    units = [sum(dna.BASES.index(c) << 2 * i for i, c in enumerate(r)) ^ dna.MASK for r in reads]
    pieces: list[Piece] = []
    seen: list[int] = []
    letters = []
    for place, offset, letter in find(dna.CODE, data, units):
        if place not in seen:
            seen.append(place)
            pieces.append(Piece(text=">" + records[place].rstrip()))
        head = pieces[seen.index(place)]["text"].index("\n") + 1
        low = 8 * (dna.CODE.width - 1 - offset)
        letter["mask"] = dna.MASK >> low & 255
        letter["where"] = f"Read {place + 1}"
        for base in range(low // 2, low // 2 + 4)[::-1]:
            char = reads[place][base]
            at = head + base + base // dna.LINE
            letter["symbols"].append(
                Symbol(
                    text=char,
                    at=[seen.index(place), at, at + 1],
                    bits=f"{dna.BASES.index(char):02b}",
                    places=unit_places([2 * base + 1, 2 * base], dna.CODE.width, offset),
                )
            )
        letters.append(letter)
    return Trace(
        kind="bits",
        rule="Each base holds two bits: A is 00, C is 01, G is 10 and T is 11.",
        pieces=pieces,
        letters=letters,
        units=[],
    )


def _card_decks(path: Path, data: bytes) -> Trace:
    lines = path.read_text().splitlines()
    letters, used = numbers(
        card_decks.CODE, data, [card_decks._rank(t.split()) for t in lines], "Deck {}"
    )
    units = []
    for piece, place in enumerate(used):
        left, steps = card_decks.CARDS.copy(), []
        for i, card in enumerate(lines[place].split()):
            steps.append(
                Step(by=len(left), digit=left.index(card), text=card, at=[piece, 3 * i, 3 * i + 2])
            )
            left.remove(card)
        number = card_decks._rank(lines[place].split())
        units.append(Unit(hex=f"{number:057x}", decimal=str(number), mixed=None, steps=steps))
    return Trace(
        kind="number",
        rule="The order of 52 cards holds one number of 225 bits. "
        "Each division picks one card from the cards that are left.",
        pieces=[Piece(text=lines[place]) for place in used],
        letters=letters,
        units=units,
    )


TRACERS: dict[str, Tracer] = {
    "dna": _dna,
    "card_decks": _card_decks,
    "emoji": _emoji,
    "midi": _midi,
    "typography": _typography,
    "bookshelf": _bookshelf,
    "weaving": _weaving,
    "zero_width": _zero_width,
    "maze": _maze,
    "origami": _origami,
    "knitting": _knitting,
    "gpx": _gpx,
    "calendar": _calendar,
    "file_metadata": _file_metadata,
    "qr_codes": _qr_codes,
    "barcodes": _barcodes,
    "word_story": _word_story,
    "chess_games": _chess_games,
    "rubiks_cube": _rubiks_cube,
    "sudoku": _sudoku,
    "beads": _beads,
    "knots": _knots,
    "recipes": _recipes,
    "source_code": _source_code,
}
