"""Make the small examples on the dashboard from the "Jingle Bells" sample.

Each method encodes the sample and decodes it again, and the script stops if the text differs.
The result is out/examples.json: one HTML fragment per method, with all media inside it.
In a fragment, <mark> and class="ov" show where the data is. The page keeps them plain until
the reader asks for them.
"""

import base64
import colorsys
import html
import io
import json
import math
import re
import stat
import subprocess
import tarfile
import tempfile
import time
import wave
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path

import mido
import numpy as np
from PIL import Image, ImageDraw

from cds.methods import (
    _words,
    bird_song,
    bookshelf,
    christmas_lights,
    color_blinks,
    landscape,
    maze,
    pixel_video,
    recipes,
)
from cds.methods import source_code as code_file
from cds.registry import METHODS
from dashboard import views
from dashboard.views import drawn, esc, mark, marked, pre

ROOT = Path(__file__).parent.parent
SAMPLE = (ROOT / "samples/jingle_bells.txt").read_bytes()
OUT = ROOT / "out/examples.json"
PINK, CYAN, GREEN = "#ff4d8d", "#66d9ef", "#a6e22e"


def uri(data: bytes, kind: str) -> str:
    return f"data:{kind};base64,{base64.b64encode(data).decode()}"


def picture(
    png: bytes, size: tuple[int, int], alt: str, overlay: str = "", crisp: bool = False
) -> str:
    """A picture with an optional layer of the same size on top."""
    w, h = size
    kind = 'class="crisp" ' if crisp else ""
    return (
        f'<div class="stage" style="aspect-ratio:{w}/{h}"><img {kind}src="{uri(png, "image/png")}" '
        f'width="{w}" height="{h}" alt="{esc(alt)}">{overlay}</div>'
    )


def png_bytes(image: Image.Image) -> bytes:
    data = io.BytesIO()
    image.save(data, "PNG", optimize=True)
    return data.getvalue()


def drawing(image: Image.Image, alt: str, crisp: bool = False) -> str:
    return picture(png_bytes(image), image.size, alt, crisp=crisp)


def svg(width: float, height: float, body: str, kind: str = "ov") -> str:
    return f'<svg class="{kind}" viewBox="0 0 {width:g} {height:g}" aria-hidden="true">{body}</svg>'


def ring(x: float, y: float, r: float) -> str:
    """A circle as SVG path data, so that many of them fit in one element."""
    half = f"a{r:.0f} {r:.0f} 0 1 0"
    return f"M{x - r:.0f} {y:.0f}{half} {2 * r:.0f} 0{half}-{2 * r:.0f} 0"


# ---------------------------------------------------------------- sound


def _spectrogram(path: Path, top: int) -> tuple[Image.Image, float]:
    """Time across, pitch up, 0 to top Hz. Returns the picture and the length in seconds."""
    with wave.open(str(path)) as w:
        rate = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), np.uint8).astype(np.float32) - 128
    size, columns = 1024, 1400
    starts = np.linspace(0, len(x) - size, columns).astype(int)
    frames = x[starts[:, None] + np.arange(size)] * np.hanning(size)
    level = np.abs(np.fft.rfft(frames, axis=1))[:, : top * size // rate].T[::-1]
    decibel = 20 * np.log10(level + 1e-3)
    high = np.percentile(decibel, 99.8)
    shade = np.clip((decibel - high + 45) / 45, 0, 1)
    low, full = np.array([24, 25, 21]), np.array([248, 248, 242])
    rgb = (low + shade[..., None] ** 1.3 * (full - low)).astype(np.uint8)
    image = Image.fromarray(rgb).resize((columns, 420), Image.Resampling.BILINEAR)
    return image.quantize(32), len(x) / rate


def _sound(path: Path, top: int, overlay: Callable[[float], str] | None = None) -> str:
    image, seconds = _spectrogram(path, top)
    mp3 = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-i", str(path), "-b:a", "96k", "-f", "mp3", "-"],
        capture_output=True,
        check=True,
    ).stdout
    layer = overlay(seconds) if overlay else ""
    alt = f"Spectrogram: {seconds:.0f} seconds from left to right, 0 to {top / 1000:g} kHz upwards"
    player = f'<audio controls preload="none" src="{uri(mp3, "audio/mpeg")}"></audio>'
    return picture(png_bytes(image), image.size, alt, layer) + player


