"""Build dashboard/index.html: one file with all data, pictures and scripts inside.

Run dashboard/examples.py and dashboard/trace.py first. They make the files that this script reads.
The last step hides the lyrics in the text of the page, with the method "zero_width".
"""

import base64
import html
import json
import re
import sys
from collections.abc import Iterable
from pathlib import Path

from cds import frame
from cds.methods import zero_width
from dashboard import puzzles
from dashboard.trace import Trace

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


# These stay clean: code, links, labels, buttons, headings and everything that can be closed.
_SKIP = re.compile(
    r"<(script|style|template|svg|a|b|code|button|label|pre|details|figure|table|h[1-6]|nav|form"
    r"|dialog)\b.*?</\1>|<[^>]*>|&#?\w+;",
    re.S,
)
_WORD_END = re.compile(r"(?<=[A-Za-z])(?![\w'’-])")
MOST_PER_WORD = 6


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def icons(template: str, more: Iterable[str] = ()) -> str:
    """One hidden SVG with every icon that the template or a method uses."""
    names = set(re.findall(r'#i-([a-z0-9-]+)"', template))
    names |= set(re.findall(r'\bic\("([a-z0-9-]+)"\)', template))
    symbols = []
    for name in sorted(names.union(more)):
        path = HERE / f"icons/{name}.svg"
        if not path.exists():
            raise SystemExit(f"the icon {name} is not in dashboard/icons")
        drawing = re.search(r"<svg[^>]*>(.*)</svg>", read(path), re.S)
        assert drawing
        body = " ".join(drawing[1].split())
        symbols.append(f'<symbol id="i-{name}" viewBox="0 0 24 24">{body}</symbol>')
    return f'<svg hidden aria-hidden="true">{"".join(symbols)}</svg>'


def fill(template: str, parts: dict[str, str]) -> str:
    """The template with its values. Every key needs a value, and every value needs a key."""
    keys = set(re.findall(r"__[A-Z]+(?:_[A-Z]+)*__", template))
    if odd := sorted(keys ^ parts.keys()):
        raise SystemExit(f"the template and the values do not agree on {', '.join(odd)}")
    for key, value in parts.items():
        template = template.replace(key, value)
    return template


def word_ends(page: str) -> list[int]:
    """Places after the words of the fixed prose, in the order of the page."""
    places, prose, at = [], False, page.index("<body>")
    while tag := _SKIP.search(page, at):
        if prose:
            places += [m.start() for m in _WORD_END.finditer(page, at, tag.start())]
        # A paragraph with an id, a role or "hidden" is filled or opened by the script.
        if re.match(r"<(p|li)\b", tag[0]):
            prose = not re.search(r"\s(id|role|hidden)\b", tag[0])
        elif tag[0] in ("</p>", "</li>"):
            prose = False
        at = tag.end()
    return places


def hide(page: str, data: bytes) -> str:
    """Add the invisible characters. The viewer and the gallery show the method zero_width with
    characters of its own, so no unit crosses them."""
    units = [
        zero_width.MARK
        + "".join(zero_width.SELECTORS[b] for b in unit.to_bytes(zero_width.LENGTH, "big"))
        for unit in zero_width.CODE.encode(data)
    ]
    size = len(units[0])
    top, bottom = page.index('<div id="viewer">'), page.index('<section id="puzzles">')
    ends = word_ends(page)
    parts = [[e for e in ends if e < top], [e for e in ends if e > bottom]]
    for each in range(1, MOST_PER_WORD + 1):
        room = [len(part) * each // size for part in parts]
        if sum(room) >= len(units):
            break
    else:
        raise SystemExit(f"the page has too few words for {len(units)} units: {len(ends)}")
    added = {}
    for part, text in zip(
        parts, ("".join(units[: room[0]]), "".join(units[room[0] :])), strict=True
    ):
        for i, place in enumerate(part):
            added[place] = text[i * each : (i + 1) * each]
    out, last = [], 0
    for place, text in sorted(added.items()):
        out += [page[last:place], text]
        last = place
    return "".join(out) + page[last:]


def script_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c")


def build(results_path: Path) -> str:
    results = json.loads(read(results_path))
    examples = json.loads(read(ROOT / "out/examples.json"))
    texts = json.loads(read(HERE / "methods.json"))
    methods = [
        m
        | texts[m["name"]]
        | {key: examples[m["name"]][key] for key in ("bytes", "text_bytes", "files")}
        for m in results["methods"]
    ]
    data = results | {
        "methods": methods,
        "test_labels": TEST_LABELS,
        "blind": json.loads(read(HERE / "blind_check.json")),
        "award": json.loads(read(ROOT / "awards.json"))["most_creative"],
    }
    template = read(HERE / "template.html")
    lyrics = (ROOT / "samples/jingle_bells.txt").read_bytes()
    traces: dict[str, Trace] = json.loads(read(ROOT / "out/traces.json"))
    made = {name: make(puzzles.WORDS[name]) for name, make in puzzles.MAKERS.items()}
    traces |= {f"puzzle-{name}": trace for name, (_, trace) in made.items()}
    scramble = frame._scramble(bytes(frame.HEADER + len(lyrics)))
    font = base64.b64encode((HERE / "font.woff2").read_bytes()).decode()
    parts = {
        "__FONT__": f"data:font/woff2;base64,{font}",
        "__LYRICS__": html.escape(lyrics.decode()),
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
        "__DATA__": script_json(data),
        "__TRACES__": script_json(traces),
        "__KEY__": base64.b64encode(scramble).decode(),
        "__READER__": read(HERE / "reader.js"),
        "__ICONS__": icons(template, (t["icon"] for t in texts.values())),
        "__PIECES__": read(HERE / "pieces.svg"),
        "__ICON_LICENSE__": html.escape(read(HERE / "icons/LICENSE")),
        "__TABLE_DNA__": puzzles.dna_table(),
        "__TABLE_MORSE__": puzzles.morse_table(),
    } | {f"__PUZZLE_{name.upper()}__": shown for name, (shown, _) in made.items()}
    return hide(fill(template, parts), lyrics)


if __name__ == "__main__":
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results/results.json"
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / "index.html"
    target.write_text(build(source), encoding="utf-8")
    print(f"{target}: {target.stat().st_size:,} bytes")
