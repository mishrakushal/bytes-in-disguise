"""Unit: one VEVENT. Parser: the content-line reader below (the method has its own).

resave: properties in reverse order, DTEND written as DURATION, VALUE=DATE-TIME on DTSTART,
lines folded at 50 octets. round_numbers: every date-time and duration goes to a multiple of
10 minutes; PRIORITY is a code and stays. strip_names: SUMMARY, DESCRIPTION, LOCATION, COMMENT,
CATEGORIES and the calendar name are emptied, and each UID becomes its event number.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path

TEXT = ("SUMMARY", "DESCRIPTION", "LOCATION", "COMMENT", "CATEGORIES", "X-WR-CALNAME")
TIMES = ("DTSTAMP", "DTSTART", "DTEND", "CREATED", "LAST-MODIFIED")
FORMAT = "%Y%m%dT%H%M%SZ"
Event = list[tuple[str, str]]  # (name with parameters, value)


def _parse(src: Path) -> tuple[Event, list[Event]]:
    """Return the calendar properties and the events."""
    lines: list[str] = []
    for raw in src.read_bytes().decode().splitlines():
        if raw[:1] in (" ", "\t"):
            lines[-1] += raw[1:]
        elif raw:
            lines.append(raw)
    head: Event = []
    events: list[Event] = []
    inside = False
    for line in lines:
        name, _, value = line.partition(":")
        if name in ("BEGIN", "END"):
            if value == "VEVENT":
                inside = name == "BEGIN"
                if inside:
                    events.append([])
        else:
            (events[-1] if inside else head).append((name, value))
    return head, events


def _write(dst: Path, head: Event, events: list[Event], width: int = 75) -> None:
    lines = ["BEGIN:VCALENDAR", *(f"{n}:{v}" for n, v in head)]
    for event in events:
        lines += ["BEGIN:VEVENT", *(f"{n}:{v}" for n, v in event), "END:VEVENT"]
    lines.append("END:VCALENDAR")
    folded = []
    for line in lines:  # the text is ASCII, so characters are octets
        folded.append(line[:width])
        folded += [" " + line[i : i + width - 1] for i in range(width, len(line), width - 1)]
    dst.write_bytes("".join(x + "\r\n" for x in folded).encode())


def split(src: Path) -> list[Event]:
    return _parse(src)[1]


def join(units: list[Event], dst: Path, src: Path) -> None:
    _write(dst, _parse(src)[0], units)


def _when(text: str) -> datetime:
    return datetime.strptime(text, FORMAT).replace(tzinfo=UTC)


def resave(src: Path, dst: Path) -> None:
    head, events = _parse(src)
    for i, event in enumerate(events):
        values = dict(event)
        length = _when(values["DTEND"]) - _when(values["DTSTART"])
        hours, minutes = divmod(int(length.total_seconds()) // 60, 60)
        duration = "PT" + (f"{hours}H" if hours else "") + (f"{minutes}M" if minutes else "")
        new = {"DTEND": ("DURATION", duration)}
        new["DTSTART"] = ("DTSTART;VALUE=DATE-TIME", values["DTSTART"])
        events[i] = [new.get(n, (n, v)) for n, v in reversed(event)]
    _write(dst, head, events, width=50)


def _round(name: str, value: str) -> str:
    if name not in TIMES:
        return value
    seconds = (int(_when(value).timestamp()) + 300) // 600 * 600
    return (datetime(1970, 1, 1, tzinfo=UTC) + timedelta(seconds=seconds)).strftime(FORMAT)


def round_numbers(src: Path, dst: Path) -> None:
    head, events = _parse(src)
    _write(dst, head, [[(n, _round(n, v)) for n, v in event] for event in events])


def strip_names(src: Path, dst: Path) -> None:
    head, events = _parse(src)
    head = [(n, "" if n in TEXT else v) for n, v in head]
    events = [
        [(n, str(i) if n == "UID" else "" if n in TEXT else v) for n, v in event]
        for i, event in enumerate(events)
    ]
    _write(dst, head, events)
