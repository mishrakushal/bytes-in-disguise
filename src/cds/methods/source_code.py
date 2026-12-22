"""Source code: the data is in names, table entries, constants and the order of equal lines.

One function holds one ECC unit. It is read back from the text after each "def", ignoring
whitespace and case, so broken indentation does not matter.
"""

import re
from pathlib import Path

from cds.ecc import UnitCode
from cds.methods.recipes import Writer, read_units, write_units

CODE = UnitCode(198, parity=0.04, index_bits=14)
ROWS = 8

# Table keys: 256 plain words.
KEYS = tuple(
    """
acorn alder almond amber anchor apple apricot arrow ash aspen aster atlas autumn badger bamboo
barley basil beacon beech beetle berry birch bison blossom bramble brass breeze brick bridge
bronze brook bucket butter button cabin cactus camel candle canoe canyon carbon cargo carrot
castle cedar cellar chalk cherry chestnut cinder circle citrus clay cliff clover cobalt cocoa
comet copper coral cotton cougar cove crane crater creek cricket crimson crocus crown crystal
cypress daisy dawn delta desert dingo dolphin dune eagle ebony echo elder elm ember emerald
falcon feather fennel fern ferry field fig finch fir flint flower forest fossil fox frost garden
garnet gecko geyser ginger glacier glade goose granite grape grass grove gull harbor harvest
hawk hazel heather hedge heron hickory hill holly honey horizon iris iron island ivory ivy jade
jasmine jasper jetty juniper kelp kestrel kettle kiln lagoon lake lantern larch lark laurel lava
leaf lemon lichen lilac lily lime linen lion lizard lotus lumber lunar lynx magnet magpie mango
maple marble marsh meadow melon mesa meteor mill mint mist moss moth mountain mulberry myrtle
nectar nettle nickel north nutmeg oak oasis oat ocean olive onyx opal orange orchard orchid
osprey otter owl oyster paddle palm panda pansy papaya parsley peach peak pear pearl pebble
pecan pepper petal pewter pigeon pine pixel plaza plum pond poplar poppy prairie prism quail
quartz quay quill quince rabbit raft rain raven reef reed ridge river robin rock rose rowan ruby
rudder saddle saffron sage sail salmon sand sapphire satin seal sedge shale shell shore silk
silver
""".split()
)
assert len(KEYS) == len(set(KEYS)) == 256

ADJECTIVES = tuple(
    """
active annual basic central closed current daily direct double early extra final first fixed
fresh full gross hourly idle initial inner known large last late linked live local main manual
minor mixed monthly net new next old open outer paid past pending prior quick raw recent remote
rush safe saved shared short signed simple single small soft solid sorted stable total valid
weekly yearly
""".split()
)
NOUNS = tuple(
    """
accounts assets badges batches bills blocks boxes bundles cards carts cases charges claims
clients codes coupons crates credits deals debits devices drafts entries events fares fees files
frames goods grants groups guests hosts invoices items jobs keys labels leads lines loans lots
meters notes offers orders pages parcels parts plans points posts quotes rates records refunds
rentals reports routes sales seats shifts tickets units
""".split()
)
assert len(ADJECTIVES) == len(NOUNS) == 64

TABLES = ("weights", "limits", "prices", "scores", "quotas", "stocks", "costs", "levels")
NUMBERS = tuple(map(str, range(1, 1025)))
SEQUENCE = ("items", "names", "keys", "entries", "labels", "tags", "codes", "values")

