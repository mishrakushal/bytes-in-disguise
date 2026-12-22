import base64
import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from itertools import combinations
from pathlib import Path

import numpy as np
import pytest

from cds.methods import zero_width
from cds.methods.pixel_video import read_video
from cds.registry import METHODS
from dashboard import build, examples, puzzles

ROOT = Path(__file__).parent.parent


def test_page_holds_the_official_results() -> None:
    page = (ROOT / "dashboard/index.html").read_text(encoding="utf-8")
    found = re.search(r'<script type="application/json" id="data">(.*?)</script>', page, re.S)
    assert found
    shown = json.loads(found[1])
    results = json.loads((ROOT / "results/results.json").read_text(encoding="utf-8"))
    award = json.loads((ROOT / "awards.json").read_text(encoding="utf-8"))["most_creative"]
    assert shown["award"] == award and award in {None, *METHODS}
    assert {m["name"] for m in shown["methods"]} == set(METHODS)
    for key, value in results.items():
        if key != "methods":
            assert shown[key] == value
    for page_method, method in zip(shown["methods"], results["methods"], strict=True):
        assert page_method | method == page_method


@pytest.mark.parametrize(
    "name", ["pixel_video", "color_blinks", "morse_blinks", "christmas_lights"]
)
def test_video_example_moves(name: str, tmp_path: Path) -> None:
    clip = tmp_path / "clip.mp4"
    METHODS[name].encode(examples.sample(name), clip)
    probe = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0"]
    seconds = subprocess.run([*probe, str(clip)], capture_output=True, check=True).stdout
    assert float(seconds) > 1
    frames = [y.astype(int) for y, _, _ in read_video(clip, 640, 352)]
    picked = [frames[i * len(frames) // 4] for i in range(4)]
    for before, after in combinations(picked, 2):
        # A large change of brightness, which compression noise cannot make.
        assert (np.abs(after - before) > 40).mean() > 0.001


Point = tuple[int, int]


def _walls(svg_text: str) -> set[tuple[Point, Point]]:
    """Every wall of one cell length, from the path commands alone."""
    walls: set[tuple[Point, Point]] = set()
    for element in ET.fromstring(svg_text).iter("{http://www.w3.org/2000/svg}path"):
        tokens = iter(re.findall(r"[MmHhVv]|-?\d+", element.attrib["d"]))
        x = y = 0
        for command in tokens:
            value = int(next(tokens))
            if command in "Mm":
                dx = x if command == "m" else 0
                dy = y if command == "m" else 0
                x, y = dx + value, dy + int(next(tokens))
                continue
            assert command in "HhVv"
            old = x if command in "Hh" else y
            new = old + value if command.islower() else value
            for i in range(min(old, new), max(old, new)):
                walls.add(((i, y), (i + 1, y)) if command in "Hh" else ((x, i), (x, i + 1)))
            x, y = (new, y) if command in "Hh" else (x, new)
    return walls


def test_maze_solution(tmp_path: Path) -> None:
    path = tmp_path / "maze.svg"
    METHODS["maze"].encode(examples.sample("maze"), path)
    text = path.read_text()
    walls = _walls(text)
    w, h = max(a[0] for a, _ in walls), max(a[1] for a, _ in walls)
    # A perfect maze: one wall for each inner cell, and the border with two openings.
    assert len(walls) == (w - 1) * (h - 1) + 2 * (w + h) - 2
    sides = {((x, y), (x, y + 1)): (min(x, w - 1), y) for x in (0, w) for y in range(h)}
    entrance, leave = (cell for side, cell in sorted(sides.items()) if side not in walls)
    cells = examples.solution(text)
    assert (cells[0], cells[-1]) == (entrance, leave)
    for (ax, ay), (bx, by) in zip(cells, cells[1:], strict=False):
        assert abs(ax - bx) + abs(ay - by) == 1
        x, y = max(ax, bx), max(ay, by)
        crossed = ((x, y), (x, y + 1)) if ay == by else ((x, y), (x + 1, y))
        assert crossed not in walls
    box = ET.fromstring(text).attrib["viewBox"]
    assert f'<svg class="solution" viewBox="{box}"' in examples.labyrinth(path)


LYRICS = (ROOT / "samples/jingle_bells.txt").read_bytes()


@pytest.fixture(scope="module")
def page() -> str:
    return (ROOT / "dashboard/index.html").read_text(encoding="utf-8")


class _Text(HTMLParser):
    """The text of the page. The examples are in <template> elements, so they are not in it."""

    def __init__(self, page: str) -> None:
        super().__init__()
        self.closed: list[str] = []
        self.text = ""
        self.feed(page)

    def handle_starttag(self, tag: str, attrs: object) -> None:
        if tag in ("script", "style", "template"):
            self.closed.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if self.closed and self.closed[-1] == tag:
            self.closed.pop()

    def handle_data(self, data: str) -> None:
        if not self.closed:
            self.text += data


def test_page_text_holds_the_lyrics(page: str, tmp_path: Path) -> None:
    path = tmp_path / "page.txt"
    path.write_text(_Text(page).text, encoding="utf-8")
    assert zero_width.decode(path) == LYRICS


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_page_script_reads_the_lyrics(page: str, tmp_path: Path) -> None:
    script = re.search(r'<script id="reader-code">(.*?)</script>', page, re.S)
    key = re.search(r'id="traces" data-key="([^"]+)"', page)
    assert script and key
    text = json.dumps(_Text(page).text)
    code = f"{script[1]}\nconst r = readHidden({text}, '{key[1]}')\n"
    code += "console.log(JSON.stringify([r.text, r.places]))"
    (tmp_path / "run.js").write_text(code, encoding="utf-8")
    out = subprocess.run(["node", tmp_path / "run.js"], capture_output=True, check=True).stdout
    found, places = json.loads(out)
    assert found.encode() == LYRICS
    assert len(set(places)) == len(LYRICS)


def test_hidden_characters_stay_out_of_code_and_controls(page: str) -> None:
    hidden = f"[{zero_width.MARK}{''.join(zero_width.SELECTORS)}]"
    main = page[page.index("<body>") : page.index("<template")]
    for tag in ("code", "a", "b", "label", "button", "pre", "h2", "h3"):
        for block in re.findall(rf"<{tag}\b.*?</{tag}>", main, re.S):
            assert not re.search(hidden, block)
    clean = re.sub(hidden, "", main)
    assert "it stops with an error" in clean


def test_page_needs_no_network(page: str) -> None:
    urls = re.findall(r"""(?:src|href|poster|action)=["']?([^"'\s>]+)""", page)
    urls += re.findall(r"url\(([^)]+)\)", page)
    assert urls and all(u.strip("\"'").startswith(("data:", "#", "${")) for u in urls)
    assert not re.search(r"\b(fetch|XMLHttpRequest|WebSocket|import)\(", page)


def test_build_stops_on_a_missing_icon() -> None:
    assert 'id="i-sun"' in build.icons('<use href="#i-sun"/>')
    with pytest.raises(SystemExit, match="no-such-icon"):
        build.icons('<use href="#i-no-such-icon"/>')


def test_each_method_has_its_own_icon() -> None:
    names = [m["icon"] for m in json.loads((ROOT / "dashboard/methods.json").read_text()).values()]
    assert len(names) == len(METHODS) == len(set(names))
    drawn = build.icons("", names)
    assert all(f'id="i-{name}"' in drawn for name in names)


def test_build_stops_on_a_missing_key() -> None:
    assert build.fill("<p>__KEY__</p>", {"__KEY__": "a"}) == "<p>a</p>"
    with pytest.raises(SystemExit, match="__KEY__"):
        build.fill("<p></p>", {"__KEY__": "a"})
    with pytest.raises(SystemExit, match="__OTHER_KEY__"):
        build.fill("<p>__OTHER_KEY__</p>", {})


def test_build_stops_on_too_few_words() -> None:
    with pytest.raises(SystemExit, match="too few words"):
        build.hide('<body><p>One two.</p><div id="viewer"><section id="puzzles">', LYRICS)


def _table(page: str, puzzle: str) -> dict[str, str]:
    """The lookup table as the reader sees it."""
    part = page.split(f'data-puzzle="{puzzle}"')[1].split("</article>")[0]
    return dict(re.findall(r"<li><b>(.+?)</b> <code>([01]+)</code>", part))


def _letters(bits: str) -> str:
    assert len(bits) % 8 == 0
    return "".join(chr(int(bits[i : i + 8], 2)) for i in range(0, len(bits), 8))


def test_puzzle_dna(page: str) -> None:
    strand = re.search(r'carrier strand"[^>]*>([ACGT]+)<', page)
    assert strand
    table = _table(page, "dna")
    assert _letters("".join(table[base] for base in strand[1])) == puzzles.WORDS["dna"]


def test_puzzle_maze(page: str) -> None:
    source = re.search(r'class="puzzle-maze" src="data:image/svg\+xml;base64,([^"]+)"', page)
    assert source
    walls = re.findall(r"M(\d+) (\d+)([hv])", base64.b64decode(source[1]).decode())
    cells = sorted((int(y), int(x), way) for x, y, way in walls if (x, y) != ("30", "30"))
    # A wall on the left (v) is 0 and a wall above (h) is 1.
    assert _letters("".join("01"[way == "h"] for _, _, way in cells)) == puzzles.WORDS["maze"]


def test_puzzle_morse(page: str) -> None:
    rows = re.search(r'data-rows="([01 ]+)"', page)
    assert rows
    table, bits = _table(page, "morse"), ""
    assert len(table) == 16
    for row in rows[1].split():
        for sign in row.removesuffix("000").split("000"):
            shown = "".join("\u2022" if run == "1" else "\u2014" for run in sign.split("0"))
            bits += table[shown]
    assert _letters(bits) == puzzles.WORDS["morse"]


def test_puzzle_words_are_in_the_lyrics() -> None:
    words = set(re.findall(r"[a-z]+", LYRICS.decode().lower()))
    assert words.issuperset(puzzles.WORDS.values())
