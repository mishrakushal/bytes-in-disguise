"""Unit: one data row of the CSV file. resave, round_numbers and strip_names use the csv module.

resave writes another dialect: semicolons, every cell quoted, CRLF, a trailing zero on each
number and ISO 8601 times with seconds. round_numbers removes the last printed decimal of
every reading (an integer goes to a multiple of 10) and rounds times to 10 minutes.
strip_names removes the "#" station line.
"""

import csv
from collections.abc import Callable
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path


def split(src: Path) -> list[str]:
    return [x for x in src.read_text().splitlines() if not x.startswith(("#", "timestamp"))]


def join(units: list[str], dst: Path, src: Path) -> None:
    head = [x for x in src.read_text().splitlines() if x.startswith(("#", "timestamp"))]
    dst.write_text("".join(x + "\n" for x in head + units))


def _rewrite(
    src: Path,
    dst: Path,
    time: Callable[[datetime], str],
    number: Callable[[Decimal], str],
    delimiter: str = ",",
    quoting: int = csv.QUOTE_MINIMAL,
    end: str = "\n",
) -> None:
    with src.open(newline="") as f:
        rows = list(csv.reader(f))
    with dst.open("w", newline="") as f:
        out = csv.writer(f, delimiter=delimiter, quoting=quoting, lineterminator=end)  # type: ignore[arg-type]
        for row in rows:
            if row[0][:1].isdigit():
                when = time(datetime.fromisoformat(row[0]))
                row = [when, *(number(Decimal(x)) for x in row[1:])]
            out.writerow(row)


def resave(src: Path, dst: Path) -> None:
    def longer(x: Decimal) -> str:
        places = -int(x.as_tuple().exponent)
        return f"{x:.{places + 1}f}"

    _rewrite(src, dst, datetime.isoformat, longer, ";", csv.QUOTE_ALL, "\r\n")


def round_numbers(src: Path, dst: Path) -> None:
    def shorter(x: Decimal) -> str:
        places = -int(x.as_tuple().exponent)
        if places <= 0:
            return str(int(x.quantize(Decimal("1E1"))))
        return str(x.quantize(Decimal(1).scaleb(1 - places)))

    def nearest(t: datetime) -> str:
        step = timedelta(minutes=10)
        t = datetime.min + round((t - datetime.min) / step) * step
        return f"{t:%Y-%m-%d %H:%M}"

    _rewrite(src, dst, nearest, shorter)


def strip_names(src: Path, dst: Path) -> None:
    lines = src.read_text().splitlines()
    dst.write_text("".join(x + "\n" for x in lines if not x.startswith("#")))
