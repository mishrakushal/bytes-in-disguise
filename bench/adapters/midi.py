"""Unit (record): one bar of the music, a run of note messages with times relative to the bar.

MIDI stores delta times only, so a record keeps no absolute time: a removed bar closes the gap
and shuffled bars play in their new order. Parser: mido. Rounding step: 10 for note times (in
ticks), velocities and tempo. Note and program numbers are codes and stay.
"""

from pathlib import Path

import mido

__all__ = ["join", "resave", "round_numbers", "split", "strip_names"]

NOTES = ("note_on", "note_off")


def _bar_ticks(song: mido.MidiFile) -> int:
    for track in song.tracks:
        for msg in track:
            if msg.type == "time_signature":
                return int(song.ticks_per_beat * 4 * msg.numerator // msg.denominator)
    return int(song.ticks_per_beat * 4)


def _timed(track: mido.MidiTrack) -> list[tuple[int, mido.Message]]:
    """(absolute tick, message), without the end-of-track mark."""
    tick, out = 0, []
    for msg in track:
        tick += msg.time
        if msg.type != "end_of_track":
            out.append((tick, msg))
    return out


def _track(timed: list[tuple[int, mido.Message]]) -> mido.MidiTrack:
    track, now = mido.MidiTrack(), 0
    for tick, msg in timed:
        track.append(msg.copy(time=tick - now))
        now = tick
    return track


def split(src: Path) -> list[list[tuple[int, mido.Message]]]:
    song = mido.MidiFile(src)
    length = _bar_ticks(song)
    bars: dict[int, list[tuple[int, mido.Message]]] = {}
    for track in song.tracks:
        for tick, msg in _timed(track):
            if msg.type in NOTES:
                bars.setdefault(tick // length, []).append((tick % length, msg))
    return [sorted(bars[i], key=lambda e: e[0]) for i in sorted(bars)]


def join(units: list[list[tuple[int, mido.Message]]], dst: Path, src: Path) -> None:
    song = mido.MidiFile(src)
    length = _bar_ticks(song)
    for i, track in enumerate(song.tracks):
        timed = _timed(track)
        if any(msg.type in NOTES for _, msg in timed):
            rest = [(0, msg) for _, msg in timed if msg.type not in NOTES]
            notes = [(n * length + t, msg) for n, unit in enumerate(units) for t, msg in unit]
            song.tracks[i] = _track(rest + notes)
    song.save(dst)


def resave(src: Path, dst: Path) -> None:
    """One merged track (type 0), and real note-off messages instead of velocity 0."""
    song = mido.MidiFile(src)
    merged = mido.merge_tracks(song.tracks)
    out = mido.MidiFile(type=0, ticks_per_beat=song.ticks_per_beat)
    out.tracks.append(
        mido.MidiTrack(
            mido.Message("note_off", note=m.note, velocity=64, channel=m.channel, time=m.time)
            if m.type == "note_on" and m.velocity == 0
            else m
            for m in merged
        )
    )
    out.save(dst)


def round_numbers(src: Path, dst: Path) -> None:
    song = mido.MidiFile(src)
    for i, track in enumerate(song.tracks):
        timed = []
        for tick, msg in _timed(track):
            if msg.type in NOTES and msg.velocity:
                msg = msg.copy(velocity=min(127, round(msg.velocity, -1)))
            elif msg.type == "set_tempo":
                msg = msg.copy(tempo=round(msg.tempo, -1))
            timed.append((round(tick, -1), msg))
        song.tracks[i] = _track(timed)
    song.save(dst)


def strip_names(src: Path, dst: Path) -> None:
    song = mido.MidiFile(src)
    for track in song.tracks:
        for i, msg in enumerate(track):
            if msg.type in ("track_name", "instrument_name"):
                track[i] = msg.copy(name="")
            elif msg.type in ("text", "copyright", "lyrics", "marker", "cue_marker"):
                track[i] = msg.copy(text="")
    song.save(dst)