def bird(path: Path) -> str:
    def overlay(seconds: float) -> str:
        top, wide, high = 10_000, 1400, 420
        width = round(bird_song.SLOT * bird_song.RATE)
        birds, starts, _ = bird_song._timetable(seconds * bird_song.RATE - bird_song.RATE / 2)
        boxes = []
        for b, start in zip(birds.tolist(), starts.tolist(), strict=True):
            low, step = bird_song.BIRDS[b][:2]
            x = start / bird_song.RATE / seconds * wide
            y = high * (1 - (low + step * 32 + 90) / top)
            box_w = width / bird_song.RATE / seconds * wide - 1
            box_h = high * (step * 32 + 180) / top
            boxes.append(f"M{x:.1f} {y:.1f}h{box_w:.1f}v{box_h:.1f}h-{box_w:.1f}z")
        return svg(wide, high, f'<path class="line" d="{"".join(boxes)}"/>')

    return _sound(path, 10_000, overlay)


# ---------------------------------------------------------------- video


def _video(path: Path, overlay: str = "") -> str:
    """A video that does not start on its own. The first frame is the still picture."""
    frame = subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-i", str(path), "-frames:v", "1"]
        + ["-c:v", "png", "-f", "image2pipe", "-"],
        capture_output=True,
        check=True,
    ).stdout
    w, h = Image.open(io.BytesIO(frame)).size
    poster = io.BytesIO()
    Image.open(io.BytesIO(frame)).convert("RGB").save(poster, "JPEG", quality=82)
    return (
        f'<div class="stage" style="aspect-ratio:{w}/{h}"><video controls muted loop playsinline '
        f'preload="none" width="{w}" height="{h}" poster="{uri(poster.getvalue(), "image/jpeg")}" '
        f'src="{uri(path.read_bytes(), "video/mp4")}"></video>{overlay}</div>'
    )


def lights(path: Path) -> str:
    rings = "".join(ring(x, y, 6) for x, y in christmas_lights._bulbs().tolist())
    layer = svg(
        christmas_lights.WIDTH, christmas_lights.HEIGHT, f'<path class="line" d="{rings}"/>'
    )
    return _video(path, layer)


# ---------------------------------------------------------------- image


def _first(folder: Path) -> Path:
    return min(folder.iterdir())


def _image(folder: Path) -> str:
    path = _first(folder)
    size = Image.open(path).size
    # The expanded view is up to 2800 device pixels; a smaller grid must be enlarged sharply.
    return picture(
        path.read_bytes(), size, "The first picture of the carrier", crisp=size[0] < 2800
    )


