"""Typography: an ordinary page of prose in which every word is set very slightly differently.

A word holds 12 bits: its tag sets letter spacing and stroke weight, the first letter of the
attribute c sets the ink shade, the second sets size and height on the line. A paragraph of
32 words is one numbered unit. Plain text copy removes all of it, so that test fails.
"""

import random
import re
from pathlib import Path

from cds.ecc import UnitCode

WORDS = 32
CODE = UnitCode(12 * WORDS, parity=0.06)
TAGS = "cdfghjklmnrtvwxy"  # no meaning in HTML, so they only look as the style sheet says
MARKS = "abcdefghijklmnop"
WORD = re.compile(rf"<([{TAGS}])c=([{MARKS}])([{MARKS}])>")

# Four sentences of eight words.
SENTENCES = [
    "In the {time}, our {person} walked {to} town.",
    "Our {person} says that {thing} can {verb} {adverb}.",
    "Most people in {town} {like} a {adj} {thing}.",
    "The {adj} {thing} near the {place} was {adj2}.",
    "A {person} from {town} brought {some} {adj} {things}.",
    "Nobody at the {place} would {mind} the {thing}.",
    "Later that {time}, we all {talked} about {things}.",
    "It is {easy} to forget such {adj} {things}.",
]
SLOTS = {
    name: words.split()
    for name, words in {
        "time": "morning evening afternoon spring summer autumn winter week",
        "person": "baker teacher gardener neighbour librarian carpenter doctor farmer painter",
        "to": "to past toward around behind",
        "place": "market harbour library station orchard bridge square mill school",
        "thing": "bread garden letter clock ferry kettle ladder lantern bicycle fence",
        "things": "apples letters baskets chairs candles maps boots jars books",
        "verb": "wait improve change settle matter help",
        "adverb": "slowly quietly gently overnight somehow twice",
        "town": "Ashford Millbrook Eastwick Harlow Fenby Oakridge",
        "like": "enjoy prefer want notice keep",
        "adj": "old small quiet wooden blue simple heavy bright useful",
        "adj2": "open busy closed empty warm damp",
        "some": "some several three two four",
        "mind": "mind notice hear miss fix",
        "talked": "talked argued laughed wondered read",
        "easy": "easy strange common tempting",
    }.items()
}


def _style() -> str:
    rules = ["body{max-width:36em;margin:3em auto;padding:0 1em;font:18px/1.6 georgia,serif}"]
    rules += [f"{','.join(TAGS)}{{position:relative}}"]
    for n, (tag, mark) in enumerate(zip(TAGS, MARKS, strict=True)):
        a, b = divmod(n, 4)
        rules.append(
            f"{tag}{{letter-spacing:{a * 0.006:.3f}em;-webkit-text-stroke:{b * 0.05:.2f}px}}"
        )
        rules.append(f"[c^={mark}]{{color:rgb({24 + n},{24 + n},{28 + n})}}")
        rules.append(f"[c$={mark}]{{font-size:{98.5 + a}%;top:{(b - 1.5) * 0.2:.1f}px}}")
    return "\n".join(rules)


def _prose(seed: int) -> list[str]:
    rng = random.Random(seed)
    text = " ".join(
        re.sub(r"\{(\w+)\}", lambda m: rng.choice(SLOTS[m[1]]), s) for s in rng.sample(SENTENCES, 4)
    )
    return text.split()


def encode(data: bytes, out: Path) -> None:
    paragraphs = []
    for i, unit in enumerate(CODE.encode(data)):
        spans = []
        for n, word in enumerate(_prose(i)):
            v = unit >> 12 * n & 0xFFF
            tag = TAGS[v >> 8]
            spans.append(f"<{tag} c={MARKS[v >> 4 & 15]}{MARKS[v & 15]}>{word}</{tag}>")
        paragraphs.append("<p>" + " ".join(spans) + "\n")
    out.write_text(
        '<!doctype html>\n<meta charset="utf-8">\n<title>Notes from a small town</title>\n'
        f"<style>\n{_style()}\n</style>\n<h1>Notes from a small town</h1>\n" + "".join(paragraphs)
    )


def decode(src: Path) -> bytes:
    # Re-wrapping can break a tag anywhere, so all white space goes first.
    text = "".join(src.read_text(errors="replace").lower().split())
    units = []
    for paragraph in text.split("<p>"):
        words = WORD.findall(paragraph)
        if len(words) == WORDS:
            values = (
                TAGS.index(t) << 8 | MARKS.index(a) << 4 | MARKS.index(b) for t, a, b in words
            )
            units.append(sum(v << 12 * n for n, v in enumerate(values)))
    return CODE.decode(units)
