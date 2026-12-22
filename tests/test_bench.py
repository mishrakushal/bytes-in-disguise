import json
import random
import subprocess
import wave
from importlib.util import find_spec
from pathlib import Path

import mido
import numpy as np
import pytest
from numpy.typing import NDArray

from bench import damage, measure, score, spec
from bench.adapters import midi as midi_adapter
from cds.registry import METHODS


@pytest.mark.parametrize("kind", spec.KINDS)
@pytest.mark.parametrize("size", spec.SIZES.values())
def test_payloads_are_exact_and_repeatable(kind: str, size: int) -> None:
    data = spec.payload(kind, size, "t")
    assert len(data) == size
    assert data == spec.payload(kind, size, "t")
    if kind == "json":
        json.loads(data)


def test_scores_by_hand() -> None:
    assert score.density_score(1) == 100
    assert score.density_score(10) == pytest.approx(66.667, abs=0.001)
    assert score.density_score(5000) == 0
    assert score.speed_score(1000) == 0
    assert score.speed_score(100_000) == 50
    assert score.speed_score(1e9) == 100
    # 64^.45 * 25^.45 * 1^.1 = (8 * 5)^.9
    got = score.balanced({"density": 64, "survival": 25, "speed": 0})
    assert got == pytest.approx(40**0.9)


def test_survival_average_equals_share_of_15() -> None:
    raw: dict[str, list[dict[str, object]]] = {"eligibility": [], "survival": [], "speed": []}
    for n, size in enumerate(spec.SIZES.values()):
        for kind in spec.KINDS:
            row = {"method": "maze", "kind": kind, "size": size, "status": "pass"}
            raw["eligibility"].append(row | {"carrier_bytes": size * 10})
        for i, test in enumerate(spec.TESTS["games"]):
            status = "pass" if i > n else "fail"  # 4, 3 and 2 passes
            raw["survival"].append({"method": "maze", "test": test, "size": size, "status": status})
        raw["speed"].append({"method": "maze", "size": size, "encode_s": 1, "decode_s": 1})
    out = score.score_method("maze", raw)
    assert out["scores"]["survival"] == pytest.approx(100 * 9 / 15)
    assert out["scores"]["density"] == pytest.approx(66.667, abs=0.001)


READY = [n for n in METHODS if find_spec(f"cds.methods.{n}")]


@pytest.mark.parametrize("name", READY)
def test_damage_is_repeatable_and_real(name: str, tmp_path: Path) -> None:
    method = METHODS[name]
    src = tmp_path / f"src{method.ext}"
    method.encode(random.Random(0).randbytes(500), src)

    def content(path: Path) -> list[bytes]:
        return [p.read_bytes() for p in ([path] if path.is_file() else sorted(path.iterdir()))]

    for test in spec.TESTS[method.medium]:
        a, b = tmp_path / f"a-{test}{method.ext}", tmp_path / f"b-{test}{method.ext}"
        damage.apply(method, test, src, a, "x")
        damage.apply(method, test, src, b, "x")
        assert content(a) == content(b)
        if test in ("plain_copy", "nfkc", "lowercase"):  # these can change nothing
            continue
        if (name, test) == ("midi", "round_numbers"):  # all its numbers are multiples of 10
            continue
        assert content(a) != content(src), test


def test_midi_adapter_rounds_uneven_numbers(tmp_path: Path) -> None:
    song = mido.MidiFile()
    song.add_track().extend(
        [
            mido.MetaMessage("set_tempo", tempo=545_455),
            mido.Message("note_on", note=61, velocity=64, time=13),
            mido.Message("note_off", note=61, time=118),
        ]
    )
    song.save(tmp_path / "a.mid")
    midi_adapter.round_numbers(tmp_path / "a.mid", tmp_path / "b.mid")
    tempo, on, off, _ = mido.MidiFile(tmp_path / "b.mid").tracks[0]
    assert (tempo.tempo, on.note, on.velocity, on.time, off.time) == (545_460, 61, 60, 10, 120)


