"""Show where each letter of "Jingle" is in every carrier: out/traces.json for the dashboard.

Run it with `python -m dashboard.trace`. A trace has one shape for all methods, see Trace.
The values in it are read from the carrier file, not computed from the letters, so the test
can compare them with the bytes that the real decoder reads.
"""

import base64
import io
import json
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import NotRequired, TypedDict

from PIL import Image

from cds import ecc, frame
from cds.registry import METHODS
from dashboard.examples import ROOT, sample

WORD = "Jingle"
OUT = ROOT / "out/traces.json"


class Piece(TypedDict):
    """An enlarged part of the carrier: a text or a picture."""

    text: NotRequired[str]
    img: NotRequired[str]  # data URI
    w: NotRequired[int]
    h: NotRequired[int]
    alt: NotRequired[str]


class Symbol(TypedDict):
    text: str  # what the reader sees: "G", "red", "2.6 kHz, short"
    at: list[float] | None  # [piece, start, end] in a text, [piece, x, y, w, h] in a picture
    bits: str  # the bits that this symbol holds, as read from the carrier
    places: list[int | None]  # for each bit: its place in the byte, 7 to 0, or None


class Letter(TypedDict):
    ch: str
    byte: int
    key: int  # the scramble byte
    stored: int  # byte ^ key
    mask: int  # a second public XOR that some methods apply, else 0
    where: str
    symbols: list[Symbol]  # empty for the kind "number"
    unit: NotRequired[int]  # for the kind "number": position in Trace.units
    mark: NotRequired[list[int]]  # start and end of the two hex digits in Unit.hex


class Step(TypedDict):
    """One division: number = by * rest + digit. The rest goes to the next step."""

    by: int
    digit: int
    text: str
    at: list[float] | None


class Unit(TypedDict):
    hex: str
    decimal: str  # the number that is written, after the second mix if there is one
    mixed: str | None  # one sentence on how decimal follows from hex, or None
    steps: list[Step]  # least significant first; empty if the decimal digits are written as is


class Trace(TypedDict):
    kind: str  # "bits": a letter has its own symbols; "number": it is part of one big number
    rule: str  # one or two sentences: what a symbol is and how many bits it holds
    pieces: list[Piece]
    letters: list[Letter]
    units: list[Unit]


Tracer = Callable[[Path, bytes], Trace]


def frame_bytes(data: bytes) -> list[tuple[int, Letter]]:
    """The position in the frame of each letter of WORD, and a Letter without symbols."""
    start = frame.HEADER + data.index(WORD.encode())
    stored = frame.pack(data)
    return [
        (
            start + i,
            Letter(
                ch=ch,
                byte=ord(ch),
                key=ord(ch) ^ stored[start + i],
                stored=stored[start + i],
                mask=0,
                where="",
                symbols=[],
            ),
        )
        for i, ch in enumerate(WORD)
    ]


def coded_bytes(data: bytes) -> list[tuple[int, Letter]]:
    """The same for the byte stream that ecc.protect() returns."""
    return [(ecc.STREAM_HEADER + at, letter) for at, letter in frame_bytes(data)]


def value(letter: Letter) -> int:
    """The stored byte, rebuilt from the symbols alone."""
    found = {
        place: int(bit)
        for s in letter["symbols"]
        for bit, place in zip(s["bits"], s["places"], strict=True)
        if place is not None
    }
    assert sorted(found) == list(range(8)), letter
    return sum(bit << place for place, bit in found.items()) ^ letter["mask"]


def stream_places(first: int, count: int, coded: int) -> list[int | None]:
    """Places of the stream bits first, first + 1, ... in the byte number coded."""
    ends = [7 - (n - 8 * coded) for n in range(first, first + count)]
    return [p if 0 <= p < 8 else None for p in ends]


def unit_places(positions: Sequence[int], width: int, offset: int) -> list[int | None]:
    """The same for a numbered unit: positions count from its lowest bit."""
    low = 8 * (width - 1 - offset)
    return [p - low if 0 <= p - low < 8 else None for p in positions]


def picture(image: Image.Image, alt: str, kind: str = "PNG") -> Piece:
    data = io.BytesIO()
    if kind == "JPEG":
        image.convert("RGB").save(data, kind, quality=88)
    else:
        image.save(data, kind, optimize=True)
    text = base64.b64encode(data.getvalue()).decode()
    uri = f"data:image/{kind.lower()};base64,{text}"
    return Piece(img=uri, w=image.width, h=image.height, alt=alt)


def trace(name: str, path: Path, data: bytes) -> Trace:
    from dashboard import trace_streams, trace_units

    return (trace_streams.TRACERS | trace_units.TRACERS)[name](path, data)


def main() -> None:
    traces = {}
    with tempfile.TemporaryDirectory() as folder:
        for name, method in METHODS.items():
            path = Path(folder) / (name + method.ext)
            data = sample(name)
            method.encode(data, path)
            traces[name] = trace(name, path, data)
            print(name, len(json.dumps(traces[name])), flush=True)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(traces, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
