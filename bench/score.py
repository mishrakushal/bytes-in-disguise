"""Turn raw results into scores: uv run python -m bench.score"""

import json
import math
from pathlib import Path
from statistics import median
from typing import Any

from bench import spec
from cds.registry import MEDIA, METHODS

RAW = Path("results/raw.json")
OUT = Path("results/results.json")


def clamp(value: float) -> float:
    return min(100.0, max(0.0, value))


def density_score(ratio: float) -> float:
    return clamp(100 * (1 - math.log10(ratio) / 3))


def speed_score(bytes_per_second: float) -> float:
    return clamp(100 * math.log10(bytes_per_second / 1000) / 4)


def balanced(scores: dict[str, float]) -> float:
    """Weighted geometric mean, with every metric raised to at least SCORE_FLOOR."""
    logs = (w * math.log(max(spec.SCORE_FLOOR, scores[m])) for m, w in spec.WEIGHTS.items())
    return math.exp(sum(logs))


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def score_method(name: str, raw: dict[str, Any]) -> dict[str, Any]:
    method = METHODS[name]
    clean = [r for r in raw["eligibility"] if r["method"] == name]
    tests = [r for r in raw["survival"] if r["method"] == name]
    times = [r for r in raw["speed"] if r["method"] == name]
    out: dict[str, Any] = {
        "name": name,
        "title": method.title,
        "medium": method.medium,
        "plain_sight": method.plain_sight,
        "eligible": all(r["status"] == "pass" for r in clean),
        "failed_payloads": [f"{r['kind']} {r['size']}" for r in clean if r["status"] != "pass"],
        "tests": {f"{r['test']}/{r['size']}": r["status"] for r in tests},
        "sizes": {},
        "scores": None,
        "balanced": None,
    }
    if not out["eligible"]:
        return out
    comparable = all(r["status"] != "inapplicable" for r in tests)
    for label, size in spec.SIZES.items():
        carrier = next(
            r["carrier_bytes"] for r in clean if (r["kind"], r["size"]) == ("random", size)
        )
        enc = median(r["encode_s"] for r in times if r["size"] == size)
        dec = median(r["decode_s"] for r in times if r["size"] == size)
        states = [r["status"] for r in tests if r["size"] == size]
        out["sizes"][label] = {
            "carrier_bytes": carrier,
            "ratio": carrier / size,
            "encode_s": enc,
            "decode_s": dec,
            "bytes_per_second": size / (enc + dec),
            "density": density_score(carrier / size),
            "survival": 100 * states.count("pass") / len(states) if comparable else None,
            "speed": speed_score(size / (enc + dec)),
        }
    rows = list(out["sizes"].values())
    out["scores"] = {
        m: _mean([r[m] for r in rows]) if m != "survival" or comparable else None
        for m in spec.WEIGHTS
    }
    if comparable:
        out["balanced"] = balanced(out["scores"])
    return out


def _best(rows: list[dict[str, Any]], value: Any) -> list[str]:
    """Names with the highest value. Values equal at one decimal are a tie."""
    scored = [(round(value(r), 1), r["name"]) for r in rows if value(r) is not None]
    top = max((v for v, _ in scored), default=None)
    return [name for v, name in scored if v == top]


def score(raw: dict[str, Any]) -> dict[str, Any]:
    methods = [score_method(name, raw) for name in METHODS]
    winners = {}
    for medium in MEDIA:
        rows = [m for m in methods if m["medium"] == medium and m["eligible"]]
        winners[medium] = {
            "balanced": _best(rows, lambda r: r["balanced"]),
            **{m: _best(rows, lambda r, m=m: r["scores"][m]) for m in spec.WEIGHTS},
        }
    return {
        "commit": raw["commit"],
        "date": raw["date"],
        "platform": raw["platform"],
        "weights": spec.WEIGHTS,
        "test_names": spec.TESTS,
        "references": raw["references"],
        "winners": winners,
        "methods": methods,
    }


if __name__ == "__main__":
    OUT.write_text(json.dumps(score(json.loads(RAW.read_text())), indent=1) + "\n")
    print(f"wrote {OUT}")
