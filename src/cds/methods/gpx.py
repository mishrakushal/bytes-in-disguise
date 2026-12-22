"""GPX track: one trackpoint holds one 88-bit unit in the small digits of its position.

Latitude, longitude and elevation are printed with 13, 14 and 12 decimals. The data is the value
without its last digit, modulo 2**25, 2**29 and 2**35: a few metres of GPS jitter around a
smooth ride. The route is cover only; the decoder reads each point on its own, in any order.
"""

import math
import random
import xml.etree.ElementTree as ET
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from cds.ecc import UnitCode, from_digits, to_digits

CODE = UnitCode(88, parity=0.05)
BASES = (1 << 25, 1 << 29, 1 << 35)  # latitude, longitude, elevation
PLACES = (12, 13, 11)  # decimals that carry data; one more, meaningless, digit is printed
HOME = (46.6, 2.45)
FIRST_RIDE = datetime(2024, 4, 6, 8, tzinfo=UTC)
PER_DAY = 1440  # 4 hours at one point each 10 s


def _ride(day: int, count: int) -> list[tuple[float, float, float]]:
    """A smooth loop from home at about 6 m/s: (latitude, longitude, elevation)."""
    rng = random.Random(f"gpx/{day}")
    turn = rng.uniform(0, math.tau)
    waves = [(k, a, rng.uniform(0, math.tau)) for k, a in ((3, 0.12), (7, 0.04), (19, 0.012))]
    radius = count * 60 / math.tau / 1.05

    def at(angle: float) -> tuple[float, float]:
        r = radius * (1 + sum(a * math.sin(k * angle + p) for k, a, p in waves))
        return r * math.cos(angle + turn), r * math.sin(angle + turn)

    x0, y0 = at(0)
    points = []
    for i in range(count):
        x, y = at(math.tau * i / count)
        east, north = x - x0, y - y0
        lat = HOME[0] + north / 111_200
        lon = HOME[1] + east / (111_200 * math.cos(math.radians(HOME[0])))
        points.append((lat, lon, 310 + 60 * math.sin(east / 1900) + 40 * math.sin(north / 1300)))
    return points


def encode(data: bytes, out: Path) -> None:
    units = CODE.encode(data)
    jitter = random.Random("gpx/last-digit")
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<gpx version="1.1" creator="Bike computer" xmlns="http://www.topografix.com/GPX/1/1">',
        " <trk>",
        "  <name>Spring training</name>",
        "  <type>cycling</type>",
        "  <trkseg>",
    ]
    for day, first in enumerate(range(0, len(units), PER_DAY)):
        part = units[first : first + PER_DAY]
        for i, (unit, point) in enumerate(zip(part, _ride(day, len(part)), strict=True)):
            texts = []
            for value, digit, base, places in zip(
                point, to_digits(unit, BASES), BASES, PLACES, strict=True
            ):
                near = round(value * 10**places)
                near += (digit - near + base // 2) % base - base // 2
                fine = near * 10 + jitter.randint(-4, 4)
                texts.append(f"{Decimal(fine).scaleb(-places - 1):f}")
            when = FIRST_RIDE + timedelta(days=day, seconds=10 * i)
            lines.append(
                f'   <trkpt lat="{texts[0]}" lon="{texts[1]}"><ele>{texts[2]}</ele>'
                f"<time>{when:%Y-%m-%dT%H:%M:%SZ}</time></trkpt>"
            )
    lines += ["  </trkseg>", " </trk>", "</gpx>", ""]
    out.write_bytes("\n".join(lines).encode())


def decode(src: Path) -> bytes:
    units = []
    for point in ET.parse(src).getroot().iterfind(".//{*}trkpt"):
        try:
            texts = (point.attrib["lat"], point.attrib["lon"], point.findtext("{*}ele", ""))
            digits = [
                int(Decimal(text).scaleb(places).to_integral_value(ROUND_HALF_UP)) % base
                for text, base, places in zip(texts, BASES, PLACES, strict=True)
            ]
        except (KeyError, ArithmeticError, ValueError):
            continue
        units.append(from_digits(digits, BASES))
    return CODE.decode(units)
