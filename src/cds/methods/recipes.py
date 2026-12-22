"""Recipe book: the data is the choice and order of ingredients, amounts, times and wording.

Each recipe holds one ECC unit. A recipe is written by a script that asks for one choice at a
time; the same script reads it back, ignoring whitespace and case. source_code uses it too.
"""

import hashlib
import re
from collections.abc import Callable, Collection, Sequence
from functools import cache
from pathlib import Path

from cds.ecc import UnitCode


class Mismatch(Exception):
    """The text does not follow the script here."""


def _squash(text: str) -> str:
    return "".join(text.split()).lower()


@cache
def _table(options: tuple[str, ...]) -> tuple[dict[str, int], list[int]]:
    keys = {_squash(o): i for i, o in enumerate(options)}
    return keys, sorted({len(k) for k in keys}, reverse=True)


class Writer:
    """Turn an integer into choices: every pick uses up one mixed-radix digit."""

    def __init__(self, value: int) -> None:
        self.value, self.scale, self.parts = value, 1, list[str]()

    def say(self, text: str) -> None:
        self.parts.append(text)

    def pick(self, options: tuple[str, ...], skip: Collection[str] = ()) -> str:
        left = [o for o in options if o not in skip] if skip else options
        self.value, digit = divmod(self.value, len(left))
        self.scale *= len(left)
        self.say(left[digit])
        return left[digit]


class Reader(Writer):
    """Run the same script over squashed text and rebuild the integer."""

    def __init__(self, text: str) -> None:
        super().__init__(0)
        self.text, self.at = _squash(text), 0

    def say(self, text: str) -> None:
        key = _squash(text)
        if not self.text.startswith(key, self.at):
            raise Mismatch
        self.at += len(key)

    def pick(self, options: tuple[str, ...], skip: Collection[str] = ()) -> str:
        keys, lengths = _table(options)
        for length in lengths:
            index = keys.get(self.text[self.at : self.at + length])
            if index is None or options[index] in skip:
                continue
            digit = index - sum(options.index(s) < index for s in skip)
            self.value += digit * self.scale
            self.scale *= len(options) - len(skip)
            self.at += length
            return options[index]
        raise Mismatch


Script = Callable[[Writer], str]  # returns the text that goes before the first marker


def write_units(data: bytes, code: UnitCode, script: Script) -> list[tuple[str, str]]:
    """One (heading, body) pair per unit."""
    return [_write(unit, code.bits, script) for unit in code.encode(data)]


def _write(unit: int, bits: int, script: Script) -> tuple[str, str]:
    page = Writer(unit)
    script(page)
    assert page.scale >= 1 << bits, "script holds too few bits"
    for attempt in range(1000):
        # Fill the spare capacity with noise, so that the last choices vary too. The whole
        # value must be used up, or the low bits would not survive.
        noise = hashlib.shake_256(f"{unit}/{attempt}".encode()).digest(64)
        spare = int.from_bytes(noise, "big") % (page.scale >> bits)
        page = Writer(unit + (spare << bits))
        heading = script(page)
        if not page.value:
            return heading, "".join(page.parts)
    raise AssertionError("no filling found")


def read_units(chunks: Sequence[str], code: UnitCode, script: Script) -> bytes:
    """Parse each chunk on its own; a damaged one is skipped."""
    units = []
    for chunk in chunks:
        page = Reader(chunk)
        try:
            script(page)
        except Mismatch:
            continue
        units.append(page.value & ((1 << code.bits) - 1))
    return code.decode(units)


# ------------------------------------------------------------------------ the recipes

CODE = UnitCode(198, parity=0.04, index_bits=14)


def _words(text: str) -> tuple[str, ...]:
    return tuple(w.strip() for w in text.split(","))


def _numbers(lo: int, step: int, count: int = 32) -> tuple[str, ...]:
    return tuple(str(lo + step * i) for i in range(count))


def _spoons(lo: int) -> tuple[str, ...]:
    """Eight amounts in quarter or half spoons: 1/4, 1/2, ... as ASCII text."""
    quarters = [lo * (i + 1) for i in range(8)]
    fraction = {0: "", 1: "1/4", 2: "1/2", 3: "3/4"}
    return tuple(f"{q // 4 or ''} {fraction[q % 4]}".strip() for q in quarters)