def painting(folder: Path) -> str:
    path = _first(folder)
    gray = np.asarray(Image.open(path).convert("RGB"), np.float64).mean(axis=2)
    high, wide = gray.shape
    mat = next(
        m
        for m in range(8, 200, 8)
        if (high - 2 * m) % 16 == 0 and m >= 0.03 * (wide - 2 * m) + 2 * landscape.BLOCK
    )
    half = landscape.BLOCK // 2
    inner = gray[mat : high - mat, mat : wide - mat]
    rows, cols = inner.shape[0] // half, inner.shape[1] // half
    quarter = inner.reshape(rows, half, cols, half).mean(axis=(1, 3))
    block = quarter.reshape(rows // 2, 2, cols // 2, 2).mean(axis=(1, 3))
    step = quarter - block.repeat(2, axis=0).repeat(2, axis=1)
    edge = (np.abs(step) > 7.5).reshape(rows // 2, 2, cols // 2, 2).any(axis=(1, 3))
    dark = (step < -1) & ~edge.repeat(2, axis=0).repeat(2, axis=1)
    layer = np.zeros((high, wide, 4), np.uint8)
    layer[mat : high - mat, mat : wide - mat] = (
        np.where(dark[..., None], (255, 77, 141, 235), (24, 25, 21, 200))
        .astype(np.uint8)
        .repeat(half, axis=0)
        .repeat(half, axis=1)
    )
    over = Image.fromarray(layer, "RGBA").quantize(4)
    image = f'<img class="ov crisp" src="{uri(png_bytes(over), "image/png")}" alt="">'
    return picture(
        path.read_bytes(),
        (wide, high),
        "A flat painting of mountains around a lake, inside a pale mat",
        image,
        crisp=True,
    )


def shelf(folder: Path) -> str:
    path = _first(folder)
    units = bookshelf.CODE.encode(SAMPLE)[: bookshelf.MAX_SHELVES]
    boxes = []
    for i, unit in enumerate(units):
        base = bookshelf.WALL_EDGE + bookshelf.FRAME + i * bookshelf.PITCH + bookshelf.OPENING
        x = bookshelf.WALL_EDGE + bookshelf.FRAME + 8
        for w, h, *_ in bookshelf._fields(unit ^ bookshelf._mask(0, i)):
            wide, high = bookshelf.THIN + 4 * w, bookshelf.LOW + 10 * h
            boxes.append(f"M{x} {base}v-{high}h{wide}v{high}z")
            x += wide + bookshelf.GAP
    size = Image.open(path).size
    layer = svg(*size, f'<path class="line thick" d="{"".join(boxes)}"/>')
    return picture(
        path.read_bytes(), size, "A drawing of a bookcase full of colourful books", layer
    )


# ---------------------------------------------------------------- text


class _Marker(recipes.Writer):
    """A writer that marks each word it chose."""

    picking = False

    def say(self, text: str) -> None:
        self.parts.append(mark(text) if self.picking else esc(text))

    def pick(self, options: tuple[str, ...], skip: tuple[str, ...] = ()) -> str:  # type: ignore[override]
        self.picking = True
        word = super().pick(options, skip)
        self.picking = False
        return word


def _scripted(module: object, count: int) -> list[tuple[str, str]]:
    """The first units of a scripted carrier (recipes, source code), with marks."""
    plain, recipes.Writer = recipes.Writer, _Marker  # type: ignore[misc]
    try:
        script = getattr(module, "_recipe", None) or code_file._function
        return recipes.write_units(SAMPLE, module.CODE, script)[:count]  # type: ignore[attr-defined]
    finally:
        recipes.Writer = plain  # type: ignore[misc]


def _strip(text: str) -> str:
    return html.unescape(re.sub(r"</?mark>", "", text))


def cookbook(path: Path) -> str:
    pages = _scripted(recipes, 2)
    cards = "".join(views.recipe(title, text) for title, text in pages)
    body = "\n\n\n".join(f"{esc(title)}\n\n{text}" for title, text in pages)
    assert path.read_text().startswith(_strip(body))
    return drawn(lambda _: cards, lambda _: pre(body, wrap=True))(path)


def python_file(path: Path) -> str:
    body = esc(code_file.HEADER) + "".join(f"\n\n{t}\n" for _, t in _scripted(code_file, 2))
    assert path.read_text().startswith(_strip(body))
    return pre(body)


def _story(path: Path) -> str:
    def chosen(sentence: re.Match[str]) -> str:
        # A fixed word such as "described" is also in a word list, so the pattern finds the slots.
        text, out, at = sentence[0], "", 0
        found = next(f for *_, p in _words._PATTERNS if (f := p.fullmatch(text.lower())))
        for start, end in sorted(found.span(slot) for slot in found.groupdict()):
            out, at = out + text[at:start] + mark(text[start:end]), end
        return out + text[at:]

    text = "\n\n".join(path.read_text().split("\n\n")[:5])
    return re.sub(r"[A-Za-z][^.]*", chosen, text)


def _invisible(path: Path) -> str:
    """All of the file, so the hidden characters are really on the page."""
    body = marked(path.read_text(encoding="utf-8").rstrip("\n"), r"\w[^\w\s.,]+")
    # The characters are after the letter, so the mark is a line there and not a shaded letter.
    return body.replace("<mark>", '<mark class="after">')


def _pages(body: Callable[[Path], str]) -> Callable[[Path], str]:
    return drawn(lambda p: views.reading(body(p)), lambda p: pre(body(p), wrap=True))


def typeset(path: Path) -> str:
    text = path.read_text()
    style = re.search(r"<style>(.*?)</style>", text, re.S)
    assert style
    rules = [r for r in style[1].strip().splitlines() if not r.startswith("body")]
    scoped = "\n".join(
        ",".join(f".typo {s}" for s in r.split("{")[0].split(",")) + "{" + r.split("{", 1)[1]
        for r in rules
    )
    # The page has its own ink colour, so the shades stay readable on this paper only.
    body = "".join(f"<p>{p}</p>" for p in re.findall(r"<p>(.*?)(?:</p>|(?=<p>)|$)", text, re.S)[:4])
    assert body
    return f'<style>{scoped}</style><div class="typo" tabindex="0">{body}</div>'


def _lines(count: int, pattern: str) -> Callable[[Path], str]:
    return lambda path: pre(marked("\n".join(path.read_text().split("\n")[:count]), pattern))


def chess_book(path: Path) -> str:
    text = "\n\n".join(path.read_text().split("\n\n")[:4])
    move = (
        r"(?<![\w\"/-])((?:[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=[QRBN])?|O-O(?:-O)?)[+#]?)(?![\w\"])"
    )
    return pre(marked(text, move), wrap=True)


# ---------------------------------------------------------------- drawings made from the file


def cards(path: Path) -> str:
    rows = []
    signs = {"S": "♠", "H": "♥", "D": "♦", "C": "♣"}
    for line in path.read_text().splitlines()[:3]:
        faces = "".join(
            f'<span class="{"red" if c[1] in "HD" else "black"}">{c[0].replace("T", "10")}'
            f"{signs[c[1]]}</span>"
            for c in line.split()
        )
        rows.append(f'<p class="deck">{faces}</p>')
    return "".join(rows)


def cubes(path: Path) -> str:
    paint = {"U": "#f8f8f2", "R": "#c23a3a", "F": "#3f9a4b"}
    paint |= {"D": "#e6c93f", "L": "#d97a2b", "B": "#3a64b8"}
    places = {"U": (3, 0), "L": (0, 3), "F": (3, 3), "R": (6, 3), "B": (9, 3), "D": (3, 6)}
    image = Image.new("RGB", (1360, 1080), "#272822")
    draw = ImageDraw.Draw(image)
    for n, line in enumerate(path.read_text().splitlines()[:4]):
        for f, face in enumerate("URFDLB"):
            for i, sticker in enumerate(line[9 * f : 9 * f + 9]):
                x = 32 + n % 2 * 670 + (places[face][0] + i % 3) * 52 + places[face][0] // 3 * 6
                y = 32 + n // 2 * 524 + (places[face][1] + i // 3) * 52 + places[face][1] // 3 * 6
                draw.rounded_rectangle((x, y, x + 47, y + 47), 8, paint[sticker])
    return drawing(image, "Four scrambled cubes, unfolded")


def vector(path: Path, overlay: str = "") -> str:
    """An SVG carrier is a picture already."""
    box = ET.fromstring(path.read_text()).get("viewBox", "").split()
    text = path.read_text().replace("\n", "")
    return (
        f'<div class="stage" style="aspect-ratio:{box[2]}/{box[3]}">'
        f'<img src="{uri(text.encode(), "image/svg+xml")}" alt="The carrier, drawn as a picture">'
        f"{overlay}</div>"
    )


def solution(svg_text: str) -> list[tuple[int, int]]:
    """The (column, row) cells of a maze file, from the entrance to the exit."""
    # One string per row below the top one; "1" is a north wall, so that cell opens west.
    rows = [f"{maze._value(m[1]):0{maze.WIDTH - 1}b}" for m in maze.ROW.finditer(svg_text)]
    x, y = maze.WIDTH - 1, len(rows)
    cells = [(x, y)]
    while x or y:
        if x and (not y or rows[y - 1][x - 1] == "1"):
            x -= 1
        else:
            y -= 1
        cells.append((x, y))
    return cells[::-1]


def labyrinth(path: Path) -> str:
    text = path.read_text()
    box = ET.fromstring(text).get("viewBox", "")
    cells = solution(text)
    # From half a cell outside the entrance to half a cell outside the exit.
    points = [(-1, 0), *cells, (cells[-1][0] + 1, cells[-1][1])]
    line = "L".join(f"{x + 0.5:g} {y + 0.5:g}" for x, y in points)
    layer = (
        f'<svg class="solution" viewBox="{box}" aria-hidden="true">'
        f'<path pathLength="1" d="M{line}"/></svg>'
    )
    return vector(path, layer)


def sky(path: Path) -> str:
    text = path.read_text()
    size = float(ET.fromstring(text).get("viewBox", "").split()[2])
    stars = re.findall(r'cx="(.*?)" cy="(.*?)" r="(.*?)"', text)
    rings = "".join(ring(float(x), float(y), float(r) + 45) for x, y, r in stars)
    return (
        '<div class="stage" style="aspect-ratio:1">'
        f'<img src="{uri(text.encode(), "image/svg+xml")}" alt="A night sky with many stars">'
        + svg(size, size, f'<path class="line" d="{rings}"/>')
        + "</div>"
    )


BEADS = {
    "a": "#d9921f", "b": "#2f5fc4", "c": "#ef7a63", "d": "#3c5a82", "e": "#d8ccb0", "f": "#4e8a4a",
    "g": "#d9b32b", "h": "#e2a73c", "i": "#4a3f94", "j": "#2f9a72", "k": "#a08e5c", "l": "#a4d63a",
    "m": "#b48ad0", "n": "#23305e", "o": "#c07a2a", "p": "#ee8fb4", "q": "#e9d3d3", "r": "#c62f35",
    "s": "#8fae87", "t": "#1f8a8c", "u": "#7a5236", "v": "#7d4cc0", "w": "#f6f4ec", "x": "#1d1d1f",
    "y": "#f0d72e", "z": "#9aa0a6",
}  # fmt: skip


def strings(path: Path) -> str:
    lines = [t for t in path.read_text().splitlines() if re.fullmatch(r"[A-Za-z]{20,}", t)][:10]
    image = Image.new("RGB", (45 * 52 + 80, len(lines) * 76 + 48), "#f5efe0")
    draw = ImageDraw.Draw(image)
    for r, line in enumerate(lines):
        y = 62 + r * 76
        draw.line((0, y, image.width, y), "#8d8874", 4)
        for c, bead in enumerate(line):
            x = 66 + c * 52
            draw.ellipse((x - 24, y - 24, x + 24, y + 24), BEADS[bead.lower()], "#2b2a24", 2)
            if bead.islower():  # frosted: a pale veil instead of a glint
                draw.ellipse((x - 14, y - 14, x + 14, y + 14), None, "#f5efe0", 6)
            else:
                draw.ellipse((x - 12, y - 14, x - 2, y - 6), "#ffffff")
    return drawing(image, "Ten strings of coloured glass beads")


def cloth(path: Path) -> str:
    rows = [t for t in path.read_text().splitlines() if re.fullmatch(r"[0-9a-f]{64}", t)]
    bits = np.array([[int(b) for b in f"{int(t, 16):0256b}"] for t in rows], bool)
    warp, weft = np.array([43, 42, 36], np.uint8), np.array([236, 226, 200], np.uint8)
    cells = np.where(bits[..., None], warp, weft).repeat(5, axis=0).repeat(5, axis=1)
    cells[::5] = (cells[::5] * 0.86).astype(np.uint8)
    cells[:, ::5] = (cells[:, ::5] * 0.86).astype(np.uint8)
    alt = "Woven cloth with a random pattern of dark and pale ends"
    return drawing(Image.fromarray(cells), alt, crisp=True)


def cords(path: Path) -> str:
    paint = {
        "W": "#f6f4ec", "B": "#6f4a2d", "R": "#b8323a", "N": "#26356b", "G": "#3f8a4c",
        "Y": "#e6c93f", "O": "#b8862f", "P": "#e58fb0", "K": "#1d1d1f", "T": "#c0a070",
        "L": "#a993d0", "M": "#7a2438", "C": "#e4d8b4", "V": "#6b46b0", "D": "#8a8d90",
        "U": "#a8532a",
    }  # fmt: skip
    lines = [t for t in path.read_text().splitlines() if re.match(r"[A-Z][SZ] \w{66}$", t)][:24]
    image = Image.new("RGB", (2480, 2000), "#f5efe0")
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((40, 36, 2440, 64), 14, "#6f4a2d")
    for c, line in enumerate(lines):
        x, y, tint, knots = 92 + c * 100, 68.0, paint[line[0]], []
        for i in range(3, 69, 2):
            y += 4.4 * ("abcdefghi".index(line[i].lower()) + 1)
            turns = {"S": 1, "E": 2}.get(line[i + 1]) or int(line[i + 1])
            knots.append((x - 12, y, x + 12, y + 8 + 3.2 * turns))
            y = knots[-1][3]
        draw.line((x, 64, x, y + 28), tint, 6)
        for knot in knots:
            draw.rounded_rectangle(knot, 4, tint, "#2b2a24", 2)
        assert y + 28 < image.height
    return drawing(image, "Coloured cords with many knots, hanging from a bar")


def creases(path: Path) -> str:
    sheets = [t for t in path.read_text().splitlines() if t.count("/") == 15][:3]
    cell, side = 48, 48 * 16
    image = Image.new("RGB", (3 * (side + 48) + 48, side + 96), "#f5efe0")
    draw = ImageDraw.Draw(image)
    for n, sheet in enumerate(sheets):
        left = 48 + n * (side + 48)
        draw.rectangle((left, 48, left + side, 48 + side), "#fffdf6", "#2b2a24", 4)
        for r, group in enumerate(sheet.split("/")):
            bits = f"{int(group, 16):032b}"
            for c in range(16):
                x, y = left + (c + 1) * cell, 48 + (r + 1) * cell
                if c < 15:
                    _crease(draw, (x, y - cell, x, y), bits[2 * c] == "1")
                if r < 15:
                    _crease(draw, (x - cell, y, x, y), bits[2 * c + 1] == "1")
    return drawing(image, "Three crease patterns: solid lines fold up, dashed lines fold down")


def _crease(draw: ImageDraw.ImageDraw, line: tuple[int, int, int, int], up: bool) -> None:
    x0, y0, x1, y1 = line
    if up:
        draw.line(line, "#b8124a", 4)
        return
    for i in range(3):
        a, b = (i + 0.2) / 3, (i + 0.8) / 3
        dash = (x0 + (x1 - x0) * a, y0 + (y1 - y0) * a, x0 + (x1 - x0) * b, y0 + (y1 - y0) * b)
        draw.line(dash, "#0b6e85", 4)


def piano_roll(path: Path) -> str:
    ticks, notes, open_notes = 0, [], dict[int, tuple[int, int]]()
    for message in mido.merge_tracks(mido.MidiFile(path).tracks):
        ticks += message.time
        if message.type == "note_on" and message.velocity:
            open_notes[message.note] = (ticks, message.velocity)
        elif message.type in ("note_on", "note_off") and message.note in open_notes:
            start, force = open_notes.pop(message.note)
            notes.append((start, ticks, message.note, force))
    bars = 8
    image = Image.new("RGB", (2600, 840), "#272822")
    draw = ImageDraw.Draw(image)
    low, high = min(n[2] for n in notes), max(n[2] for n in notes)
    unit = 800 / (high - low + 1)
    for start, end, note, force in notes:
        if start < bars * 1920:
            x0, x1 = (20 + t / (bars * 1920) * 2560 for t in (start, end))
            y = 820 - (note - low + 1) * unit
            shade = 90 + force
            draw.rectangle((x0, y + 2, x1 - 2, y + unit - 2), (shade, shade, shade - 12))
    return drawing(image, "Piano roll of the first eight bars, four voices, louder notes brighter")


def terrain(path: Path) -> str:
    rows = [t.split() for t in path.read_text().splitlines()]
    points = np.array([[float(v) for v in r[1:4]] for r in rows if r and r[0] == "v"])
    faces = [[int(v.split("/")[0]) - 1 for v in r[1:]] for r in rows if r and r[0] == "f"]
    x = (points[:, 0] - points[:, 2]) * 0.87
    y = (points[:, 0] + points[:, 2]) * 0.42 - points[:, 1] * 0.55
    x, y = x - x.min(), y - y.min()
    scale = 2320 / x.max()
    image = Image.new("RGB", (2400, int(y.max() * scale) + 80), "#272822")
    draw = ImageDraw.Draw(image)
    depth = points[:, 0] + points[:, 2]
    for face in sorted(faces, key=lambda f: float(depth[f].sum())):
        corner = [(40 + float(x[i]) * scale, 40 + float(y[i]) * scale) for i in face]
        a, b = points[face[1]] - points[face[0]], points[face[-1]] - points[face[0]]
        normal = np.cross(a, b)
        light = abs(float(normal[1] * 0.7 + normal[0] * 0.5)) / (
            float(np.linalg.norm(normal)) + 1e-9
        )
        tone = tuple(int(255 * v) for v in colorsys.hsv_to_rgb(0.47, 0.35, 0.25 + 0.6 * light))
        draw.polygon(corner, tone)
        # An outline wider than 1 goes inwards, so two faces would double it.
        draw.line([*corner, corner[0]], "#1a1b17", 2)
    return drawing(image, "The mesh, drawn as a landscape of flat faces")


def listing(path: Path) -> str:
    """The archive as `tar tvf` prints it."""
    rows = []
    with tarfile.open(path) as tar:
        for m in list(tar)[:18]:
            date = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(m.mtime))
            mode = stat.filemode(stat.S_IFREG | m.mode)
            who = f"{m.uid}/{m.gid}"
            rows.append(f"{mark(mode)} {mark(who)}{' ' * (17 - len(who))} 0 {mark(date)} {m.name}")
    return pre("\n".join(rows))


# The last digit is random. The wind direction has two decimals, and its data is 7 bits in steps
# of 0.1 degree, so its whole degrees hold data too.
WEATHER_DATA = r"(?<=,)(?:\d+\.(\d\d)|(\d+\.\d))(?=\d,)"


def _short(count: int, wrap: bool = False) -> Callable[[Path], str]:
    return lambda p: pre(esc("\n".join(p.read_text().splitlines()[:count])), wrap)


MAKERS: dict[str, Callable[[Path], str]] = {
    "modem": lambda p: _sound(p, 16_000),
    "melody": lambda p: _sound(p, 16_000),
    "bird_song": bird,
    "pixel_video": _video,
    "color_blinks": _video,
    "morse_blinks": _video,
    "christmas_lights": lights,
    "pixel_grid": _image,
    "qr_codes": _image,
    "barcodes": _image,
    "landscape": painting,
    "bookshelf": shelf,
    "emoji": _short(8, wrap=True),
    "zero_width": _pages(_invisible),
    "word_story": _pages(_story),
    "dna": drawn(views.bases, _short(12)),
    "typography": typeset,
    "recipes": cookbook,
    "source_code": python_file,
    "chess_games": drawn(views.game, chess_book),
    "card_decks": cards,
    "rubiks_cube": cubes,
    "maze": labyrinth,
    "sudoku": drawn(views.sudoku_page, _lines(35, r"\b[1-9]{9}\b")),
    "knitting": drawn(
        views.knit_chart,
        _lines(9, r"(?<=[:,] )(?:P\d|K\d\b|YO|K2tog|SSK|C\d[FB])(?=[,.\n]|$)"),
    ),
    "beads": strings,
    "weaving": cloth,
    "knots": cords,
    "origami": creases,
    "midi": piano_roll,
    "gpx": drawn(views.track, _lines(26, views.GPX_DATA)),
    "calendar": drawn(
        views.calendar,
        _lines(56, r"(?:DTSTART|DTEND|CREATED|LAST-MODIFIED|TRANSP|CLASS|STATUS|PRIORITY):(.*)"),
    ),
    "mesh": terrain,
    "star_map": sky,
    "file_metadata": drawn(views.files, listing, "Show the list that tar prints"),
    "weather_log": drawn(views.weather, _lines(28, WEATHER_DATA)),
}


def sample(name: str) -> bytes:
    """The data of one example."""
    method = {"pixel_video": pixel_video, "color_blinks": color_blinks}.get(name)
    if not method:
        return SAMPLE
    # One copy fits in one data frame, a clip too short to see. 30 data frames are 2 seconds.
    size = 30 * (method.FRAME_BYTES - pixel_video.META_BYTES)
    copies: int = math.ceil(size / (1 + method.PARITY) / len(SAMPLE))
    return SAMPLE * copies


def main() -> None:
    examples = {}
    with tempfile.TemporaryDirectory() as folder:
        for name, method in METHODS.items():
            path = Path(folder) / (name + method.ext)
            data = sample(name)
            method.encode(data, path)
            if method.decode(path) != data:
                raise SystemExit(f"{name}: the sample did not come back")
            files = [path] if path.is_file() else sorted(path.iterdir())
            size = sum(f.stat().st_size for f in files)
            page = MAKERS[name](path)
            examples[name] = {
                "html": page,
                "bytes": size,
                "files": len(files),
                "text_bytes": len(data),
            }
            print(name, size, len(page), flush=True)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(examples, ensure_ascii=False))


if __name__ == "__main__":
    main()
