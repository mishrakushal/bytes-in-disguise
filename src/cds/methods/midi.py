"""MIDI: a four-voice piece in C major. Which scale note sounds, and how loud, is the data.

Each 4/4 bar is one UnitCode unit: 36 notes of 6 bits (8 pitches in the voice's own register,
8 velocities). The voice is known from the pitch and the bar from the unit's own index, so bars
can be lost or reordered.
"""

from pathlib import Path

import mido

from cds.ecc import UnitCode

PPQ = 480
BAR = 4 * PPQ
STEPS = (480, 240, 240, 120)  # ticks per note: bass, tenor, alto, lead
VELOCITIES = tuple(range(50, 130, 10))  # multiples of 10, so that rounding cannot move them
SCALE = [36 + 12 * (d // 7) + (0, 2, 4, 5, 7, 9, 11)[d % 7] for d in range(32)]  # 8 per voice
# (voice, start tick) of the 36 notes, in the order of the unit's digits
SLOTS = [(v, t) for v, step in enumerate(STEPS) for t in range(0, BAR, step)]
CODE = UnitCode(6 * len(SLOTS), parity=0.05)


def _bar(value: int) -> list[mido.Message]:
    events = []  # (tick, is_on, pitch, velocity)
    for voice, start in SLOTS:
        value, digit = divmod(value, 64)
        pitch = SCALE[8 * voice + digit % 8]
        events.append((start, 1, pitch, VELOCITIES[digit // 8]))
        events.append((start + STEPS[voice] - 10, 0, pitch, 0))
    out, now = [], 0
    for tick, _, pitch, velocity in sorted(events):
        out.append(mido.Message("note_on", note=pitch, velocity=velocity, time=tick - now))
        now = tick
    out[0].time += 10  # the last note-off of the previous bar is 10 ticks early
    return out


def encode(data: bytes, out: Path) -> None:
    song = mido.MidiFile(type=1, ticks_per_beat=PPQ)
    head = song.add_track("Four voices in C")
    head.append(mido.MetaMessage("set_tempo", tempo=600_000))
    head.append(mido.MetaMessage("time_signature", numerator=4, denominator=4))
    track = song.add_track("Piano")
    track.append(mido.Message("program_change", program=0))
    for i, unit in enumerate(CODE.encode(data)):
        notes = _bar(unit)
        if i == 0:
            notes[0].time -= 10
        track.extend(notes)
    song.save(out)


def _value(notes: list[tuple[int, int, int]]) -> int | None:
    """Read one bar of (voice, tick, digit). None if it is not a complete bar."""
    notes.sort()
    if [(v, t // STEPS[v] * STEPS[v]) for v, t, _ in notes] != SLOTS:
        return None
    return sum(digit << 6 * i for i, (_, _, digit) in enumerate(notes))


def decode(src: Path) -> bytes:
    bars: dict[int, list[tuple[int, int, int]]] = {}
    for track in mido.MidiFile(src).tracks:
        tick = 0
        for msg in track:
            tick += msg.time
            if msg.type != "note_on" or not msg.velocity:
                continue
            if msg.note in SCALE and msg.velocity in VELOCITIES:
                voice, pitch = divmod(SCALE.index(msg.note), 8)
                digit = pitch + 8 * VELOCITIES.index(msg.velocity)
                bars.setdefault(tick // BAR, []).append((voice, tick % BAR, digit))
    values = (_value(notes) for notes in bars.values())
    return CODE.decode(v for v in values if v is not None)
