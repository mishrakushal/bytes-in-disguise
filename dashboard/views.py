"""Draw the text carriers as the everyday things that they imitate.

Each function reads the example file and returns HTML. Nothing in a view is invented. As in
examples.py, <mark> and class="tell" show where the data is, and the page keeps them plain or
hidden until the reader asks for them. A view has no id, because the page makes copies of it.
"""

import csv
import html
import json
import math
import re
import stat
import tarfile
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
from pathlib import Path

import chess

from cds.methods import chess_games, gpx, knitting, weather_log

esc = html.escape
Maker = Callable[[Path], str]


def mark(text: str) -> str:
    return f"<mark>{esc(text)}</mark>"


def pre(body: str, wrap: bool = False) -> str:
    kind = "carrier wrap" if wrap else "carrier"
    return f'<pre class="{kind}" tabindex="0">{body}</pre>'


def marked(text: str, pattern: str) -> str:
    """Escape the text and mark each match, or only its groups if the pattern has any."""
    parts, at = [], 0
    for m in re.finditer(pattern, text, re.M):
        for i in range(1, m.re.groups + 1) if m.re.groups else [0]:
            if m.start(i) >= 0:
                parts += [esc(text[at : m.start(i)]), mark(m[i])]
                at = m.end(i)
    return "".join(parts) + esc(text[at:])


def drawn(view: Maker, raw: Maker, name: str = "Show the raw file") -> Maker:
    """The view with the text of the file below it, closed at first."""
    return lambda path: (
        f'<div class="view">{view(path)}</div>'
        f'<details class="raw"><summary>{name}</summary>{raw(path)}</details>'
    )


def tell(text: str) -> str:
    return f'<p class="tell">{text}</p>'


def _ticks(low: float, high: float, most: int = 5) -> list[float]:
    """Round values between low and high."""
    size = 10 ** math.floor(math.log10((high - low) / most))
    step = next(s * size for s in (1, 2, 5, 10) if (high - low) / (s * size) <= most)
    first = math.ceil(low / step)
    return [round(i * step, 6) for i in range(first, math.floor(high / step) + 1)]


def _path(points: Iterable[tuple[float, float]], digits: int = 1) -> str:
    return "M" + "L".join(f"{x:.{digits}f} {y:.{digits}f}" for x, y in points)


# ---------------------------------------------------------------- calendar


def _stamp(text: str) -> datetime:
    return datetime.strptime(text, "%Y%m%dT%H%M%SZ")


