"""Unit: one trackpoint. Parser: xml.dom.minidom (the method reads with ElementTree).

resave: indented again, a "g:" namespace prefix, lon before lat, every decimal rewritten through a
float with 17 digits, times as +00:00. round_numbers: every decimal loses its last printed digit
(half up), integers go to a multiple of 10, times go to a multiple of 10 seconds. strip_names:
name, desc and cmt texts and the creator attribute are emptied.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from xml.dom import minidom

Doc = minidom.Document


def split(src: Path) -> list[minidom.Element]:
    return list(minidom.parse(str(src)).getElementsByTagName("trkpt"))


def _write(doc: Doc, dst: Path) -> None:
    dst.write_bytes(doc.toxml(encoding="UTF-8"))


def join(units: list[minidom.Element], dst: Path, src: Path) -> None:
    doc = minidom.parse(str(src))
    for old in list(doc.getElementsByTagName("trkpt")):
        assert old.parentNode is not None
        old.parentNode.removeChild(old)
    segment = doc.getElementsByTagName("trkseg")[0]
    for unit in units:
        segment.appendChild(doc.importNode(unit, True))
    _write(doc, dst)


def _values(doc: Doc, number: Callable[[str], str], time: Callable[[datetime], str]) -> None:
    for point in doc.getElementsByTagName("trkpt"):
        for name in ("lat", "lon"):
            point.setAttribute(name, number(point.getAttribute(name)))
    for tag in ("ele", "time"):
        for node in doc.getElementsByTagName(tag):
            text = node.firstChild
            assert isinstance(text, minidom.Text)
            if tag == "ele":
                text.data = number(text.data)
            else:
                text.data = time(datetime.fromisoformat(text.data).astimezone(UTC))


def resave(src: Path, dst: Path) -> None:
    doc = minidom.parse(str(src))
    _values(doc, lambda s: f"{float(s):.17g}", datetime.isoformat)
    for point in doc.getElementsByTagName("trkpt"):
        lat = point.getAttribute("lat")
        point.removeAttribute("lat")
        point.setAttribute("lat", lat)
    root = doc.documentElement
    assert root is not None
    root.setAttribute("xmlns:g", root.getAttribute("xmlns"))
    root.removeAttribute("xmlns")
    for node in [root, *root.getElementsByTagName("*")]:
        node.tagName = node.nodeName = "g:" + node.tagName
    dst.write_bytes(doc.toprettyxml(indent="\t", encoding="UTF-8"))


def _round_number(text: str) -> str:
    value = Decimal(text)
    exponent = value.as_tuple().exponent
    assert isinstance(exponent, int)
    step = Decimal(1).scaleb(exponent + 1)
    return f"{value.quantize(step, ROUND_HALF_UP):f}" if exponent < 0 else str(round(value, -1))


def _round_time(when: datetime) -> str:
    seconds = (int(when.timestamp()) + 5) // 10 * 10
    return f"{datetime.fromtimestamp(seconds, UTC):%Y-%m-%dT%H:%M:%SZ}"


def round_numbers(src: Path, dst: Path) -> None:
    doc = minidom.parse(str(src))
    _values(doc, _round_number, _round_time)
    _write(doc, dst)


def strip_names(src: Path, dst: Path) -> None:
    doc = minidom.parse(str(src))
    for tag in ("name", "desc", "cmt"):
        for node in doc.getElementsByTagName(tag):
            while node.firstChild:
                node.removeChild(node.firstChild)
    root = doc.documentElement
    assert root is not None
    root.setAttribute("creator", "")
    _write(doc, dst)