VEG = _words(
    "onions, carrots, leeks, celery, red peppers, yellow peppers, courgettes, aubergine, "
    "mushrooms, spinach, kale, potatoes, sweet potatoes, parsnips, butternut squash, pumpkin, "
    "green beans, peas, broccoli, cauliflower, cherry tomatoes, fennel, shallots, sweetcorn, "
    "cabbage, chard, turnips, swede, spring greens, runner beans, asparagus, beetroot, "
    "green peppers, red onions, spring onions, baby corn, mangetout, sugar snap peas, pak choi, "
    "savoy cabbage, red cabbage, white cabbage, brussels sprouts, broad beans, edamame beans, "
    "okra, radishes, celeriac, kohlrabi, watercress, rocket, plum tomatoes, baby spinach, "
    "new potatoes, chestnut mushrooms, shiitake mushrooms, oyster mushrooms, "
    "bean sprouts, water chestnuts, bamboo shoots, artichoke hearts, roasted peppers, "
    "purple sprouting broccoli, romanesco"
)
assert len(VEG) == 64
SPICES = _words(
    "ground cumin, ground coriander, smoked paprika, sweet paprika, turmeric, garam masala, "
    "mild curry powder, mild chilli powder, ground ginger, cinnamon, ground allspice, "
    "black pepper, fennel seeds, cumin seeds, coriander seeds, nigella seeds, sesame seeds, "
    "ground fenugreek, paprika, sumac, ground cardamom, garlic granules, onion powder, "
    "dried mint, dried parsley, dried coriander, mixed spice, ras el hanout, baharat, "
    "tandoori masala, Chinese five spice, za'atar"
)
HERBS = _words(
    "dried thyme, dried oregano, dried basil, dried rosemary, dried sage, dried marjoram, "
    "black pepper, smoked paprika, mild chilli powder, fennel seeds, dried mint, dried dill, "
    "celery salt, garlic granules, onion powder, sweet paprika, dried parsley, dried tarragon, "
    "dried chives, mixed herbs, Italian seasoning, herbes de Provence, ground cumin, "
    "ground coriander, turmeric, paprika, sumac, caraway seeds, celery seeds, dill seeds, "
    "sesame seeds, mustard powder"
)
assert len(SPICES) == len(HERBS) == 32
FATS = _words(
    "olive oil, sunflower oil, rapeseed oil, vegetable oil, butter, ghee, groundnut oil, corn oil"
)
PANS = _words(
    "large pan, deep frying pan, heavy casserole, wide saucepan, cast-iron pot, big skillet, "
    "stock pot, lidded pan, large wok, saute pan, Dutch oven, big saucepan, shallow casserole, "
    "large frying pan, heavy pot, non-stick pan"
)
HEATS = _words("a low, a gentle, a medium, a medium-high")
ADD = _words(
    "Add, Tip in, Stir in, Toss in, Throw in, Mix in, Scatter in, Pile in, Spoon in, Drop in, "
    "Put in, Turn in, Fold in, Now add, Then add, Next add"
)
UNTIL = _words(
    "softened, lightly golden, glossy, just tender, fragrant, starting to colour, "
    "well coated, slightly wilted, beginning to soften, warmed through, golden at the edges, "
    "tender-crisp, shiny, hot and sizzling, lightly browned, a little softer"
)

Style = tuple[str, tuple[str, ...], tuple[str, ...], tuple[str, ...], tuple[str, ...], bool]


def _style(dish: str, protein: str, liquid: str, finish: str, sides: str, herbs: bool) -> Style:
    return dish, _words(protein), _words(liquid), _words(finish), _words(sides), herbs


