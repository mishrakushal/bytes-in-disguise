"""The official benchmark: uv run python -m bench.run

It stops if the code or the rules have uncommitted changes, and records the commit.
Eligibility and survival run in parallel. The speed trials run alone, one at a time.
"""

import base64
import datetime
import gzip
import io
import json
import platform
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from typing import Any

from PIL import Image, ImageDraw

from bench import measure, spec
from bench.score import RAW
from cds.registry import METHODS

FROZEN = ["bench", "src", "pyproject.toml", "uv.lock"]


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def _ffmpeg_version() -> str:
    """Only the version: the rest of the output holds local paths."""
    out = subprocess.run(["ffmpeg", "-version"], check=True, capture_output=True, text=True).stdout
    return out.split()[2]


def _references(size: int) -> dict[str, int]:
    """Ordinary storage, for comparison only. The PDF shows the data as base64 text."""
    data = spec.payload("random", size, spec.OFFICIAL_SEED)
    text = base64.b64encode(data).decode()
    pages = []
    for start in range(0, len(text), 90 * 70):
        page = Image.new("1", (1240, 1754), 1)
        part = text[start : start + 90 * 70]
        lines = "\n".join(part[i : i + 90] for i in range(0, len(part), 90))
        ImageDraw.Draw(page).text((60, 60), lines, fill=0)
        pages.append(page)
    pdf = io.BytesIO()
    pages[0].save(pdf, "PDF", save_all=True, append_images=pages[1:])
    return {
        "raw": size,
        "base64": len(text),
        "gzip": len(gzip.compress(data, mtime=0)),
        "pdf": len(pdf.getvalue()),
    }


def main() -> int:
    if dirty := _git("status", "--porcelain", "--", *FROZEN):
        print(f"The frozen files have uncommitted changes:\n{dirty}", file=sys.stderr)
        return 1
    seed = spec.OFFICIAL_SEED
    raw: dict[str, Any] = {
        "commit": _git("rev-parse", "HEAD").strip(),
        "date": datetime.date.today().isoformat(),
        "platform": f"{platform.system()} {platform.machine()}, Python {platform.python_version()}, "
        f"ffmpeg {_ffmpeg_version()}",
        "references": {label: _references(size) for label, size in spec.SIZES.items()},
    }
    sizes = sorted(spec.SIZES.values(), reverse=True)
    with ProcessPoolExecutor(6) as pool:
        clean = [
            pool.submit(measure.eligibility, name, kind, size, seed)
            for size in sizes
            for name in METHODS
            for kind in spec.KINDS
        ]
        tests = [
            pool.submit(measure.survival, name, test, size, seed)
            for size in sizes
            for name, method in METHODS.items()
            for test in spec.TESTS[method.medium]
        ]
        raw["eligibility"] = [f.result() for f in clean]
        raw["survival"] = [f.result() for f in tests]
    print("eligibility and survival are done", flush=True)
    ok = {name for name in METHODS} - {
        r["method"] for r in raw["eligibility"] if r["status"] != "pass"
    }
    raw["speed"] = []
    RAW.parent.mkdir(exist_ok=True)
    RAW.write_text(json.dumps(raw, indent=1) + "\n")  # keep this part if a later step crashes
    if faults := [r for r in raw["survival"] if r["status"] == "harness_error"]:
        print(f"The benchmark itself failed, so there is no result:\n{faults}", file=sys.stderr)
        return 1
    for name in METHODS:
        if name not in ok:
            continue
        for size in spec.SIZES.values():
            for trial in range(spec.SPEED_TRIALS):
                raw["speed"].append(measure.speed(name, size, seed) | {"trial": trial})
        print(f"speed: {name}", flush=True)
    RAW.write_text(json.dumps(raw, indent=1) + "\n")
    print(f"wrote {RAW}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
