"""The letter panels of the dashboard against the bytes that the real decoders read."""

import html
from collections.abc import Callable
from pathlib import Path

import pytest

from cds import ecc
from cds.ecc import UnitCode
from cds.methods import (
    bird_song,
    chess_games,
    landscape,
    mesh,
    modem,
    morse_blinks,
    pixel_grid,
    pixel_video,
    recipes,
    rubiks_cube,
    source_code,
    star_map,
    weather_log,
)
from cds.registry import METHODS
from dashboard import examples, trace, trace_streams, trace_units

# How the reader gets the number of a unit back from the number that the symbols spell.
UNDO: dict[str, Callable[[int], int]] = {
    "rubiks_cube": lambda n: n ^ rubiks_cube.MASK,
    "chess_games": lambda n: (n >> 5) ^ chess_games._mask(n & 31),
    "recipes": lambda n: n % (1 << recipes.CODE.bits),
    "source_code": lambda n: n % (1 << source_code.CODE.bits),
}

# Where each stream decoder looks up recover().
STREAMS = {
    "modem": modem,
    "melody": modem,
    "bird_song": bird_song,
    "pixel_video": pixel_video,
    "color_blinks": pixel_video,
    "morse_blinks": morse_blinks,
    "christmas_lights": None,
    "pixel_grid": pixel_grid,
    "landscape": landscape,
    "mesh": mesh,
    "star_map": star_map,
    "weather_log": weather_log,
}


def test_every_method_has_one_tracer() -> None:
    assert trace_streams.TRACERS.keys() == STREAMS.keys()
    assert trace_streams.TRACERS.keys() | trace_units.TRACERS.keys() == METHODS.keys()
    assert not trace_streams.TRACERS.keys() & trace_units.TRACERS.keys()


def _captured(
    name: str, path: Path, data: bytes, patch: pytest.MonkeyPatch
) -> Callable[[int], int]:
    """Run the real decoder. Return the byte of the frame that it read before correction."""
    streams: list[bytes] = []
    bodies: dict[int, bytes] = {}
    width = 1
    real_recover, real_decode = ecc.recover, UnitCode.decode

    def recover(coded: bytes, *rest: object, **more: object) -> bytes:
        out = real_recover(coded, *rest, **more)  # type: ignore[arg-type]
        streams.append(coded)
        return out

    def decode(self: UnitCode, units: object) -> bytes:
        nonlocal width
        found = list(units)  # type: ignore[call-overload]
        width = self.width
        bodies.update(part for part in map(self._split, found) if part)
        return real_decode(self, found)

    if name in STREAMS:
        module = STREAMS[name] or __import__(f"cds.methods.{name}", fromlist=["recover"])
        patch.setattr(module, "recover", recover)
    else:
        patch.setattr(UnitCode, "decode", decode)
    assert METHODS[name].decode(path) == data
    patch.undo()
    if name in STREAMS:
        return lambda at: streams[-1][ecc.STREAM_HEADER + at]
    return lambda at: bodies[at // width][at % width]


def _number(unit: trace.Unit) -> int:
    """The number, rebuilt from the steps as a decoder does it."""
    number, scale = 0, 1
    for step in unit["steps"]:
        assert 0 <= step["digit"] < step["by"]
        number += step["digit"] * scale
        scale *= step["by"]
    return number


@pytest.mark.parametrize("name", METHODS)
def test_panel_shows_what_the_decoder_reads(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = examples.sample(name)
    path = tmp_path / ("carrier" + METHODS[name].ext)
    METHODS[name].encode(data, path)
    shown = trace.trace(name, path, data)
    read = _captured(name, path, data, monkeypatch)

    assert "".join(letter["ch"] for letter in shown["letters"]) == trace.WORD
    for (at, _), letter in zip(trace.frame_bytes(data), shown["letters"], strict=True):
        assert letter["byte"] ^ letter["key"] == letter["stored"]
        if shown["kind"] == "bits":
            assert trace.value(letter) == read(at)
            # Only a landscape block can read wrong: a strong painted edge covers its shading.
            assert name == "landscape" or read(at) == letter["stored"]
        else:
            start, end = letter["mark"]
            assert int(shown["units"][letter["unit"]]["hex"][start:end], 16) == read(at)
            assert read(at) == letter["stored"]
    for unit in shown["units"]:
        undo = UNDO.get(name, lambda number: number)
        assert (name in UNDO) == bool(unit["mixed"])
        assert undo(int(unit["decimal"])) == int(unit["hex"], 16)
        assert not unit["steps"] or _number(unit) == int(unit["decimal"])

    files = [path] if path.is_file() else sorted(path.iterdir())
    text = b"".join(f.read_bytes() for f in files if f.suffix != ".tar").decode("utf-8", "ignore")
    symbols = [s for letter in shown["letters"] for s in letter["symbols"]]
    for item in symbols + [s for unit in shown["units"] for s in unit["steps"]]:
        if item["at"] is None:
            continue
        piece = shown["pieces"][int(item["at"][0])]
        if "text" in piece:
            start, end = map(int, item["at"][1:])
            assert piece["text"][start:end] == html.unescape(item["text"])
        else:
            x, y, w, h = item["at"][1:]
            assert 0 <= x < x + w <= piece["w"] and 0 <= y < y + h <= piece["h"]
    for piece in shown["pieces"]:
        assert ("text" in piece) != ("img" in piece)
        if "text" in piece and name not in ("midi", "file_metadata"):  # binary files
            assert all(line in text for line in piece["text"].split("\n"))