def calendar(path: Path) -> str:
    """The first working week, with the details of each event."""
    # shortcut: events that overlap cover each other, add columns if a sample has them
    text = path.read_bytes().decode().replace("\r\n", "\n")
    events = [
        dict(line.split(":", 1) for line in block.strip().split("\n"))
        for block in re.findall(r"^BEGIN:VEVENT$(.*?)^END:VEVENT$", text, re.M | re.S)
    ]
    first = _stamp(events[0]["DTSTART"])
    monday = datetime(first.year, first.month, first.day) - timedelta(days=first.weekday())
    week = [e for e in events if _stamp(e["DTSTART"]) < monday + timedelta(days=7)]
    times = [(_stamp(e["DTSTART"]), _stamp(e["DTEND"])) for e in week]
    top = min(start.hour for start, _ in times)
    bottom = max(end.hour + (end.minute > 0) for _, end in times)
    share = 100 / (bottom - top)

    columns = [""] * 5
    panels = []
    for n, (event, (start, end)) in enumerate(zip(week, times, strict=True)):
        at = (start.hour + start.minute / 60 - top) * share
        minutes = (end - start).seconds // 60
        day, title = f"{start:%A} {start.day} {start:%B}", event["SUMMARY"]
        # A short event has room for one line, so it shows only its start.
        long = minutes >= 40
        hours = f"{start:%H:%M}\u2013{end:%H:%M}" if long else f"{start:%H:%M}"
        columns[start.weekday()] += (
            f'<button type="button" class="cal-event{" cal-long" if long else ""}" '
            f'data-event="{n}" aria-expanded="false" '
            f'aria-label="{day}, {start:%H:%M} to {end:%H:%M}, {esc(title)}. Details" '
            f'style="top:{at:.3f}%;height:{minutes / 60 * share:.3f}%">'
            f"{mark(hours)} <span>{esc(title)}</span></button>"
        )
        rows = [
            ("When", mark(f"{day} {start.year}, {start:%H:%M}\u2013{end:%H:%M}")),
            ("Where", esc(event["LOCATION"])),
            ("Notes", esc(event["DESCRIPTION"])),
            ("Category", esc(event["CATEGORIES"])),
        ]
        for name, key in (("Created", "CREATED"), ("Last modified", "LAST-MODIFIED")):
            when = _stamp(event[key])
            before = (start.date() - when.date()).days
            shown = f"{when.day} {when:%B %Y}, {when:%H:%M:%S}"
            rows.append((name, f"{mark(shown)} ({before} day{'s' * (before != 1)} before)"))
        for name, key in (
            ("Status", "STATUS"),
            ("Visibility", "CLASS"),
            ("Priority", "PRIORITY"),
            ("Shown as", "TRANSP"),
        ):
            words = {"TRANSPARENT": "Free", "OPAQUE": "Busy", "0": "0, not set"}
            rows.append((name, mark(words.get(event[key], event[key].capitalize()))))
        items = "".join(f"<div><dt>{name}</dt><dd>{value}</dd></div>" for name, value in rows)
        panels.append(f'<div data-detail="{n}" hidden><h4>{esc(title)}</h4><dl>{items}</dl></div>')

    days = [monday + timedelta(days=d) for d in range(5)]
    head = "".join(f"<div>{d:%a} <b>{d.day}</b></div>" for d in days)
    labels = "".join(
        f'<span style="top:{(h - top) * share:.3f}%">{h:02}:00</span>'
        for h in range(top, bottom + 1)
    )
    month = f"{days[0].day} to {days[4].day} {days[4]:%B %Y}"
    return (
        f'<h4 class="view-title">{month}</h4>'
        '<div class="scroll" tabindex="0" role="group" aria-label="Week '
        f'{month}"><div class="cal" style="--hours:{bottom - top}">'
        f'<div class="cal-head"><div></div>{head}</div><div class="cal-hours">{labels}</div>'
        + "".join(f'<div class="cal-day">{c}</div>' for c in columns)
        + '</div></div><div class="cal-details" aria-live="polite">'
        '<p class="small cal-hint">Press an event to see its details.</p>'
        + "".join(panels)
        + "</div>"
        + tell(
            "The day, the start and the length of an event hold 19 of its 48 bits. The other 29 "
            "bits are in its details: when it was created and changed, status, visibility, "
            "priority and free or busy. Titles, rooms, notes and categories hold nothing."
        )
    )


# ---------------------------------------------------------------- GPX track

# The digits that hold data. The last digit of each number is random, so it has no mark.
GPX_DATA = r"(?<=[.]\d{3})\d+(?=\d\")|(?<=\.)\d+(?=\d</ele>)"
METERS = 111_200  # for each degree of latitude, as in cds.methods.gpx


