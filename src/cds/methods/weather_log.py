"""Weather log: a station's CSV export, one row every 10 minutes, 5 bytes per row.

Each reading follows a smooth daily and seasonal curve. The value nearest the curve whose
digit above the last one equals the data (mod 2**bits) is printed. The last digit is filler
in -4..4, so that rounding it away never changes the data digits. The timestamp orders the rows.
"""

import csv
import math
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from cds.ecc import protect, recover

START = datetime(2021, 3, 1)
STEP = timedelta(minutes=10)
PARITY = 0.08  # 1% of the rows can be lost
ROW = 5  # bytes
# name, data steps per unit, bits, printed decimals. The bits add up to 8 * ROW.
FIELDS = (
    ("temperature_c", 100, 6, 3),
    ("humidity_pct", 100, 6, 3),
    ("pressure_hpa", 100, 6, 3),
    ("wind_ms", 100, 5, 3),
    ("gust_ms", 100, 5, 3),
    ("wind_dir_deg", 10, 7, 2),
    ("soil_temp_c", 100, 5, 3),
)


def _curves(n: int) -> tuple[list[float], float]:
    """Readings of row n in FIELDS order, and the rain (which holds no data)."""
    day = n / 144
    turn = 2 * math.pi
    season = -math.cos(turn * (day + 45) / 365.25)  # day 0 is 1 March
    sun = math.cos(turn * (day - 15 / 24))  # warmest at 15:00
    front = 0.6 * math.sin(turn * day / 5.3) + 0.4 * math.sin(turn * day / 11.7 + 1)
    temp = 10 + 8 * season + (3.5 + 1.5 * season) * sun + 2.5 * front
    humidity = min(92.0, max(35.0, 72 - 6 * season - 13 * sun - 7 * front))
    pressure = 1013 + 8 * front + 4 * math.sin(turn * day / 3.9 + 2) + 6 * math.sin(day / 3.7)
    pressure += 0.6 * math.cos(2 * turn * (day - 10 / 24))
    wind = max(1.0, 3.2 + 1.1 * sun - 1.5 * front + 0.6 * math.sin(turn * day / 0.37))
    gust = 1.45 * wind + 1
    direction = 220 + 70 * math.sin(turn * day / 6.1) + 35 * math.sin(turn * day / 1.7)
    soil = 10 + 7 * season + 0.8 * math.cos(turn * (day - 18 / 24)) + front
    shower = math.sin(n * 0.7) + math.sin(n * 0.13)
    rain = 0.2 * math.ceil(2 * (shower - 0.6)) if front < -0.45 and shower > 0.6 else 0.0
    return [temp, humidity, pressure, wind, gust, direction, soil], rain


def encode(data: bytes, out: Path) -> None:
    coded = protect(data, PARITY)
    coded += bytes(-len(coded) % ROW)
    filler = np.random.default_rng(2021).integers(-4, 5, (len(coded) // ROW, len(FIELDS)))
    lines = [
        "# station: Larkfield Meadow",
        ",".join(["timestamp", *(f[0] for f in FIELDS), "rain_mm"]),
    ]
    for n, extra in enumerate(filler.tolist()):
        value = int.from_bytes(coded[n * ROW : (n + 1) * ROW], "big")
        curve, rain = _curves(n)
        cells = [f"{START + n * STEP:%Y-%m-%d %H:%M}"]
        for (_, scale, bits, places), target, digit in zip(FIELDS, curve, extra, strict=True):
            value, symbol = divmod(value, 1 << bits)
            near = round(target * scale)
            half = 1 << bits - 1
            near += (symbol - near + half) % (1 << bits) - half
            cells.append(f"{(near * 10 + digit) / (scale * 10):.{places}f}")
        lines.append(",".join([*cells, f"{rain:.1f}"]))
    out.write_text("\n".join(lines) + "\n")


def _row(record: dict[str, str]) -> tuple[int, bytes]:
    n = (datetime.fromisoformat(record["timestamp"]) - START) // STEP
    value, shift = 0, 0
    for name, scale, bits, _ in FIELDS:
        value |= (round(float(record[name]) * scale) % (1 << bits)) << shift
        shift += bits
    return n, value.to_bytes(ROW, "big")


def decode(src: Path) -> bytes:
    text = src.read_text().splitlines()
    lines = [x for x in text if x and not x.lstrip('"').startswith("#")]
    after = lines[0].lstrip('"').removeprefix("timestamp").lstrip('"')
    rows: dict[int, bytes] = {}
    for record in csv.DictReader(lines, delimiter=after[0]):
        try:
            n, body = _row(record)
        except (ValueError, TypeError, KeyError, OverflowError):
            continue  # a damaged row is a lost row
        if 0 <= n < 2 * len(lines) + 100:  # a damaged year must not size the buffer
            rows[n] = body
    size = max(rows, default=-1) + 1
    coded = b"".join(rows.get(n, bytes(ROW)) for n in range(size))
    erased = [n * ROW + i for n in range(size) if n not in rows for i in range(ROW)]
    return recover(coded, PARITY, erased)
