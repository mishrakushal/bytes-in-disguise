"""Calendar: one VEVENT holds one 48-bit unit in its dates, times and status properties.

Data: workday, start (10-minute grid, from 07:00) and length of the meeting; which pair of days
before it saw the event CREATED and then LAST-MODIFIED, each with a 10-minute slot;
TRANSP, CLASS, STATUS and PRIORITY. Titles, rooms, notes, categories and UID are cover only.
CREATED and LAST-MODIFIED carry under 5 minutes of jitter and are read to the nearest 10.
"""

import hashlib
import math
import random
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cds.ecc import UnitCode, from_digits, to_digits

CODE = UnitCode(48, parity=0.05)
MONDAY = datetime(2022, 1, 3, tzinfo=UTC)
# workday, start, length, slot created, slot modified, pair of days (created before modified),
# TRANSP, CLASS, STATUS, PRIORITY
BASES = (1024, 64, 8, 64, 64, 4096, 2, 2, 2, 4)
TRANSP = ("OPAQUE", "TRANSPARENT")
CLASS = ("PUBLIC", "PRIVATE")
STATUS = ("CONFIRMED", "TENTATIVE")
PRIORITY = ("0", "1", "5", "9")
TITLES = (
    ("Team standup", "Meeting"),
    ("1:1 catch-up", "Meeting"),
    ("Sprint planning", "Planning"),
    ("Design review", "Review"),
    ("Budget check", "Finance"),
    ("Customer call", "Sales"),
    ("Interview", "Hiring"),
    ("Onboarding session", "Training"),
    ("Release retro", "Review"),
    ("Roadmap sync", "Planning"),
    ("Support handover", "Support"),
    ("Safety briefing", "Training"),
)
NOTES = (
    "Agenda is in the shared folder.",
    "Please read the notes beforehand.",
    "Bring your open questions.",
    "Dial-in details as usual.",
    "Short one - we start on time.",
    "Follow-up from last week.",
)
ROOMS = [f"Room {floor}.{n:02}" for floor in (1, 2, 3) for n in range(1, 9)]


def _stamp(when: datetime) -> str:
    return f"{when:%Y%m%dT%H%M%SZ}"


def _event(unit: int) -> tuple[datetime, int, datetime, datetime, list[str]]:
    day, slot, length, made, edit, pair, *flags = to_digits(unit, BASES)
    older = (1 + math.isqrt(1 + 8 * pair)) // 2  # pair = older * (older - 1) / 2 + newer
    newer = pair - older * (older - 1) // 2  # and 0 <= newer < older
    date = MONDAY + timedelta(weeks=day // 5, days=day % 5)
    start = date + timedelta(minutes=7 * 60 + 10 * slot)
    created = date - timedelta(days=older + 1) + timedelta(minutes=7 * 60 + 10 * made)
    changed = date - timedelta(days=newer + 1) + timedelta(minutes=7 * 60 + 10 * edit)
    props = [
        f"{name}:{values[flag]}"
        for name, values, flag in zip(
            ("TRANSP", "CLASS", "STATUS", "PRIORITY"),
            (TRANSP, CLASS, STATUS, PRIORITY),
            flags,
            strict=True,
        )
    ]
    return start, 10 * (length + 2), created, changed, props


def encode(data: bytes, out: Path) -> None:
    jitter = random.Random("calendar/jitter")
    free = dict.fromkeys(ROOMS, MONDAY)  # when each room is free again
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Office//Shared Calendar 4.2//EN",
        "CALSCALE:GREGORIAN",
        "X-WR-CALNAME:Office calendar",
    ]
    events = sorted((_event(unit), i) for i, unit in enumerate(CODE.encode(data)))
    for (start, minutes, created, changed, props), i in events:
        seed = hashlib.sha256(f"calendar/{i}".encode()).digest()
        title, category = TITLES[seed[0] % len(TITLES)]
        end = start + timedelta(minutes=minutes)
        open_rooms = [room for room in ROOMS if free[room] <= start]
        room = open_rooms[seed[1] % len(open_rooms)] if open_rooms else "Video call"
        free[room] = end
        lines += [
            "BEGIN:VEVENT",
            f"UID:{seed[2:12].hex()}@office.example",
            "DTSTAMP:20261201T060000Z",
            f"DTSTART:{_stamp(start)}",
            f"DTEND:{_stamp(end)}",
            f"SUMMARY:{title}",
            f"LOCATION:{room}",
            f"DESCRIPTION:{NOTES[seed[12] % len(NOTES)]}",
            *([f"COMMENT:{NOTES[seed[13] % len(NOTES)]}"] if seed[14] < 24 else []),
            f"CATEGORIES:{category}",
            f"CREATED:{_stamp(created + timedelta(seconds=jitter.randint(-290, 290)))}",
            f"LAST-MODIFIED:{_stamp(changed + timedelta(seconds=jitter.randint(-290, 290)))}",
            *props,
            "END:VEVENT",
        ]
    lines += ["END:VCALENDAR", ""]
    out.write_bytes("\r\n".join(lines).encode())


def _time(text: str) -> datetime:
    return datetime.strptime(text, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)


def _minutes(event: dict[str, str]) -> int:
    if "DTEND" in event:
        return round((_time(event["DTEND"]) - _time(event["DTSTART"])).total_seconds() / 60)
    match = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?", event["DURATION"])
    if match is None:
        raise ValueError("unknown duration")
    return 60 * int(match[1] or 0) + int(match[2] or 0)


def _unit(event: dict[str, str]) -> int:
    start = _time(event["DTSTART"])
    weeks, weekday = divmod((start - MONDAY).days, 7)
    if weekday > 4:
        raise ValueError("not a workday")
    date = MONDAY + timedelta(weeks=weeks, days=weekday)
    created, changed = (
        round((_time(event[name]) - MONDAY).total_seconds() / 600)  # in 10-minute steps
        for name in ("CREATED", "LAST-MODIFIED")
    )
    created_day, made = divmod(created - 7 * 6, 144)
    changed_day, edit = divmod(changed - 7 * 6, 144)
    today = (date - MONDAY).days
    older, newer = today - created_day - 1, today - changed_day - 1
    if not 0 <= newer < older:
        raise ValueError("an event is created, then changed, then held")
    digits = [
        weeks * 5 + weekday,
        round((start - date).total_seconds() / 600) - 7 * 6,
        _minutes(event) // 10 - 2,
        made,
        edit,
        older * (older - 1) // 2 + newer,
        TRANSP.index(event["TRANSP"]),
        CLASS.index(event["CLASS"]),
        STATUS.index(event["STATUS"]),
        PRIORITY.index(event["PRIORITY"]),
    ]
    return from_digits(digits, BASES)


def decode(src: Path) -> bytes:
    text = re.sub(r"\r?\n[ \t]", "", src.read_bytes().decode())  # unfold long lines
    units = []
    for block in re.findall(r"^BEGIN:VEVENT\r?$(.*?)^END:VEVENT\r?$", text, re.M | re.S):
        event = {}
        for line in block.splitlines():
            head, _, value = line.partition(":")
            event[head.partition(";")[0].upper()] = value
        try:
            units.append(_unit(event))
        except Exception:  # one damaged event is one lost unit
            continue
    return CODE.decode(units)