# verb -> (summary, keyword parameters, start lines in any order, rest of the body)
# {t} table, {s} sequence; "a|b" in [[ ]] are two ways to write the same thing.
KINDS = {
    "total": (
        "Add up the capped value of every entry.",
        ("cap", "default", "scale"),
        ("total = 0", "seen = 0"),
        """for key in {s}:
        [[value = {t}.get(key, default)|value = {t}[key] if key in {t} else default]]
        [[total += min(value, cap)|total = total + min(value, cap)]]
        [[seen += 1|seen = seen + 1]]
    return [[total * scale|scale * total]] if seen else 0""",
    ),
    "select": (
        "Keep the entries that reach the floor.",
        ("floor", "limit", "default"),
        ("kept = []", "skipped = 0"),
        """for key in {s}:
        if [[{t}.get(key, default) >= floor|floor <= {t}.get(key, default)]]:
            [[kept.append(key)|kept += [key] ]]
        else:
            [[skipped += 1|skipped = skipped + 1]]
    return kept[:limit], skipped""",
    ),
    "rank": (
        "Order the entries from high to low.",
        ("default", "limit", "offset"),
        ("unique = set({s})", "size = len({t})"),
        """order = sorted(unique)
    ranked = sorted(order, key=lambda k: [[{t}.get(k, default)|{t}[k] if k in {t} else default]])
    return ranked[::-1][offset:[[offset + limit|limit + offset]]], size""",
    ),
    "scale": (
        "Multiply each value and clamp the result.",
        ("factor", "cap", "default"),
        ("result = {{}}", "clipped = []"),
        """for key in {s}:
        value = [[{t}.get(key, default) * factor|factor * {t}.get(key, default)]]
        if [[value > cap|cap < value]]:
            [[clipped.append(key)|clipped += [key] ]]
        result[key] = [[min(value, cap)|min(cap, value)]]
    return result, clipped""",
    ),
    "split": (
        "Split the entries around a threshold.",
        ("threshold", "default", "margin"),
        ("low = []", "high = []"),
        """for key in {s}:
        value = [[{t}.get(key, default)|{t}[key] if key in {t} else default]]
        if [[value < threshold - margin|value + margin < threshold]]:
            [[low.append(key)|low += [key] ]]
        else:
            [[high.append(key)|high += [key] ]]
    return low, high""",
    ),
    "find": (
        "Return the first entry over the target.",
        ("target", "step", "default"),
        ("running = 0", "visited = []"),
        """for key in {s}:
        [[running += {t}.get(key, default)|running = running + {t}.get(key, default)]]
        [[visited.append(key)|visited += [key] ]]
        if [[running > target * step|target * step < running]]:
            return key, visited
    return None, visited""",
    ),
    "count": (
        "Count the entries in each size band.",
        ("width", "default", "bands"),
        ("counts = {{}}", "biggest = 0"),
        """for key in {s}:
        band = min([[{t}.get(key, default) // width|int({t}.get(key, default) / width)]], bands)
        counts[band] = [[counts.get(band, 0) + 1|1 + counts.get(band, 0)]]
        biggest = [[max(biggest, band)|max(band, biggest)]]
    return counts, biggest""",
    ),
    "charge": (
        "Sum the fees, with a discount for large orders.",
        ("base", "minimum", "discount"),
        ("amount = 0", "count = len({s})"),
        """for key in {s}:
        [[amount += {t}.get(key, base)|amount = amount + {t}.get(key, base)]]
    if [[count >= minimum|minimum <= count]]:
        [[amount -= discount|amount = amount - discount]]
    return [[max(amount, 0)|max(0, amount)]]""",
    ),
}
CHOICE = re.compile(r"\[\[(.*?)\|(.*?) ?\]\]")


def _body(io: Writer, text: str) -> None:
    """Write fixed lines, choosing between the two forms of each [[a|b]]."""
    parts = CHOICE.split(text)
    for i in range(0, len(parts) - 1, 3):
        io.say(parts[i])
        io.pick((parts[i + 1], parts[i + 2]))
    io.say(parts[-1])


def _function(io: Writer) -> str:
    io.say("def ")
    summary, params, starts, rest = KINDS[io.pick(tuple(KINDS))]
    io.say("_")
    io.pick(ADJECTIVES)
    io.say("_")
    io.pick(NOUNS)
    io.say("(")
    sequence = io.pick(SEQUENCE)
    used: list[str] = []
    for _ in params:
        io.say(", ")
        used.append(io.pick(params, used))
        io.say("=")
        io.pick(NUMBERS)
    io.say(f'):\n    """{summary}"""\n    ')
    table = io.pick(TABLES)
    io.say(" = {\n")
    keys: list[str] = []
    for _ in range(ROWS):
        io.say('        "')
        keys.append(io.pick(KEYS, keys))
        io.say('": ')
        io.pick(NUMBERS)
        io.say(",\n")
    io.say("    }\n")
    lines = [s.format(t=table, s=sequence) for s in starts]
    first: list[str] = []
    for _ in lines:
        io.say("    ")
        first.append(io.pick(tuple(lines), first))
        io.say("\n")
    io.say("    ")
    _body(io, rest.format(t=table, s=sequence))
    return ""


HEADER = '"""Small helpers for working with lookup tables."""\n'


def encode(data: bytes, out: Path) -> None:
    pages = write_units(data, CODE, _function)
    out.write_text(HEADER + "".join(f"\n\n{body}\n" for _, body in pages))


def decode(src: Path) -> bytes:
    text = src.read_text().lower()
    starts = [m.start() for m in re.finditer(r"(?<!\S)def(?!\S)", text)]
    chunks = [text[a:b] for a, b in zip(starts, [*starts[1:], len(text)], strict=True)]
    return read_units(chunks, CODE, _function)