def track(path: Path) -> str:
    """The route and its height, and one point enlarged beside the smooth ride."""
    found = [
        (p.attrib["lat"], p.attrib["lon"], p.findtext("{*}ele", ""))
        for p in ET.parse(path).getroot().iterfind(".//{*}trkpt")
    ]
    places = [(float(a), float(b), float(c)) for a, b, c in found]
    ride = gpx._ride(0, len(places))
    west, south = min(p[1] for p in places), min(p[0] for p in places)
    wide = METERS * math.cos(math.radians(gpx.HOME[0]))

    def meters(point: tuple[float, float, float]) -> tuple[float, float]:
        return (point[1] - west) * wide, (point[0] - south) * METERS

    points = [meters(p) for p in places]
    right, high = max(x for x, _ in points), max(y for _, y in points)
    edge, step = 250, 500
    height = high + 2 * edge
    width = max(right + 2 * edge, height * 1.5)
    left = (width - right) / 2
    # North is up, so y counts down from the top edge.
    route = [(x + left, height - edge - y) for x, y in points]
    grid = "".join(f"M{x} 0V{height:.0f}" for x in range(step, int(width), step))
    grid += "".join(f"M0 {y}H{width:.0f}" for y in range(step, int(height), step))
    dots = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="13"/>' for x, y in route)

    moved = [math.dist(a, meters(b)) for a, b in zip(points, ride, strict=True)]
    far = max(range(len(moved)), key=moved.__getitem__)
    (x, y), (sx, sy) = route[far], route[0]
    plan = (
        f'<div class="gpx-map" style="aspect-ratio:{width:.0f}/{height:.0f}" role="img" '
        'aria-label="Map of the route, a loop that ends close to its start">'
        f'<svg viewBox="0 0 {width:.0f} {height:.0f}">'
        f'<path class="grid" d="{grid}"/><path class="gpx-route" d="{_path(route)}"/>'
        f'<g class="tell gpx-dots">{dots}</g>'
        f'<path class="gpx-start" d="M{sx:.1f} {sy:.1f}h0"/>'
        f'<circle class="tell gpx-ring" cx="{x:.1f}" cy="{y:.1f}" r="85"/></svg>'
        f'<span class="gpx-name" style="left:{sx / width * 100:.2f}%;top:{sy / height * 100:.2f}%">'
        "Start</span>"
        f'<span class="gpx-scale"><i style="width:{step / width * 100:.2f}%"></i>'
        f"{step} m</span></div>"
    )

    gone = [0.0]
    for a, b in zip(points, points[1:], strict=False):
        gone.append(gone[-1] + math.dist(a, b))
    ele = [p[2] for p in places]
    profile = _plot(
        "Height along the ride, in meters",
        list(zip(gone, ele, strict=True)),
        [(1000 * k, f"{k} km") for k in range(0, int(gone[-1] // 1000) + 1, 2)],
        digits=3,
    )
    return (
        f'<h4 class="view-title">Spring training, {gone[-1] / 1000:.1f} km</h4>{plan}'
        f'<h4 class="view-title">Height, m</h4>{profile}'
        + _shift(found[far], points[far], meters(ride[far]), far, len(points), moved[far])
    )


def _shift(
    text: tuple[str, str, str],
    point: tuple[float, float],
    smooth: tuple[float, float],
    n: int,
    count: int,
    moved: float,
) -> str:
    """An enlarged piece of the map, 8 by 5 meters."""
    dx, dy = point[0] - smooth[0], smooth[1] - point[1]
    grid = "".join(f"M{x} -2.5V2.5" for x in range(-3, 4))
    grid += "".join(f"M-4 {y}H4" for y in range(-2, 3))
    cx, cy = -dx / 2, -dy / 2
    digits = marked(f'lat="{text[0]}" lon="{text[1]}"\n<ele>{text[2]}</ele>', GPX_DATA)
    return (
        '<div class="tell"><h4 class="view-title">One point, enlarged</h4>'
        '<div class="gpx-near" role="img" '
        f'aria-label="Point {n + 1} is {moved:.1f} meters from the smooth route">'
        f'<svg viewBox="-4 -2.5 8 5"><path class="grid" d="{grid}"/>'
        f'<path class="gpx-move" d="M{cx:.2f} {cy:.2f}L{cx + dx:.2f} {cy + dy:.2f}"/>'
        f'<circle class="gpx-smooth" cx="{cx:.2f}" cy="{cy:.2f}" r=".2"/>'
        f'<circle class="gpx-real" cx="{cx + dx:.2f}" cy="{cy + dy:.2f}" r=".2"/></svg>'
        '<span class="gpx-scale"><i style="width:12.5%"></i>1 m</span></div>'
        '<ul class="view-key"><li><i class="gpx-smooth"></i>Smooth route</li>'
        '<li><i class="gpx-real"></i>Point in the file</li></ul>'
        f"<p>The writer moved point {n + 1} by {moved:.1f} meters. The map has a ring around this "
        f"point. This is the largest shift of all {count} points, and it is too small to see on "
        f"the full route. The marked digits hold the data. The last digit of each number is "
        f"random.</p>{pre(digits, wrap=True)}</div>"
    )


def _plot(
    name: str,
    points: list[tuple[float, float]],
    marks: list[tuple[float, str]],
    curve: list[tuple[float, float]] | None = None,
    digits: int = 1,
    near: bool = False,
) -> str:
    """A line chart. The lines stretch with the page, and the labels are HTML and do not."""
    values = [y for _, y in [*points, *(curve or [])]]
    pad = (max(values) - min(values)) * 0.06
    low, high = min(values) - pad, max(values) + pad
    start, end = points[0][0], points[-1][0]
    ticks = _ticks(low, high)
    lines = "".join(f"M{start:g} {high - t:.3f}H{end:.1f}" for t in ticks)
    second = ""
    if curve:
        shape = _path(((x, high - y) for x, y in curve), 3)
        second = f'<path class="tell plot-curve" d="{shape}"/>'
    if curve and near:  # each reading as a dot, with its distance from the curve
        pairs = list(zip(points, curve, strict=True))
        gaps = "".join(f"M{x:g} {high - c:.3f}V{high - y:.3f}" for (x, y), (_, c) in pairs)
        spots = "".join(f"M{x:g} {high - y:.3f}h0" for x, y in points)
        second += f'<path class="plot-gap" d="{gaps}"/><path class="plot-spot" d="{spots}"/>'
    left = "".join(
        f'<span style="top:{(high - t) / (high - low) * 100:.2f}%">{t:,.10g}</span>' for t in ticks
    )
    below = "".join(
        f'<span style="left:{(x - start) / (end - start) * 100:.2f}%">{text}</span>'
        for x, text in marks
    )
    said = f"{name}: from {min(y for _, y in points):,g} to {max(y for _, y in points):,g}"
    # The path keeps the real values: a reading is data-top minus y.
    return (
        f'<div class="plot" role="img" aria-label="{esc(said)}"><div class="plot-y">{left}</div>'
        f'<svg viewBox="{start:g} 0 {end - start:.1f} {high - low:.3f}" preserveAspectRatio="none" '
        f'data-top="{high:.6f}"><path class="grid" d="{lines}"/><path class="plot-line" '
        f'd="{_path(((x, high - y) for x, y in points), digits)}"/>{second}</svg>'
        f'<div class="plot-x">{below}</div></div>'
    )


# ---------------------------------------------------------------- chess


def game(path: Path) -> str:
    """The first game. The page gets every position and every choice, so it needs no rules."""
    head, moves = path.read_text().split("\n\n")[:2]
    tags = dict(re.findall(r'\[(\w+) "(.*)"\]', head))
    board, steps = chess.Board(), []
    for token in moves.split()[:-1]:
        if token.endswith("."):
            continue
        legal = chess_games._moves(board)
        sans = [chess_games._san(board, m, legal) for m in legal]
        pick = sans.index(token.rstrip("+#"))
        ends = sorted({m.to_square for m in legal})
        played = legal[pick]
        steps.append(
            [board.board_fen(), token, played.from_square, played.to_square, pick, len(legal), ends]
        )
        board.push(played)
    steps.append([board.board_fen()])
    data = esc(json.dumps(steps, separators=(",", ":")))
    date = datetime.strptime(tags["Date"], "%Y.%m.%d")
    return (
        f'<h4 class="view-title">{esc(tags["White"])} against {esc(tags["Black"])}</h4>'
        f'<p class="small">{esc(tags["Event"])}, {esc(tags["Site"])}, {date.day} {date:%B %Y}. '
        f"Result {esc(tags['Result'])}.</p>"
        f'<div class="chess" data-at="0" data-game="{data}">'
        '<div class="chess-board" role="img"></div>'
        '<div class="chess-controls"></div><p class="chess-now"></p>'
        '<p class="tell chess-choice"></p></div>'
        + tell(
            "A dot or a ring is a square that some legal move can reach. A ring is around a piece "
            "that the move takes. The two outlined squares are the move that is played next. Two "
            "moves can end on the same square, so there are often fewer marks than choices."
        )
    )


# ---------------------------------------------------------------- knitting

CELL = 20
SHOWN_PANELS, SHOWN_ROUNDS = 3, 14
PURL = '<circle class="knit-dot" cx="10" cy="10" r="2.6"/>'
SYMBOLS = {
    "K": "",
    "P": PURL,
    "YO": '<circle cx="10" cy="10" r="5.5"/>',
    "K2tog": '<path d="M4 16L16 4"/>',
    "SSK": '<path d="M4 4L16 16"/>',
}


def _cable(name: str) -> str:
    """Two strands that cross. F holds the first stitches in front, so they go to the left."""
    w = int(name[1]) * CELL
    half = w // 2
    front = f"M{half + 4} 17L4 3M{w - 4} 17L{half - 4} 3"
    back = f"M4 17L{half + 4} 3M{half - 4} 17L{w - 4} 3"
    over, under = (front, back) if name[2] == "F" else (back, front)
    return f'<path class="knit-under" d="{under}"/><path class="knit-over" d="{over}"/>'


def _stitch(name: str) -> tuple[int, str]:
    """The cells that a stitch fills in the chart, and its symbol."""
    take, change, _ = knitting.STITCHES[name]
    cells = take + change
    if name[0] == "C":
        return cells, _cable(name)
    drawing = SYMBOLS.get(name) or SYMBOLS.get(name[0], "")
    one = "".join(
        f'<g transform="translate({c * CELL} 0)">{drawing}</g>' for c in range(cells) if drawing
    )
    return cells, one


def knit_chart(path: Path) -> str:
    """The first panels of the first rounds. A chart reads from right to left and upwards."""
    rounds = [t for t in path.read_text().splitlines() if t.startswith("Rnd ")][:SHOWN_ROUNDS]
    wide = SHOWN_PANELS * knitting.PANEL
    w, h = wide * CELL, SHOWN_ROUNDS * CELL
    rows = []
    for n, line in enumerate(rounds):
        at, stitches = 0, []
        for name in line.partition(": ")[2].split(", "):
            if at == wide:
                break
            cells, drawing = _stitch(name)
            at += cells
            stitches.append(
                f'<g data-stitch="{name}" transform="translate({w - at * CELL} 0)">{drawing}</g>'
            )
        assert at == wide
        rows.append(
            f'<g data-round="{n + 1}" transform="translate(0 {h - (n + 1) * CELL})">'
            f'{"".join(stitches)}<text x="{w + 8}" y="14">{n + 1}</text></g>'
        )
    grid = "".join(f"M{x} 0V{h}" for x in range(0, w + 1, CELL))
    grid += "".join(f"M0 {y}H{w}" for y in range(0, h + 1, CELL))
    size = knitting.PANEL * CELL
    panels = "".join(
        f'<rect x="{p * size + 1.5}" y="{r * CELL + 1.5}" width="{size - 3}" height="{CELL - 3}"/>'
        for r in range(SHOWN_ROUNDS)
        for p in range(SHOWN_PANELS)
    )
    key = "".join(
        f'<li><svg viewBox="0 0 {cells * CELL} {CELL}" style="width:{cells * 1.25}rem" '
        f'aria-hidden="true"><rect width="{cells * CELL}" height="{CELL}"/>{drawing}</svg>'
        f"{text}</li>"
        for name, text in (
            ("K1", "Knit"),
            ("P1", "Purl"),
            ("YO", "Yarn over"),
            ("K2tog", "Knit two together"),
            ("SSK", "Slip, slip, knit"),
            ("C2F", "Cable of 2, front"),
            ("C2B", "Cable of 2, back"),
            ("C4F", "Cable of 4, front"),
            ("C4B", "Cable of 4, back"),
        )
        for cells, drawing in [_stitch(name)]
    )
    return (
        '<h4 class="view-title">Sampler Cowl</h4><div class="scroll" tabindex="0" role="group" '
        f'aria-label="Knitting chart, {wide} stitches wide and {SHOWN_ROUNDS} rounds high">'
        f'<svg class="knit" viewBox="-2 -2 {w + 34} {h + 4}" role="img" '
        'aria-label="Knitting chart">'
        f'<path class="grid" d="{grid}"/>{"".join(rows)}'
        f'<g class="tell knit-panels">{panels}</g></svg></div>'
        f'<ul class="view-key knit-key">{key}</ul>'
        f'<p class="small">The first {wide} of 130 stitches, in the first {SHOWN_ROUNDS} rounds. '
        "Read each round from right to left, and start at the bottom.</p>"
        + tell(
            "All the stitches hold data. Each outlined group of 10 stitches is one of 16,384 ways "
            "to knit it, so it holds 14 bits."
        )
    )


# ---------------------------------------------------------------- sudoku


def sudoku_page(path: Path) -> str:
    """The first six solved grids, with the thick lines of a puzzle book."""
    grids: list[list[str]] = []
    rows: list[list[str]] = []
    for line in path.read_text().splitlines():
        words = line.split()
        if words and all(re.fullmatch(r"[1-9]{9}", w) for w in words):
            rows.append(words)
            if len(rows) == 9:
                grids += [list(column) for column in zip(*rows, strict=True)]
                rows = []
    thin = "".join(f"M{i * 10} 0V90M0 {i * 10}H90" for i in range(1, 9) if i % 3)
    thick = "M30 0V90M60 0V90M0 30H90M0 60H90M0 0H90V90H0Z"
    cells = []
    for n, grid in enumerate(grids[:6], 1):
        digits = "".join(
            f'<text x="{x * 10 + 5}" y="{y * 10 + 7.4}">{d}</text>'
            for y, row in enumerate(grid)
            for x, d in enumerate(row)
        )
        cells.append(
            f'<div><h4>No. {n}</h4><svg viewBox="-1 -1 92 92" role="img" aria-label="Solved grid '
            f'{n}. The rows are {", ".join(grid)}"><rect class="tell" width="90" height="90"/>'
            f'<path class="grid" d="{thin}"/><path class="sudoku-box" d="{thick}"/>{digits}</svg>'
            "</div>"
        )
    return f'<div class="sudoku">{"".join(cells)}</div>' + tell(
        "Each whole grid is one number of 71 bits. One digit alone does not hold a letter, so the "
        "whole grid is marked."
    )


# ---------------------------------------------------------------- weather

READINGS = {
    "temperature_c": "Temperature, \u00b0C",
    "humidity_pct": "Humidity, %",
    "pressure_hpa": "Air pressure, hPa",
    "wind_ms": "Wind, m/s",
    "gust_ms": "Gusts, m/s",
    "wind_dir_deg": "Wind direction, degrees",
    "soil_temp_c": "Soil temperature, \u00b0C",
}


def weather(path: Path) -> str:
    """One small chart for each reading, with the smooth curve that the readings follow."""
    station, *lines = path.read_text().splitlines()
    rows = list(csv.DictReader(lines))
    times = [datetime.fromisoformat(r["timestamp"]) for r in rows]
    counts = [(t - weather_log.START) // weather_log.STEP for t in times]
    curves = [weather_log._curves(n)[0] for n in counts]
    marks = [
        (float(n), f"{t.day} {t:%B}" if t.hour == 0 else f"{t:%H:%M}")
        for n, t in zip(counts, times, strict=True)
        if t.hour % 12 == 0 and t.minute == 0
    ]
    charts, near = "", ""
    for i, (field, name) in enumerate(READINGS.items()):
        points = [(float(n), float(r[field])) for n, r in zip(counts, rows, strict=True)]
        curve = [(float(n), c[i]) for n, c in zip(counts, curves, strict=True)]
        charts += f"<div><h4>{name}</h4>{_plot(name, points, marks, curve, 3)}</div>"
        if not i:
            hours = [(float(counts[k]), f"{times[k]:%H:%M}") for k in range(0, 12, 3)]
            near = _plot(f"{name}, enlarged", points[:12], hours, curve[:12], 3, near=True)
    rain = {float(r["rain_mm"]) for r in rows}
    dry = "It did not rain." if rain == {0.0} else f"The most rain in one row is {max(rain)} mm."
    first, last = times[0], times[-1]
    return (
        f'<h4 class="view-title">{esc(station.removeprefix("# station: "))}</h4>'
        f'<p class="small">{first.day} {first:%B %Y}, {first:%H:%M}, to {last.day} {last:%B %Y}, '
        f"{last:%H:%M}. {len(rows)} readings, one every 10 minutes.</p>"
        '<ul class="view-key tell"><li><i class="plot-line"></i>Reading in the file</li>'
        '<li><i class="plot-curve"></i>Smooth curve</li>'
        '<li><i class="plot-gap"></i>Shift that the data causes</li></ul>'
        f'<div class="tell weather-near"><h4>{next(iter(READINGS.values()))}, the first 12 '
        f"readings enlarged</h4>{near}</div>"
        f'<div class="weather">{charts}</div>'
        f'<p class="small">Rain: {dry} <span class="tell">The rain column holds no data.</span></p>'
        + tell(
            "The writer starts from a smooth curve. It moves each reading a little, so that the "
            "digits near the end hold the data. The very last digit is random."
        )
    )


# ---------------------------------------------------------------- file list


def files(path: Path) -> str:
    """The first files of the archive, as a file manager shows them."""
    rows = []
    with tarfile.open(path) as tar:
        for m in list(tar)[:12]:
            when = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(m.mtime))
            mode = stat.filemode(stat.S_IFREG | m.mode)
            cells = "".join(
                f'<td class="{kind}">{mark(text)}</td>'
                for kind, text in (
                    ("num", when),
                    ("num", str(m.uid)),
                    ("num", str(m.gid)),
                    ("mode", mode),
                )
            )
            rows.append(
                f'<tr><th scope="row">{esc(Path(m.name).name)}</th>{cells}'
                f'<td class="num">{m.size} bytes</td></tr>'
            )
    head = "".join(
        f'<th scope="col">{name}</th>'
        for name in ("Name", "Date modified", "Owner", "Group", "Permissions", "Size")
    )
    return (
        '<h4 class="view-title">jobs</h4><div class="scroll" tabindex="0" role="group" '
        f'aria-label="Files in the folder jobs"><table class="files"><thead><tr>{head}</tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></div>"
        + tell(
            "The date holds 26 bits, the owner 21, the group 21 and the permissions 4. The names "
            "and the empty files hold nothing."
        )
    )


# ---------------------------------------------------------------- reading pages


def recipe(title: str, text: str) -> str:
    """One recipe as a card. The text already has its marks."""
    serves, things, steps = text.split("\n\n")
    items = "".join(f"<li>{t}</li>" for t in things.split("\n"))
    return (
        f'<div class="recipe"><h4>{esc(title)}</h4><p class="recipe-serves">{serves}</p>'
        f"<ul>{items}</ul><p>{steps}</p></div>"
    )


def reading(body: str) -> str:
    """Paragraphs that already have their marks."""
    return f'<div class="reading">{"".join(f"<p>{p}</p>" for p in body.split(chr(10) * 2))}</div>'


def bases(path: Path) -> str:
    """The first sequence of the file, one tile for each base."""
    records = path.read_text().split(">")[1:]
    name, _, body = records[0].partition("\n")
    strand = "".join(body.split())
    tiles = "".join(f'<i class="dna-{b}">{b}</i>' for b in strand)
    return (
        f'<h4 class="view-title">{esc(name.split()[0])}</h4><p class="small">The first of '
        f"{len(records)} sequences, with {len(strand)} bases.</p>"
        f'<div class="dna" role="img" aria-label="{len(strand)} bases: {strand}">{tiles}</div>'
    )
