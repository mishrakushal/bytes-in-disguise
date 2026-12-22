"""Five damage tests per medium. apply() writes a damaged copy and is repeatable."""

import html.parser
import io
import random
import re
import shutil
import subprocess
import unicodedata
import wave
from collections.abc import Callable
from importlib import import_module
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageEnhance

from bench.spec import TESTS
from cds.registry import Method


def _ffmpeg(*args: str | Path) -> None:
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *map(str, args)]
    subprocess.run(cmd, check=True, capture_output=True)


# ------------------------------------------------------------------------ sound


def _wav_info(path: Path) -> tuple[int, int, int]:
    with wave.open(str(path)) as w:
        return w.getframerate(), w.getnchannels(), w.getsampwidth()


def _sound(test: str, src: Path, dst: Path, rng: random.Random) -> None:
    rate, channels, width = _wav_info(src)
    if rate < 32_000:
        raise ValueError("a sound carrier needs at least 32 kHz, see BENCHMARK.md")
    back = ["-ar", str(rate), "-ac", str(channels), "-c:a", "pcm_u8" if width == 1 else "pcm_s16le"]
    if test in ("mp3_128", "aac_96", "resample_22050"):
        mid = dst.with_name("mid" + {"mp3_128": ".mp3", "aac_96": ".m4a"}.get(test, ".wav"))
        how = {
            "mp3_128": ["-c:a", "libmp3lame", "-b:a", "128k"],
            "aac_96": ["-c:a", "aac", "-b:a", "96k"],
            "resample_22050": ["-ar", "22050"],
        }[test]
        _ffmpeg("-i", src, *how, mid)
        _ffmpeg("-i", mid, *back, dst)
        mid.unlink()
        return
    with wave.open(str(src)) as w:
        raw = w.readframes(w.getnframes())
    if test == "cut_first_half_second":
        raw = raw[rate // 2 * channels * width :]
    else:  # noise_20db: white noise, 20 dB below the mean power of the whole file
        kind, zero = (np.uint8, 128) if width == 1 else (np.dtype("<i2"), 0)
        x = np.frombuffer(raw, kind).astype(np.float64) - zero
        sigma = np.sqrt(np.mean(x**2)) / 10
        x += np.random.default_rng(rng.getrandbits(64)).normal(0, sigma, len(x))
        limit = np.iinfo(kind)
        raw = np.clip(np.rint(x) + zero, limit.min, limit.max).astype(kind).tobytes()
    with wave.open(str(dst), "wb") as w:
        w.setframerate(rate)
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.writeframes(raw)


# ------------------------------------------------------------------------ video


def _video(test: str, src: Path, dst: Path, rng: random.Random) -> None:
    lossless = ["-c:v", "libx264", "-preset", "ultrafast", "-qp", "0"]
    h264 = ["-pix_fmt", "yuv420p", "-c:v", "libx264", "-crf"]
    if test == "h264_crf23":
        how = [*h264, "23"]
    elif test == "h264_crf28_half":
        how = ["-vf", "scale=trunc(iw/4)*2:trunc(ih/4)*2", *h264, "28"]
    elif test == "vp9_crf32":
        how = ["-pix_fmt", "yuv420p", "-c:v", "libvpx-vp9", "-crf", "32", "-b:v", "0"]
        how += ["-cpu-used", "4", "-row-mt", "1"]
    elif test == "fps_24":
        how = ["-vf", "fps=24", *lossless]
    else:  # drop_1pct_frames: the frames are gone and the gap is closed
        probe = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets"]
        probe += ["-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(src)]
        shown = subprocess.run(probe, check=True, capture_output=True, text=True).stdout
        count = int(shown.strip().strip(","))
        gone = sorted(rng.sample(range(count), max(1, count // 100)))
        script = dst.with_name("filter.txt")
        terms = [f"eq(n,{n})" for n in gone]
        while len(terms) > 1:  # a balanced tree: ffmpeg rejects a long flat sum as too deep
            terms = [f"({'+'.join(terms[i : i + 2])})" for i in range(0, len(terms), 2)]
        script.write_text(f"select='not({terms[0]})',setpts=N/FRAME_RATE/TB")
        _ffmpeg("-i", src, "-an", "-/filter:v", script, *lossless, dst)
        script.unlink()
        return
    _ffmpeg("-i", src, "-an", *how, dst)


# ------------------------------------------------------------------------ image


def _image_file(test: str, src: Path, dst: Path, rng: random.Random) -> None:
    image = Image.open(src).convert("RGB")
    if test == "jpeg_75":
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=75)
        image = Image.open(buffer)
    elif test == "resize_50":
        half = (max(1, image.width // 2), max(1, image.height // 2))
        image = image.resize(half, Image.Resampling.LANCZOS)
    elif test == "noise_8":
        noise = np.random.default_rng(rng.getrandbits(64))
        x = np.asarray(image, np.float64)
        x = x + noise.normal(0, 8, x.shape)
        image = Image.fromarray(np.clip(np.rint(x), 0, 255).astype(np.uint8))
    elif test == "contrast_85":
        image = ImageEnhance.Contrast(image).enhance(0.85)
    else:  # crop_2pct
        dx, dy = round(image.width * 0.02), round(image.height * 0.02)
        image = image.crop((dx, dy, image.width - dx, image.height - dy))
    image.save(dst, "PNG", compress_level=1)


def _image(test: str, src: Path, dst: Path, rng: random.Random) -> None:
    dst.mkdir()
    for path in sorted(src.iterdir()):
        _image_file(test, path, dst / path.name, rng)


# ------------------------------------------------------------------------ text


class _Visible(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in ("style", "script", "title"):
            self.hidden += 1
        elif tag in ("p", "br", "div", "h1", "h2", "h3", "li", "tr"):
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("style", "script", "title"):
            self.hidden -= 1

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.parts.append(data)


def _rewrap(text: str) -> str:
    """Join each paragraph, then break it at 80 columns. Longer words are split."""
    paragraphs = []
    for paragraph in re.split(r"\n[ \t]*\n", text):
        lines, line = [], ""
        for word in re.split(r"[ \t\r\n]+", paragraph.strip(" \t\r\n")):
            if line and len(line) + 1 + len(word) > 80:
                lines.append(line)
                line = ""
            line = f"{line} {word}" if line else word
            if len(line) > 80:
                pieces = [line[i : i + 80] for i in range(0, len(line), 80)]
                lines += pieces[:-1]
                line = pieces[-1]
        paragraphs.append("\n".join([*lines, line]))
    return "\n\n".join(paragraphs) + "\n"


def _text(test: str, src: Path, dst: Path, rng: random.Random) -> None:
    text = src.read_bytes().decode("utf-8")
    if test == "plain_copy":
        if src.suffix == ".html":
            parser = _Visible()
            parser.feed(text)
            text = "".join(parser.parts)
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        text = "".join(c for c in text if c in "\n\t" or unicodedata.category(c) != "Cc")
        text = "\n".join(line.rstrip(" \t") for line in text.split("\n"))
    elif test == "nfkc":
        text = unicodedata.normalize("NFKC", text)
    elif test == "lowercase":
        text = text.lower()
    elif test == "rewrap_80":
        text = _rewrap(text)
    else:  # delete_1pct_block
        size = max(1, len(text) // 100)
        at = rng.randrange(len(text) - size + 1)
        text = text[:at] + text[at + size :]
    dst.write_bytes(text.encode("utf-8"))


# ------------------------------------------------- games, physical, structured


def _pick(count: int, share: float, rng: random.Random) -> set[int]:
    return set(rng.sample(range(count), min(count, max(1, round(count * share)))))


def _units(test: str, src: Path, dst: Path, rng: random.Random, adapter: Any) -> None:
    units = list(adapter.split(src))
    if test == "cut_last_5pct":
        units = units[: len(units) - max(1, round(len(units) * 0.05))]
    elif test == "swap":
        # Pick from separate pairs, so that no swap undoes another one.
        pairs = len(units) // 2
        for i in _pick(pairs, 0.05, rng) if pairs else ():
            units[2 * i], units[2 * i + 1] = units[2 * i + 1], units[2 * i]
    elif test == "shuffle":
        rng.shuffle(units)
    else:
        chosen = _pick(len(units), 0.01 if test == "remove_1pct" else 0.05, rng)
        out = []
        for i, unit in enumerate(units):
            if i not in chosen:
                out.append(unit)
            elif test == "duplicate":
                out += [unit, unit]
            elif test == "change_symbol":
                out.append(adapter.mutate(unit, rng))
        units = out
    adapter.join(units, dst, src)


def apply(method: Method, test: str, src: Path, dst: Path, seed: str) -> None:
    """Write a damaged copy of the carrier src to dst. The same seed gives the same damage."""
    if test not in TESTS[method.medium]:
        raise ValueError(f"{test} is not a test for {method.medium}")
    rng = random.Random(f"{seed}/{method.name}/{test}")
    simple: dict[str, Callable[[str, Path, Path, random.Random], None]] = {
        "sound": _sound,
        "video": _video,
        "image": _image,
        "text": _text,
    }
    if method.medium in simple:
        simple[method.medium](test, src, dst, rng)
        return
    adapter = import_module(f"bench.adapters.{method.name}")
    if test in ("resave", "round_numbers", "strip_names"):
        getattr(adapter, test)(src, dst)
    else:
        _units(test, src, dst, rng, adapter)


def carrier_size(path: Path) -> int:
    """Bytes in the file, or in all files of the folder."""
    if path.is_file():
        return path.stat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def discard(path: Path) -> None:
    """Delete a temporary carrier."""
    if path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)