def _wav(path: Path, width: int, rate: int) -> None:
    t = np.arange(2 * rate) / rate
    x = 0.5 * np.sin(2 * np.pi * 1000 * t)
    raw = (x * 127 + 128).astype(np.uint8) if width == 1 else (x * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setparams((1, width, rate, 0, "NONE", ""))
        w.writeframes(raw.tobytes())


def _samples(path: Path) -> tuple[tuple[int, int, int], NDArray[np.float64]]:
    with wave.open(str(path)) as w:
        shape = (w.getnchannels(), w.getsampwidth(), w.getframerate())
        raw = w.readframes(w.getnframes())
    if shape[1] == 1:
        return shape, np.frombuffer(raw, np.uint8) / 128.0 - 1
    return shape, np.frombuffer(raw, "<i2") / 32768.0


@pytest.mark.parametrize("width", [1, 2])
@pytest.mark.parametrize("rate", [32000, 44100])
def test_sound_damage(width: int, rate: int, tmp_path: Path) -> None:
    src = tmp_path / "a.wav"
    _wav(src, width, rate)
    shape, before = _samples(src)
    for test in spec.TESTS["sound"]:
        dst = tmp_path / f"{test}.wav"
        damage.apply(METHODS["modem"], test, src, dst, "x")
        got, after = _samples(dst)
        assert got == shape, test
        if test == "cut_first_half_second":
            assert np.array_equal(after, before[rate // 2 :])
        elif test == "noise_20db":
            snr = 10 * np.log10(np.mean(before**2) / np.mean((after - before) ** 2))
            assert snr == pytest.approx(20, abs=0.3)
        else:
            assert abs(len(after) - len(before)) < rate // 5, test


def _probe(path: Path) -> tuple[int, int, int]:
    cmd = ["ffprobe", "-v", "error", "-count_packets", "-show_entries"]
    cmd += ["stream=width,height,nb_read_packets", "-of", "csv=p=0", str(path)]
    shown = subprocess.run(cmd, check=True, capture_output=True, text=True).stdout
    w, h, n = shown.strip().strip(",").split(",")
    return int(w), int(h), int(n)


def _clip(path: Path, size: str, frames: int) -> None:
    source = f"testsrc2=size={size}:rate=30"
    cmd = ["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", source, "-frames:v", str(frames)]
    subprocess.run([*cmd, "-pix_fmt", "yuv420p", str(path)], check=True)


def test_video_damage(tmp_path: Path) -> None:
    src = tmp_path / "a.mp4"
    _clip(src, "320x240", 300)
    want = {"fps_24": (320, 240, 240), "drop_1pct_frames": (320, 240, 297)}
    want["h264_crf28_half"] = (160, 120, 300)
    for test in spec.TESTS["video"]:
        dst = tmp_path / f"{test}.mp4"
        damage.apply(METHODS["pixel_video"], test, src, dst, "x")
        assert _probe(dst) == pytest.approx(want.get(test, (320, 240, 300)), abs=1), test


def test_frame_drop_works_on_long_videos(tmp_path: Path) -> None:
    src, dst = tmp_path / "a.mp4", tmp_path / "b.mp4"
    _clip(src, "64x48", 30_000)
    damage.apply(METHODS["pixel_video"], "drop_1pct_frames", src, dst, "x")
    assert _probe(dst)[2] == 29_700


def test_text_damage(tmp_path: Path) -> None:
    src = tmp_path / "a.txt"
    src.write_text("Hello \uff21\x07 World  \n" + "word " * 50, encoding="utf-8")
    out = {}
    for test in spec.TESTS["text"]:
        dst = tmp_path / f"{test}.txt"
        damage.apply(METHODS["emoji"], test, src, dst, "x")
        out[test] = dst.read_text(encoding="utf-8")
    before = src.read_text(encoding="utf-8")
    assert out["plain_copy"].startswith("Hello \uff21 World\nword")
    assert out["nfkc"].startswith("Hello A")
    assert out["lowercase"] == before.lower()
    assert max(map(len, out["rewrap_80"].splitlines())) <= 80
    assert out["rewrap_80"].split() == before.split()
    assert len(out["delete_1pct_block"]) == len(before) - 2
    page = tmp_path / "a.html"
    page.write_text("<title>t</title><style>p{}</style><p>One <b>two</b></p><p>three &amp; 4</p>")
    damage.apply(METHODS["typography"], "plain_copy", page, tmp_path / "b.html", "x")
    assert (tmp_path / "b.html").read_text() == "\nOne two\nthree & 4"


def test_failures_are_reported_not_raised(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_: object) -> None:
        raise RuntimeError("x")

    monkeypatch.setattr(damage, "apply", broken)
    assert measure.survival("card_decks", "swap", 100, "t")["status"] == "harness_error"
    monkeypatch.setattr("cds.methods.card_decks.encode", broken)
    assert measure.survival("card_decks", "swap", 100, "t")["status"] == "error"
    assert measure.eligibility("card_decks", "random", 100, "t")["status"] == "error"


def test_rewrap_keeps_paragraphs_and_splits_long_words() -> None:
    out = damage._rewrap("a b\nc\n\n" + "x" * 170)
    assert out == "a b c\n\n" + "x" * 80 + "\n" + "x" * 80 + "\n" + "x" * 10 + "\n"