STYLES = {
    s[0]: s
    for s in (
        _style(
            "Curry",
            "chicken thighs, lamb shoulder, chickpeas, red lentils, paneer, firm tofu, beef "
            "shin, pork shoulder, chicken breast, beef mince, king prawns, cod loin, butter "
            "beans, black beans, turkey breast, green lentils",
            "coconut milk, vegetable stock, chicken stock, passata, chopped tomatoes, tomato "
            "juice, light coconut milk, water, beef stock, fish stock, light stock, tinned "
            "tomatoes, apple juice, coconut water, whole milk, miso broth",
            "natural yoghurt, fresh coriander, lime juice, mango chutney, double cream, "
            "toasted cashews, lemon juice, fresh mint, crispy onions, toasted coconut, mint "
            "sauce, single cream, creme fraiche, toasted almonds, pomegranate seeds, fresh "
            "parsley",
            "basmati rice, warm naan, brown rice, chapatis, jasmine rice, flatbreads, pilau "
            "rice, roti, couscous, quinoa, boiled potatoes, bulgur wheat, egg noodles, sticky"
            " rice, warm pitta, cauliflower rice",
            False,
        ),
        _style(
            "Stew",
            "beef shin, lamb neck, pork shoulder, chicken thighs, butter beans, venison, pork"
            " sausages, green lentils, beef brisket, turkey thighs, chickpeas, black beans, "
            "lamb shoulder, gammon, rabbit, white beans",
            "beef stock, chicken stock, vegetable stock, dry cider, red wine, passata, brown "
            "ale, chopped tomatoes, dark ale, ham stock, lamb stock, white wine, apple juice,"
            " tomato juice, light stock, water",
            "fresh parsley, wholegrain mustard, lemon zest, sour cream, fresh chives, "
            "redcurrant jelly, cider vinegar, grated horseradish, worcestershire sauce, "
            "balsamic vinegar, english mustard, fresh thyme, creme fraiche, lemon juice, "
            "fresh dill, tomato relish",
            "mashed potato, crusty bread, dumplings, soft polenta, buttered noodles, pearl "
            "barley, baked potatoes, warm rolls, boiled potatoes, buttered greens, brown "
            "rice, couscous, herby scones, garlic bread, roast potatoes, egg noodles",
            True,
        ),
        _style(
            "Soup",
            "white beans, red lentils, chicken breast, smoked bacon, chickpeas, split peas, "
            "cooked ham, pearl barley, butter beans, black beans, turkey breast, pork loin, "
            "green lentils, smoked haddock, king prawns, firm tofu",
            "vegetable stock, chicken stock, ham stock, passata, whole milk, tomato juice, "
            "water, light stock, beef stock, fish stock, coconut milk, apple juice, miso "
            "broth, semi-skimmed milk, oat milk, light coconut milk",
            "single cream, fresh parsley, green pesto, creme fraiche, lemon juice, grated "
            "parmesan, fresh chives, toasted seeds, natural yoghurt, basil oil, fresh dill, "
            "grated cheddar, sour cream, fresh coriander, crumbled feta, pumpkin seeds",
            "crusty bread, cheese toasties, garlic bread, oatcakes, warm rolls, buttered "
            "toast, soda bread, croutons, sesame bagels, warm pitta, cheese scones, rye "
            "bread, grissini, focaccia, flatbreads, oat biscuits",
            True,
        ),
        _style(
            "Stir-Fry",
            "chicken breast, beef strips, pork loin, king prawns, firm tofu, duck breast, "
            "tempeh, salmon pieces, chicken thighs, lamb strips, cod loin, seitan, turkey "
            "breast, squid, chickpeas, mussels",
            "vegetable stock, chicken stock, orange juice, pineapple juice, coconut milk, "
            "apple juice, miso broth, water, fish stock, beef stock, mango juice, coconut "
            "water, rice wine, light stock, tomato juice, light coconut milk",
            "soy sauce, sesame oil, lime juice, oyster sauce, toasted sesame seeds, sweet "
            "chilli sauce, rice vinegar, roasted peanuts, fresh coriander, fresh basil, "
            "toasted cashews, black bean sauce, hoisin sauce, teriyaki sauce, fish sauce, "
            "chilli oil",
            "egg noodles, jasmine rice, rice noodles, sticky rice, udon noodles, brown rice, "
            "soba noodles, fried rice, ramen noodles, basmati rice, vermicelli, coconut rice,"
            " wholewheat noodles, quinoa, glass noodles, steamed buns",
            False,
        ),
        _style(
            "Pasta",
            "beef mince, pork sausages, smoked bacon, tinned tuna, green lentils, chicken "
            "breast, turkey mince, white beans, lamb mince, pork mince, king prawns, black "
            "beans, chickpeas, salmon pieces, firm tofu, chicken thighs",
            "passata, chopped tomatoes, vegetable stock, chicken stock, red wine, white wine,"
            " whole milk, tomato juice, beef stock, fish stock, light stock, single cream, "
            "water, apple juice, cherry tomatoes in juice, oat milk",
            "grated parmesan, fresh basil, mascarpone, black olives, capers, ricotta, green "
            "pesto, pecorino, creme fraiche, fresh parsley, toasted pine nuts, soft goat's "
            "cheese, lemon juice, sun-dried tomatoes, crumbled feta, fresh oregano",
            "spaghetti, penne, rigatoni, tagliatelle, fusilli, linguine, conchiglie, "
            "pappardelle, orzo, macaroni, farfalle, orecchiette, bucatini, gnocchi, pasta "
            "shells, wholewheat spaghetti",
            True,
        ),
        _style(
            "Traybake",
            "chicken thighs, pork sausages, salmon fillets, halloumi, chickpeas, cod loin, "
            "lamb chops, firm tofu, turkey breast, pork loin, butter beans, king prawns, "
            "chicken breast, seitan, duck legs, sea bass",
            "vegetable stock, chicken stock, white wine, dry cider, orange juice, apple "
            "juice, passata, water, beef stock, fish stock, coconut milk, light stock, tomato"
            " juice, red wine, pineapple juice, chopped tomatoes",
            "lemon juice, fresh parsley, crumbled feta, balsamic vinegar, fresh basil, "
            "toasted pine nuts, green pesto, garlic mayonnaise, natural yoghurt, fresh mint, "
            "grated parmesan, sour cream, toasted almonds, tahini, lime juice, fresh "
            "coriander",
            "couscous, a green salad, crusty bread, buttered new potatoes, quinoa, "
            "flatbreads, brown rice, bulgur wheat, basmati rice, pearl barley, mashed potato,"
            " soft polenta, warm pitta, herby couscous, egg noodles, roast potatoes",
            True,
        ),
    )
}
# Shortest cooking time of each dish; "ready in" adds preparation to it.
MINUTES = {"Curry": 40, "Stew": 90, "Soup": 25, "Stir-Fry": 8, "Pasta": 25, "Traybake": 30}
VEG_COUNT, SPICE_COUNT = 7, 6


