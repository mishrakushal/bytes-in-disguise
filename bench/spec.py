"""The benchmark rules as constants. BENCHMARK.md explains them. Frozen before the run."""

import hashlib
import json

SIZES = {"1 KB": 1_000, "10 KB": 10_000, "100 KB": 100_000}
KINDS = ("random", "text", "json", "zeros")
OFFICIAL_SEED = "official-2026"
WEIGHTS = {"density": 0.45, "survival": 0.45, "speed": 0.10}
SPEED_TRIALS = 5
DECODE_TIMEOUT = 300  # seconds; longer counts as a failure
SCORE_FLOOR = 1.0

TESTS = {
    "sound": ("mp3_128", "aac_96", "resample_22050", "noise_20db", "cut_first_half_second"),
    "video": ("h264_crf23", "h264_crf28_half", "vp9_crf32", "fps_24", "drop_1pct_frames"),
    "image": ("jpeg_75", "resize_50", "noise_8", "contrast_85", "crop_2pct"),
    "text": ("plain_copy", "nfkc", "lowercase", "rewrap_80", "delete_1pct_block"),
    "games": ("change_symbol", "remove", "duplicate", "swap", "cut_last_5pct"),
    "physical": ("change_symbol", "remove", "duplicate", "swap", "cut_last_5pct"),
    "structured": ("resave", "remove_1pct", "shuffle", "round_numbers", "strip_names"),
}

# (method, test) pairs that cannot be applied. Decided before any result exists.
INAPPLICABLE: frozenset[tuple[str, str]] = frozenset()

_WORDS = (
    "the of and to in is that it was for on are with as his they be at one have this from or had"
    " by hot word but what some we can out other were all there when up use your how said an each"
    " she which do their time if will way about many then them write would like so these her long"
    " make thing see him two has look more day could go come did number sound no most people my"
    " over know water than call first who may down side been now find"
).split()


def _stream(label: str, size: int) -> bytes:
    return hashlib.shake_256(label.encode()).digest(size)


def payload(kind: str, size: int, seed: str) -> bytes:
    """Return exactly size bytes. The result does not depend on any library version."""
    noise = _stream(f"{seed}/{kind}/{size}", size)
    if kind == "random":
        return noise
    if kind == "zeros":
        return bytes(size)
    if kind == "text":
        words = (_WORDS[b % len(_WORDS)] + (".\n" if b > 240 else " ") for b in noise)
        return "".join(words).encode()[:size].ljust(size, b".")
    if kind == "json":
        records: list[dict[str, object]] = []
        used = 40
        for i in range(0, size, 4):
            record = {"id": i // 4, "name": _WORDS[noise[i] % len(_WORDS)], "score": noise[i + 1]}
            used += len(json.dumps(record)) + 2
            if used > size:
                break
            records.append(record)
        text = json.dumps({"records": records, "pad": ""})
        return (text[:-2] + "-" * (size - len(text)) + text[-2:]).encode()
    raise ValueError(kind)
