"""The puzzles of the dashboard: one short word in each, without scramble or error correction.

Each function returns the picture or text that the reader sees, and a trace for the answer.
The page takes the answer from the trace, so it has no second copy that could be wrong.
"""

import base64
from collections.abc import Callable

from cds.methods.dna import BASES
from cds.methods.morse_blinks import CODES
from dashboard.trace import Letter, Piece, Symbol, Trace

Made = tuple[str, Trace]
WORDS = {"dna": "snow", "maze": "bells", "morse": "ride"}
CELL = 40  # maze, in units of the drawing
BEAT = 14  # Morse timeline


def _letter(ch: str, where: str, symbols: list[Symbol]) -> Letter:
    return Letter(ch=ch, byte=ord(ch), key=0, stored=ord(ch), mask=0, where=where, symbols=symbols)


def _trace(rule: str, piece: Piece, letters: list[Letter]) -> Trace:
    return Trace(kind="bits", rule=rule, pieces=[piece], letters=letters, units=[])


def dna(word: str) -> Made:
    strand, letters = "", []
    for i, ch in enumerate(word):
        symbols = []
        for pair in range(4):
            bits = f"{ord(ch):08b}"[2 * pair : 2 * pair + 2]
            base, at = BASES[int(bits, 2)], len(strand)
            places: list[int | None] = [7 - 2 * pair, 6 - 2 * pair]
            symbols.append(Symbol(text=base, at=[0, at, at + 1], bits=bits, places=places))
            strand += base
        letters.append(_letter(ch, f"Bases {4 * i + 1} to {4 * i + 4}", symbols))
    trace = _trace("Each base holds two bits.", Piece(text=strand), letters)
    return f'<pre class="carrier strand" tabindex="0" aria-label="DNA">{strand}</pre>', trace


def maze(word: str) -> Made:
    """The top row and the left column are free, so every cell has a way to the entrance."""
    across, down, edge = 9, len(word) + 1, 30
    width, height = across * CELL + 2 * edge, down * CELL + 2 * edge
    walls = [f"M{edge} {edge + CELL}V{edge + down * CELL}H{edge + across * CELL}"]
    walls.append(f"M{edge + CELL} {edge}H{edge + across * CELL}V{edge + (down - 1) * CELL}")
    letters = []
    for row, ch in enumerate(word, 1):
        symbols = []
        for col, bit in enumerate(f"{ord(ch):08b}", 1):
            x, y = edge + col * CELL, edge + row * CELL
            # A closed side is a wall: the north side for a 1 and the west side for a 0.
            walls.append(f"M{x} {y}h{CELL}" if bit == "1" else f"M{x} {y}v{CELL}")
            symbols.append(
                Symbol(
                    text="west" if bit == "1" else "north",
                    at=[0, x, y, CELL, CELL],
                    bits=bit,
                    places=[8 - col],
                )
            )
        letters.append(_letter(ch, f"Row {row}", symbols))
    label = 'font-family="sans-serif" font-size="13" fill="#2B2A24" text-anchor="middle"'
    names = "".join(
        f'<text x="{edge - 14}" y="{edge + (r + 0.5) * CELL + 5}" {label}>{r}</text>'
        for r in range(1, down)
    )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}"><path fill="#fffdf6" d="M0 0H{width}V{height}H0z"/>'
        f'<path fill="#e4dcc6" d="M{edge} {edge}h{across * CELL}v{CELL}'
        f'h{-(across - 1) * CELL}v{(down - 1) * CELL}h{-CELL}z"/>{names}'
        f'<path fill="none" stroke="#2B2A24" stroke-width="4" stroke-linecap="square" '
        f'd="{"".join(walls)}"/></svg>'
    )
    uri = "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()
    alt = f"A maze of {len(word)} numbered rows with 8 cells each, a free row above and a free "
    alt += "column on the left"
    piece = Piece(img=uri, w=width, h=height, alt=alt)
    page = f'<img class="puzzle-maze" src="{uri}" width="{width}" height="{height}" alt="{alt}">'
    trace = _trace("An opening to the west is 1, and an opening to the north is 0.", piece, letters)
    return page, trace


def morse(word: str) -> Made:
    """One lamp. A row of the timeline is one letter: two signs of four bits each."""
    rows, letters, blocks = [], [], []
    height, edge = 40, 28
    for row, ch in enumerate(word):
        beats, symbols, y = "", [], row * height + 8
        for half in range(2):
            value = ord(ch) >> 4 * (1 - half) & 15
            on = "0".join("1" if sign == "." else "111" for sign in CODES[value])
            box = [0, edge + len(beats) * BEAT - 4, y - 4, len(on) * BEAT + 8, 32]
            symbols.append(
                Symbol(
                    text=CODES[value].replace(".", "\u2022").replace("-", "\u2014"),
                    at=list(map(float, box)),
                    bits=f"{value:04b}",
                    places=[7 - 4 * half - i for i in range(4)],
                )
            )
            beats += on + "000"
        for at, beat in enumerate(beats):
            if beat == "1" and (at == 0 or beats[at - 1] == "0"):
                length = beats.index("0", at) - at
                blocks.append(f"M{edge + at * BEAT} {y}h{length * BEAT}v24h{-length * BEAT}z")
        rows.append(beats)
        letters.append(_letter(ch, f"Row {row + 1} of the timeline", symbols))
    width = edge + max(map(len, rows)) * BEAT
    names = "".join(
        f'<text x="8" y="{r * height + 25}" font-family="sans-serif" font-size="13" '
        f'fill="#F8F8F2">{r + 1}</text>'
        for r in range(len(rows))
    )
    view = f'viewBox="0 0 {width} {height * len(rows)}"'
    drawn = f'{names}<path fill="#e8a33d" d="{"".join(blocks)}"/>'
    background = f'<path fill="#181915" d="M0 0H{width}V{height * len(rows)}H0z"/>'
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" {view} width="{width}" '
        f'height="{height * len(rows)}">{background}{drawn}</svg>'
    )
    uri = "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()
    alt = f"Timeline of the lamp in {len(rows)} rows. Each row has two groups of flashes."
    signs = (
        "; ".join(
            f"row {r + 1}: " + ", then ".join(s["text"] for s in letter["symbols"])
            for r, letter in enumerate(letters)
        )
        .replace("\u2022", "short ")
        .replace("\u2014", "long ")
    )
    page = (
        f'<div class="scroll" tabindex="0" role="group" aria-label="Timeline of the lamp">'
        f'<svg class="beats" {view} width="{width}" height="{height * len(rows)}" role="img" '
        f'aria-label="{alt} In words, {signs}" data-rows="{" ".join(rows)}" data-beat="{BEAT}" '
        f'data-edge="{edge}" data-row="{height}">{background}{drawn}'
        f'<path class="head" d="M0 4v32" hidden /></svg></div>'
    )
    piece = Piece(img=uri, w=width, h=height * len(rows), alt=alt)
    return page, _trace("Each Morse sign holds four bits.", piece, letters)


def morse_table() -> str:
    cells = "".join(
        f"<li><b>{code.replace('.', '\u2022').replace('-', '\u2014')}</b> <code>{v:04b}</code></li>"
        for v, code in enumerate(CODES)
    )
    return f'<ul class="key">{cells}</ul>'


def dna_table() -> str:
    cells = "".join(f"<li><b>{b}</b> <code>{v:02b}</code></li>" for v, b in enumerate(BASES))
    return f'<ul class="key">{cells}</ul>'


MAKERS: dict[str, Callable[[str], Made]] = {"dna": dna, "maze": maze, "morse": morse}