def _recipe(io: Writer) -> str:
    io.say("Serves ")
    io.pick(_numbers(4, 1, 4))
    io.say(". ")
    dish, proteins, liquids, finishes, sides, herbs = STYLES[io.pick(tuple(STYLES))]
    io.say(", ready in ")
    stew = dish == "Stew"  # long cooks are written in five-minute steps
    io.pick(_numbers(135, 5, 8) if stew else _numbers(MINUTES[dish] + 30, 1, 16))
    io.say(" minutes.\n\n")

    def line(amounts: tuple[str, ...], unit: str, names: tuple[str, ...], used: list[str]) -> str:
        io.pick(amounts)
        io.say(unit)
        name = io.pick(names, used)
        used.append(name)
        io.say("\n")
        return name

    used: list[str] = []
    main = line(_numbers(300, 10), " g ", proteins, [])
    veg = [line(_numbers(100, 5), " g ", VEG, used) for _ in range(VEG_COUNT)]
    spices: list[str] = []
    for _ in range(SPICE_COUNT):
        line(_spoons(1), " tsp ", HERBS if herbs else SPICES, spices)
    line(_spoons(2), " tbsp ", FATS, [])
    liquid_from = 600 if dish == "Soup" else 200
    line(_numbers(liquid_from, 10), " ml ", liquids, [])
    finish = line(_spoons(1), " tbsp ", finishes, [])

    io.say("\nHeat the fat in a ")
    io.pick(PANS)
    io.say(" over ")
    io.pick(HEATS)
    io.say(" heat. ")
    io.pick(ADD)
    io.say(f" the {veg[0]} and cook for ")
    io.pick(_numbers(4, 1, 8))
    io.say(" minutes until ")
    io.pick(UNTIL)
    io.say(". ")
    io.pick(ADD)
    io.say(" the seasonings and stir for ")
    io.pick(_numbers(30, 10, 8))
    io.say(" seconds, then the rest and the liquid. ")
    if dish == "Traybake":
        io.say("Tip into a tin and roast at ")
        io.pick(_numbers(180, 5, 8))
        io.say(" C for ")
    elif dish == "Stir-Fry":
        io.pick(_words("Toss, Stir-fry, Keep turning, Flash-fry"))
        io.say(" over high heat for ")
    else:
        io.pick(_words("Cover and simmer, Simmer gently, Bubble softly, Leave to cook"))
        io.say(" for ")
    if stew:
        io.pick(_numbers(MINUTES[dish], 5, 8))
    else:
        io.pick(_numbers(MINUTES[dish], 1, 8 if dish == "Stir-Fry" else 16))
    io.say(" minutes. ")
    io.pick(_words("Finish with, Top with, Stir through, Add"))
    io.say(f" the {finish} and ")
    io.pick(_words("serve with, serve alongside, dish up with, pair with"))
    io.say(" ")
    io.pick(sides)
    io.say(".")

    first, second = (w.title() for w in (main, veg[0]))
    return f"{first} and {second} {dish}"


def encode(data: bytes, out: Path) -> None:
    pages = write_units(data, CODE, _recipe)
    out.write_text("\n\n\n".join(f"{title}\n\n{body}" for title, body in pages) + "\n")


def decode(src: Path) -> bytes:
    text = src.read_text().lower()
    starts = [m.start() for m in re.finditer(r"(?<!\S)serves(?!\S)", text)]
    chunks = [text[a:b] for a, b in zip(starts, [*starts[1:], len(text)], strict=True)]
    return read_units(chunks, CODE, _recipe)
