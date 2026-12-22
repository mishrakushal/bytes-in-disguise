"""Unit: one star, a <circle> element. Symbol: the star (no change_symbol test here).

Parser: xml.etree.ElementTree. Rounding step: every number (cx, cy, r, width, height, viewBox)
loses its last printed decimal, and an integer goes to a multiple of 10. Colours are codes.
"""

import xml.etree.ElementTree as ET
from decimal import Decimal
from pathlib import Path

NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)
CIRCLE = f"{{{NS}}}circle"
NUMBERS = ("cx", "cy", "r", "width", "height", "viewBox")


def _root(src: Path) -> ET.Element:
    return ET.fromstring(src.read_bytes())


def _write(root: ET.Element, dst: Path) -> None:
    dst.write_bytes(ET.tostring(root, encoding="utf-8"))


def split(src: Path) -> list[ET.Element]:
    return _root(src).findall(CIRCLE)


def join(units: list[ET.Element], dst: Path, src: Path) -> None:
    root = _root(src)
    for star in root.findall(CIRCLE):
        root.remove(star)
    root.extend(units)
    _write(root, dst)


def resave(src: Path, dst: Path) -> None:
    root = _root(src)
    for element in root.iter():
        attrib = dict(reversed(list(element.attrib.items())))
        for key in ("cx", "cy", "r"):
            if key in attrib:
                attrib[key] = f"{Decimal(attrib[key]):.5f}"
        if element.tag == CIRCLE:
            attrib["fill"] = "rgb({}, {}, {})".format(*bytes.fromhex(attrib["fill"][1:]))
        element.attrib.clear()
        element.attrib.update(attrib)
    ET.indent(root, space="    ")
    dst.write_bytes(ET.tostring(root, encoding="utf-8", xml_declaration=True))


def _round(number: str) -> str:
    value = Decimal(number)
    places = -int(value.as_tuple().exponent)
    if places > 0:
        return f"{value:.{places - 1}f}"
    return str(int(round(value, -1)))


def round_numbers(src: Path, dst: Path) -> None:
    root = _root(src)
    for element in root.iter():
        for key in NUMBERS:
            if key in element.attrib:
                element.set(key, " ".join(map(_round, element.attrib[key].split())))
    _write(root, dst)


def strip_names(src: Path, dst: Path) -> None:
    root = _root(src)
    for element in list(root):
        if element.tag in (f"{{{NS}}}title", f"{{{NS}}}desc"):
            root.remove(element)
    for element in root.iter():
        for key in ("id", "class"):
            element.attrib.pop(key, None)
    _write(root, dst)  # ElementTree drops comments while parsing
