"""The drawn views of the page show what the files hold.

Each test reads the file on its own, without the functions in dashboard/views.py.
"""

import csv
import json
import math
import re
import shutil
import stat
import subprocess
import tarfile
import xml.etree.ElementTree as ET
from datetime import UTC, datetime, timedelta
from functools import cache
from itertools import accumulate, pairwise
from pathlib import Path

import chess
import chess.pgn
import pytest

from cds.methods import _words, gpx, weather_log, zero_width
from cds.registry import METHODS
from dashboard import build, examples

VIEWS = [
    "calendar",
    "chess_games",
    "dna",
    "file_metadata",
    "gpx",
    "knitting",
    "recipes",
    "sudoku",
    "weather_log",
    "word_story",
    "zero_width",
]


@pytest.fixture(scope="module")
def folder(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("views")


@cache
def _carrier(folder: Path, name: str) -> Path:
    path = folder / f"{name}{METHODS[name].ext}"
    METHODS[name].encode(examples.sample(name), path)
    return path


@cache
def _example(folder: Path, name: str) -> str:
    return examples.MAKERS[name](_carrier(folder, name))


def _tree(folder: Path, name: str) -> tuple[ET.Element, ET.Element]:
    """The view and the raw section."""
    both = ET.fromstring(f"<both>{_example(folder, name).replace(' hidden>', '>')}</both>")
    view, raw = both
    assert (view.get("class"), raw.get("class"), raw.get("open")) == ("view", "raw", None)
    return view, raw


def _text(element: ET.Element | None) -> str:
    assert element is not None
    return "".join(element.itertext())


def _marks(element: ET.Element) -> list[str]:
    return [_text(m) for m in element.iter("mark")]


def _points(path: ET.Element | None) -> list[tuple[float, float]]:
    assert path is not None
    pairs = [p.split() for p in path.get("d", "")[1:].split("L")]
    return [(float(x), float(y)) for x, y in pairs]


def _check_axis(plot: ET.Element) -> None:
    """The labels at the left and below stand at their values."""
    svg = plot.find("svg")
    assert svg is not None
    start, _, width, height = (float(n) for n in svg.attrib["viewBox"].split())
    top = float(svg.attrib["data-top"])
    left = plot.findall("*[@class='plot-y']/span")
    assert len(left) >= 2
    for label in left:
        share = float(label.attrib["style"].removeprefix("top:").removesuffix("%")) / 100
        value = float(_text(label).replace(",", ""))
        assert value == pytest.approx(top - share * height, abs=height / 1000)
    for label in plot.findall("*[@class='plot-x']/span"):
        if found := re.fullmatch(r"(\d+) km", _text(label)):
            share = float(label.attrib["style"].removeprefix("left:").removesuffix("%")) / 100
            assert start + share * width == pytest.approx(1000 * int(found[1]), abs=2)


@pytest.mark.parametrize("name", VIEWS)
def test_view_has_no_id_and_keeps_the_raw_file(name: str, folder: Path) -> None:
    assert not re.search(r"\sid=", _example(folder, name))
    raw = _text(_tree(folder, name)[1].find(".//pre"))
    if name != "file_metadata":  # its raw section is the list that tar prints
        file = _carrier(folder, name).read_text(encoding="utf-8")
        assert len(raw) > 200 and file.startswith(raw)


def test_every_symbol_on_the_page_exists() -> None:
    page = (build.HERE / "index.html").read_text(encoding="utf-8")
    known = set(re.findall(r'<symbol id="([\w-]+)"', page))
    assert {f"p-{piece}" for piece in "prnbqk"} <= known
    assert set(re.findall(r'href="#([ip]-[\w-]+)"', page)) <= known
    assert {f"i-{name}" for name in re.findall(r'\bic\("([\w-]+)"', page)} <= known


def test_calendar(folder: Path) -> None:
    text = _carrier(folder, "calendar").read_bytes().decode()
    events = [
        dict(line.split(":", 1) for line in block.split("\r\n") if line)
        for block in re.findall(r"BEGIN:VEVENT\r\n(.*?)END:VEVENT", text, re.S)
    ]
    view, _ = _tree(folder, "calendar")
    days = view.findall(".//*[@class='cal-day']")
    first = datetime.strptime(events[0]["DTSTART"], "%Y%m%dT%H%M%SZ")
    week = first.isocalendar()[:2]
    shown = 0
    for event in events:
        start, end, made, changed = (
            datetime.strptime(event[key], "%Y%m%dT%H%M%SZ")
            for key in ("DTSTART", "DTEND", "CREATED", "LAST-MODIFIED")
        )
        if start.isocalendar()[:2] != week:
            continue
        button = days[start.weekday()].find(f"button[@data-event='{shown}']")
        assert button is not None
        found = re.fullmatch(r"top:([\d.]+)%;height:([\d.]+)%", button.get("style", ""))
        assert found
        hours = [_text(h) for h in view.findall(".//*[@class='cal-hours']/span")]
        top, bottom = int(hours[0][:2]), int(hours[-1][:2])
        minutes = float(found[1]) / 100 * (bottom - top) * 60 + top * 60
        length = float(found[2]) / 100 * (bottom - top) * 60
        assert round(minutes, 1) == start.hour * 60 + start.minute
        assert round(length, 1) == (end - start).seconds / 60
        assert _text(button).startswith(f"{start:%H:%M}")
        assert _text(button).endswith(event["SUMMARY"])

        panel = view.find(f".//*[@data-detail='{shown}']")
        assert panel is not None and _text(panel.find("h4")) == event["SUMMARY"]
        rows = {_text(r.find("dt")): _text(r.find("dd")) for r in panel.findall("dl/div")}
        free = {"TRANSPARENT": "Free", "OPAQUE": "Busy"}[event["TRANSP"]]
        assert rows["When"] == f"{start:%A} {start.day} {start:%B %Y, %H:%M}\u2013{end:%H:%M}"
        for name, when in (("Created", made), ("Last modified", changed)):
            assert rows[name].startswith(f"{when.day} {when:%B %Y, %H:%M:%S} (")
            before = re.search(r"\((\d+) days? before\)", rows[name])
            assert before and start.date() - when.date() == timedelta(days=int(before[1]))
        assert rows["Where"] == event["LOCATION"] and rows["Notes"] == event["DESCRIPTION"]
        assert rows["Category"] == event["CATEGORIES"] and rows["Shown as"] == free
        assert rows["Status"].upper() == event["STATUS"]
        assert rows["Visibility"].upper() == event["CLASS"]
        assert rows["Priority"].split(",")[0] == event["PRIORITY"]
        # Titles, rooms, notes and the category hold nothing, so they have no mark.
        assert len(_marks(panel)) == 7
        for key in ("Where", "Notes", "Category"):
            row = next(r for r in panel.findall("dl/div") if _text(r.find("dt")) == key)
            assert not _marks(row)
        shown += 1
    assert shown == len(view.findall(".//button")) == 6


def test_gpx(folder: Path) -> None:
    root = ET.parse(_carrier(folder, "gpx")).getroot()
    file = [
        (float(p.attrib["lat"]), float(p.attrib["lon"]), float(p.findtext("{*}ele", "")))
        for p in root.iterfind(".//{*}trkpt")
    ]
    view, raw = _tree(folder, "gpx")
    plan = view.find(".//*[@class='gpx-map']/svg")
    assert plan is not None
    south, west = min(p[0] for p in file), min(p[1] for p in file)
    lat = 111_200
    route = _points(plan.find("path[@class='gpx-route']"))
    assert len(route) == len(file)
    lon = lat * math.cos(math.radians(file[0][0]))
    circles = plan.findall("g/circle")
    dots = [(float(c.attrib["cx"]), float(c.attrib["cy"])) for c in circles]
    assert dots == route
    left, low = min(x for x, _ in dots), max(y for _, y in dots)
    for (x, y), (a, b, _) in zip(dots, file, strict=True):
        assert x - left == pytest.approx((b - west) * lon, abs=2)
        assert low - y == pytest.approx((a - south) * lat, abs=0.2)

    plot = view.find(".//*[@class='plot']")
    assert plot is not None
    _check_axis(plot)
    chart = plot.find("svg")
    assert chart is not None
    top = float(chart.attrib["data-top"])
    profile = _points(chart.find("path[@class='plot-line']"))
    assert [top - y for _, y in profile] == pytest.approx([p[2] for p in file], abs=0.002)
    flat = [((b - west) * lon, (a - south) * lat) for a, b, _ in file]
    steps = [math.dist(a, b) for a, b in pairwise(flat)]
    assert [x for x, _ in profile] == pytest.approx([0.0, *accumulate(steps)], abs=0.5)

    near = view.find(".//*[@class='gpx-near']")
    assert near is not None
    said = re.fullmatch(r"Point (\d+) is ([\d.]+) meters .*", near.attrib["aria-label"])
    assert said
    smooth, real = (near.find(f"svg/circle[@class='{c}']") for c in ("gpx-smooth", "gpx-real"))
    assert smooth is not None and real is not None
    ends = [(float(c.attrib["cx"]), float(c.attrib["cy"])) for c in (smooth, real)]
    assert math.dist(*ends) == pytest.approx(float(said[2]), abs=0.06)
    assert 0 < float(said[2]) < 4
    ride = [((b - west) * lon, (a - south) * lat) for a, b, _ in gpx._ride(0, len(file))]
    moved = [math.dist(a, b) for a, b in zip(flat, ride, strict=True)]
    far = int(said[1]) - 1
    assert moved[far] == max(moved) == pytest.approx(float(said[2]), abs=0.06)
    # East is to the right and north is up, so y changes its sign.
    (sx, sy), (rx, ry) = ends
    assert rx - sx == pytest.approx(flat[far][0] - ride[far][0], abs=0.02)
    assert ry - sy == pytest.approx(ride[far][1] - flat[far][1], abs=0.02)
    ring = plan.find("circle")
    assert ring is not None
    assert (float(ring.attrib["cx"]), float(ring.attrib["cy"])) == dots[far]
    digits = [float(n) for n in re.findall(r"[\d.]{6,}", _text(view.find(".//pre")))]
    assert tuple(digits) == file[far]
    # The marks start after 3 decimals, or after the point of the height. The last digit is random.
    for source in (view, raw):
        text = _text(source.find(".//pre"))
        numbers = re.findall(r'(?:lat="|lon="|<ele>)[\d-]+\.(\d+)("?)', text)
        assert _marks(source) == [n[3:-1] if quote else n[:-1] for n, quote in numbers]
        assert len(numbers) >= 3


def test_chess(folder: Path) -> None:
    with _carrier(folder, "chess_games").open() as pgn:
        game = chess.pgn.read_game(pgn)
    assert game is not None
    view, _ = _tree(folder, "chess_games")
    panel = view.find(".//*[@class='chess']")
    assert panel is not None
    *steps, last = json.loads(panel.attrib["data-game"])
    moves = list(game.mainline_moves())
    assert len(steps) == len(moves) == 82
    board = game.board()
    for (fen, san, start, end, pick, count, ends), move in zip(steps, moves, strict=True):
        assert fen == board.board_fen()
        assert board.parse_san(san) == move
        assert (start, end) == (move.from_square, move.to_square)
        legal = sorted(
            board.legal_moves, key=lambda m: (m.from_square, m.to_square, m.promotion or 0)
        )
        assert (legal[pick], len(legal)) == (move, count)
        assert ends == sorted({m.to_square for m in legal})
        board.push(move)
    assert last == [board.board_fen()]
    assert game.headers["White"] in _text(view.find("h4"))


@pytest.mark.skipif(not shutil.which("node"), reason="runs the script of the page with Node.js")
def test_chess_script(folder: Path) -> None:
    """The page script draws the pieces and the choice that the data gives for each position."""
    view, _ = _tree(folder, "chess_games")
    panel = view.find(".//*[@class='chess']")
    assert panel is not None
    page = (build.HERE / "template.html").read_text(encoding="utf-8")
    names = ("SQUARE", "PIECES", "stopGame", "showGame")
    parts = [re.search(rf"^const {n} ?=.*?(?=^const |^//|\Z)", page, re.S | re.M) for n in names]
    assert all(parts)
    harness = """
    const made = {}
    const node = key => made[key] ??= {setAttribute(k, v) { this[k] = v }}
    const game = {dataset: {game: DATA}, querySelector: node}
    const out = JSON.parse(DATA).map((_, at) => {
      showGame(game, at)
      return [node(".chess-board").innerHTML, node(".chess-now").textContent,
        node(".chess-choice").textContent, node("[data-step='-1']")["aria-disabled"],
        node("[data-step='1']")["aria-disabled"]]
    })
    console.log(JSON.stringify(out))
    """
    script = "\n".join(p[0] for p in parts if p)
    script = f"const DATA = {json.dumps(panel.attrib['data-game'])}\n{script}\n{harness}"
    run = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, check=True)
    steps = json.loads(panel.attrib["data-game"])
    screens = json.loads(run.stdout)
    assert len(screens) == len(steps) == 83

    def square(x: str, y: str) -> int:
        return int(float(x) // 45) + 8 * (7 - int(float(y) // 45))  # a1 is at the bottom left

    for at, ((drawing, now, choice, back, on), step) in enumerate(zip(screens, steps, strict=True)):
        board = chess.BaseBoard(step[0])
        uses = re.findall(r'#p-(\w)" class="chess-(\w+)" x="(\d+)" y="(\d+)"', drawing)
        shown = {
            square(x, y): chess.Piece.from_symbol(p.upper() if side == "white" else p)
            for p, side, x, y in uses
        }
        assert shown == board.piece_map()
        assert (back, on) == (at == 0, at == 82)
        if at == 82:
            assert now.startswith("End of the game") and choice == ""
            continue
        _, san, start, end, pick, count, ends = step
        side = "Black" if at % 2 else "White"
        assert san in now and now.endswith(side)
        assert choice.startswith(f"{side} can choose from {count} legal")
        assert f"plays choice {pick + 1} of {count}." in choice
        marks = re.findall(r'<circle class="chess-(end|take)" cx="([\d.]+)" cy="([\d.]+)"', drawing)
        found = {square(x, y): kind for kind, x, y in marks}
        assert found == {s: "take" if s in shown else "end" for s in ends if s != end}
        goal = re.findall(r'class="chess-goal" cx="([\d.]+)" cy="([\d.]+)"', drawing)
        assert [square(*p) for p in goal] == ([] if end in shown else [end])
        fields = re.findall(r'class="chess-(light|dark)" x="(\d+)" y="(\d+)"', drawing)
        dark = {square(x, y) for kind, x, y in fields if kind == "dark"}
        assert len(fields) == 64 and dark == set(chess.SquareSet(chess.BB_DARK_SQUARES))
        played = re.findall(r'<rect class="chess-played" x="(\d+)" y="(\d+)"', drawing)
        assert [square(*p) for p in played] == [start, end]


def test_knitting(folder: Path) -> None:
    cells = {"YO": 1, "K2tog": 1, "SSK": 1}
    lines = re.findall(r"^Rnd (\d+): (.*?)\.?$", _carrier(folder, "knitting").read_text(), re.M)
    rounds = [body.split(", ") for _, body in lines]
    for names in rounds:
        assert sum(cells.get(n) or int(n[1]) for n in names) == 130
    view, _ = _tree(folder, "knitting")
    drawn = view.findall(".//g[@data-round]")
    assert [g.get("data-round") for g in drawn] == [n for n, _ in lines[: len(drawn)]]
    heights = []
    for group, names in zip(drawn, rounds, strict=False):
        stitches = group.findall("g[@data-stitch]")
        shown = [s.attrib["data-stitch"] for s in stitches]
        assert shown == names[: len(shown)]
        assert sum(cells.get(n) or int(n[1]) for n in shown) == 30
        right = 600.0
        for stitch in stitches:
            name = stitch.attrib["data-stitch"]
            place = re.search(r"-?\d+", stitch.attrib["transform"])
            assert place
            width = (cells.get(name) or int(name[1])) * 20
            assert float(place[0]) == right - width
            right -= width
            purls = int(name[1]) if name[0] == "P" else 0
            assert len(stitch.findall(".//circle[@class='knit-dot']")) == purls
            cells_drawn = [g.get("transform") for g in stitch.findall("g")]
            if purls:
                assert cells_drawn == [f"translate({20 * n} 0)" for n in range(purls)]
        assert right == 0
        heights.append(int(re.findall(r"\d+", group.attrib["transform"])[1]))
    assert heights == [20 * n for n in reversed(range(14))]


def test_knitting_symbols(folder: Path) -> None:
    view, _ = _tree(folder, "knitting")
    key = {
        _text(li).strip(): [e for e in li.iter() if e.tag in ("path", "circle")]
        for li in view.findall(".//ul/li")
    }
    slopes = {"Knit two together": 1, "Slip, slip, knit": -1}  # / leans right and \\ leans left
    for name, slope in slopes.items():
        (line,) = key[name]
        x0, y0, x1, y1 = (int(n) for n in re.findall(r"\d+", line.attrib["d"]))
        assert (x1 - x0) * (y0 - y1) * slope > 0
    assert not key["Knit"]
    assert [e.get("class") for e in key["Purl"]] == ["knit-dot"]
    assert [(e.tag, e.get("class")) for e in key["Yarn over"]] == [("circle", None)]
    for size in (2, 4):
        for side, lean in (("front", -1), ("back", 1)):
            over = next(e for e in key[f"Cable of {size}, {side}"] if e.get("class") == "knit-over")
            x0, y0, x1, y1 = (int(n) for n in re.findall(r"\d+", over.attrib["d"])[:4])
            assert y0 > y1 and (x1 - x0) * lean > 0  # from the bottom to the top
            under = next(e for e in key[f"Cable of {size}, {side}"] if e is not over)
            x0, y0, x1, y1 = (int(n) for n in re.findall(r"\d+", under.attrib["d"])[:4])
            assert y0 > y1 and (x1 - x0) * lean < 0  # it crosses the other strand

    # The chart uses the symbols of the legend.
    names = {"K2tog": "Knit two together", "SSK": "Slip, slip, knit", "YO": "Yarn over"}
    names |= {
        f"C{n}{s[0].upper()}": f"Cable of {n}, {s}" for n in (2, 4) for s in ("front", "back")
    }
    seen = set()
    for stitch in view.findall(".//g[@data-stitch]"):
        name = stitch.attrib["data-stitch"]
        if name in names:
            seen.add(name)
            drawn = [e.attrib for e in stitch.iter() if e.tag in ("path", "circle")]
            assert drawn == [e.attrib for e in key[names[name]]]
    assert {"K2tog", "SSK", "YO"} <= seen


def test_sudoku(folder: Path) -> None:
    text = _carrier(folder, "sudoku").read_text()
    rows = re.findall(r"^(\d{9})  (\d{9})  (\d{9})  (\d{9})$", text, re.M)[:18]
    grids = [
        "".join(row[column] for row in rows[start : start + 9])
        for start in (0, 9)
        for column in range(4)
    ]
    view, _ = _tree(folder, "sudoku")
    drawn = view.findall(".//svg")
    assert len(drawn) == 6
    for svg, grid in zip(drawn, grids, strict=False):
        cells = {
            (int(float(t.attrib["x"]) // 10), int(float(t.attrib["y"]) // 10)): t.text
            for t in svg.findall("text")
        }
        assert "".join(cells[x, y] or "" for y in range(9) for x in range(9)) == grid


def test_weather_marks(folder: Path) -> None:
    """Every marked part has enough digits for its bits, and leaves out the random last digit."""
    _, raw = _tree(folder, "weather_log")
    rows = [line.split(",") for line in _text(raw.find(".//pre")).splitlines()[2:]]
    marks = iter(_marks(raw))
    for _, *cells, _rain in rows:
        for cell, (_, _, bits, _) in zip(cells, weather_log.FIELDS, strict=True):
            mark = next(marks)
            assert cell[:-1].endswith(mark)
            assert 10 ** len(mark.replace(".", "")) >= 2**bits
    assert next(marks, None) is None


def test_weather(folder: Path) -> None:
    lines = _carrier(folder, "weather_log").read_text().splitlines()[1:]
    rows = list(csv.DictReader(lines))
    view, _ = _tree(folder, "weather_log")
    groups = view.findall("./*[@class='weather']/div")
    charts = [svg for g in groups for svg in g.findall("*[@class='plot']/svg")]
    titles = {
        "temperature_c": "Temperature, \u00b0C",
        "humidity_pct": "Humidity, %",
        "pressure_hpa": "Air pressure, hPa",
        "wind_ms": "Wind, m/s",
        "gust_ms": "Gusts, m/s",
        "wind_dir_deg": "Wind direction, degrees",
        "soil_temp_c": "Soil temperature, \u00b0C",
    }
    assert [_text(g.find("h4")) for g in groups] == list(titles.values())
    times = [datetime.fromisoformat(r["timestamp"]) for r in rows]
    for group in groups:
        for label in group.findall(".//*[@class='plot-x']/span"):
            place = re.fullmatch(r"left:([\d.]+)%", label.get("style", ""))
            assert place
            when = times[round(float(place[1]) / 100 * (len(rows) - 1))]
            assert _text(label) in (f"{when:%H:%M}", f"{when.day} {when:%B}")
            assert when.minute == 0 and when.hour in (0, 12)
    smooth = [weather_log._curves(n)[0] for n in range(len(rows))]
    assert list(titles) == [f for f in rows[0] if f not in ("timestamp", "rain_mm")]
    fields = [f for f in rows[0] if f not in ("timestamp", "rain_mm")]
    assert len(charts) == len(fields) == 7
    for i, (chart, field) in enumerate(zip(charts, fields, strict=True)):
        top = float(chart.attrib["data-top"])
        readings = _points(chart.find("path[@class='plot-line']"))
        assert [x for x, _ in readings] == list(range(len(rows)))
        shown = [top - y for _, y in readings]
        assert shown == pytest.approx([float(r[field]) for r in rows], abs=0.002)
        curve = _points(chart.find("path[@class='tell plot-curve']"))
        assert [top - y for _, y in curve] == pytest.approx([c[i] for c in smooth], abs=0.002)
        off = [abs(a[1] - b[1]) for a, b in zip(readings, curve, strict=True)]
        assert 0 < max(off) < (max(shown) - min(shown)) / 5
    plots = view.findall(".//*[@class='plot']")
    assert len(plots) == 8
    for plot in plots:
        _check_axis(plot)
    hours = view.findall("./*[@class='tell weather-near']//*[@class='plot-x']/span")
    assert [_text(h) for h in hours] == ["00:00", "00:30", "01:00", "01:30"]
    places = [float(h.attrib["style"].removeprefix("left:").removesuffix("%")) for h in hours]
    assert places == pytest.approx([100 * n / 11 for n in (0, 3, 6, 9)], abs=0.01)
    near = view.find("./*[@class='tell weather-near']//svg")
    assert near is not None
    top = float(near.attrib["data-top"])
    gaps = near.find("path[@class='plot-gap']")
    assert gaps is not None
    drawn = [[float(n) for n in g] for g in re.findall(r"M(\S+) (\S+?)V([\d.]+)", gaps.attrib["d"])]
    assert [x for x, _, _ in drawn] == list(range(12))
    assert [top - y for _, y, _ in drawn] == pytest.approx([c[0] for c in smooth[:12]], abs=0.002)
    spots = near.find("path[@class='plot-spot']")
    assert spots is not None
    dots = [(float(x), float(y)) for x, y in re.findall(r"M(\S+) (\S+?)h0", spots.attrib["d"])]
    assert dots == _points(near.find("path[@class='plot-line']")) == [(x, y) for x, _, y in drawn]
    assert _points(near.find("path[@class='tell plot-curve']")) == [(x, y) for x, y, _ in drawn]
    shown = [top - y for _, _, y in drawn]
    assert shown == pytest.approx([float(r["temperature_c"]) for r in rows[:12]], abs=0.002)
    assert {float(r["rain_mm"]) for r in rows} == {0.0} and "It did not rain." in _text(view)


def test_file_list(folder: Path) -> None:
    view, _ = _tree(folder, "file_metadata")
    rows = view.findall(".//tbody/tr")
    assert len(rows) == 12
    with tarfile.open(_carrier(folder, "file_metadata")) as tar:
        for row, member in zip(rows, tar.getmembers(), strict=False):
            name, *marked, size = [_text(cell) for cell in row]
            when = datetime.fromtimestamp(member.mtime, UTC)
            mode = stat.filemode(stat.S_IFREG | member.mode)
            assert member.name.endswith(name) and size == f"{member.size} bytes"
            assert marked == [f"{when:%Y-%m-%d %H:%M:%S}", str(member.uid), str(member.gid), mode]
            assert _marks(row) == marked


def test_recipes(folder: Path) -> None:
    text = _carrier(folder, "recipes").read_text()
    view, raw = _tree(folder, "recipes")
    cards = view.findall("div")
    assert len(cards) == 2
    for card, recipe in zip(cards, text.split("\n\n\n"), strict=False):
        title, serves, things, steps = recipe.strip().split("\n\n")
        assert _text(card.find("h4")) == title
        assert [_text(p) for p in card.findall("p")] == [serves, steps]
        assert [_text(i) for i in card.iter("li")] == things.split("\n")
    assert _marks(view) == _marks(raw)


@pytest.mark.parametrize("name", ["word_story", "zero_width"])
def test_reading_pages(name: str, folder: Path) -> None:
    file = _carrier(folder, name).read_text(encoding="utf-8")
    view, raw = _tree(folder, name)
    shown = "\n\n".join(_text(p) for p in view.iter("p"))
    assert file.encode().startswith(shown.encode())
    assert _marks(view) and _marks(view) == _marks(raw)
    if name == "zero_width":
        assert shown == file.rstrip("\n")
        hidden = f"[{zero_width.MARK}{''.join(zero_width.SELECTORS)}]+"
        assert _marks(view) == re.findall(r"\w" + hidden, file)
        return
    # The words that change when the encoder gets another digit for every word are the data.
    for paragraph, drawn in zip(shown.split("\n\n"), view.iter("p"), strict=True):
        digits = []
        for sentence in paragraph.lower().rstrip(".").split(". "):
            found = _words.read(sentence)
            assert found
            kind, (phrasing, *slots) = found
            digits += [
                phrasing,
                *((d + 1) % b for d, b in zip(slots, _words.BASES[kind][1:], strict=True)),
            ]
        pairs = zip(paragraph.split(), _words.write(digits).split(), strict=True)
        assert _marks(drawn) == [a.strip(",.") for a, b in pairs if a.lower() != b.lower()]


def test_dna(folder: Path) -> None:
    first = _carrier(folder, "dna").read_text().split(">")[1]
    view, _ = _tree(folder, "dna")
    tiles = list(view.iter("i"))
    assert "".join(_text(t) for t in tiles) == "".join(first.split("\n")[1:])
    assert all(t.get("class") == f"dna-{t.text}" for t in tiles)
