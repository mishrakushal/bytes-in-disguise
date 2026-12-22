"""Build dashboard/index.html: one file with all data, pictures and scripts inside.

Run dashboard/examples.py first. It makes the examples that this script reads.
"""

import base64
import html
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent
TEST_LABELS = {
    "mp3_128": "MP3, 128 kbps",
    "aac_96": "AAC, 96 kbps",
    "resample_22050": "Resample to 22.05 kHz",
    "noise_20db": "Noise, 20 dB",
    "cut_first_half_second": "First 0.5 s cut",
    "h264_crf23": "H.264, CRF 23",
    "h264_crf28_half": "H.264, CRF 28, half size",
    "vp9_crf32": "VP9, CRF 32",
    "fps_24": "Convert to 24 fps",
    "drop_1pct_frames": "1% of frames dropped",
    "jpeg_75": "JPEG, quality 75",
    "resize_50": "Resize to 50%",
    "noise_8": "Noise, sigma 8",
    "contrast_85": "Contrast -15%",
    "crop_2pct": "2% cropped at each edge",
    "plain_copy": "Copy as plain text",
    "nfkc": "Unicode NFKC",
    "lowercase": "Lowercase",
    "rewrap_80": "New line breaks at 80",
    "delete_1pct_block": "1% block deleted",
    "change_symbol": "One symbol changed in 5%",
    "remove": "5% removed",
    "duplicate": "5% duplicated",
    "swap": "5% swapped",
    "cut_last_5pct": "Last 5% cut off",
    "resave": "Saved again by a parser",
    "remove_1pct": "1% of records removed",
    "shuffle": "Records shuffled",
    "round_numbers": "One decimal digit rounded",
    "strip_names": "Names and comments removed",
}


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def build(results_path: Path) -> str:
    results = json.loads(read(results_path))
    examples = json.loads(read(ROOT / "out/examples.json"))
    texts = json.loads(read(HERE / "methods.json"))
    methods = [
        m
        | texts[m["name"]]
        | {"bytes": examples[m["name"]]["bytes"], "files": examples[m["name"]]["files"]}
        for m in results["methods"]
    ]
    data = results | {
        "methods": methods,
        "test_labels": TEST_LABELS,
        "blind": json.loads(read(HERE / "blind_check.json")),
        "award": json.loads(read(ROOT / "awards.json"))["most_creative"],
    }
    font = base64.b64encode((HERE / "font.woff2").read_bytes()).decode()
    parts = {
        "__FONT__": f"data:font/woff2;base64,{font}",
        "__LYRICS__": html.escape(read(ROOT / "samples/jingle_bells.txt")),
        "__HERO__": examples["landscape"]["html"],
        "__HERO_BYTES__": f"{examples['landscape']['bytes']:,}",
        "__FLOW__": read(HERE / "flow.svg"),
        "__PLATFORM__": html.escape(results["platform"]),
        "__COMMIT__": results["commit"][:7],
        "__DATE__": results["date"][:10],
        "__TEMPLATES__": "\n".join(
            f'<template id="ex-{name}">{example["html"]}</template>'
            for name, example in examples.items()
        ),
        "__RESTORE__": read(HERE / "restore.html"),
        "__DATA__": json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"),
    }
    page = read(HERE / "template.html")
    for key, value in parts.items():
        if key not in page:
            raise SystemExit(f"{key} is not in the template")
        page = page.replace(key, value)
    return page


if __name__ == "__main__":
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results/results.json"
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / "index.html"
    target.write_text(build(source), encoding="utf-8")
    print(f"{target}: {target.stat().st_size:,} bytes")
