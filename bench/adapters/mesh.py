"""Unit: one vertex line with its faces. Symbol: the vertex (no change_symbol test here).

Parser: the OBJ reader below (v and f records). A removed vertex also removes every face that
uses it, and the other vertices are renumbered. Moved vertices are renumbered in the faces, so
the shape stays the same. Rounding step: every vertex coordinate loses its last printed decimal
(an integer goes to a multiple of 10). Face indices are codes.
"""

from decimal import Decimal
from pathlib import Path

Vertex = tuple[int, list[str]]  # number in the source file, coordinates


def _read(src: Path) -> tuple[list[Vertex], list[list[int]]]:
    vertices: list[Vertex] = []
    faces: list[list[int]] = []
    for line in src.read_text().splitlines():
        kind, *rest = line.split() or [""]
        if kind == "v":
            vertices.append((len(vertices) + 1, rest))
        elif kind == "f":
            numbers = [int(t.split("/")[0]) for t in rest]
            faces.append([n if n > 0 else len(vertices) + 1 + n for n in numbers])
    return vertices, faces


def split(src: Path) -> list[Vertex]:
    return _read(src)[0]


def join(units: list[Vertex], dst: Path, src: Path) -> None:
    new = {old: i for i, (old, _) in enumerate(units, 1)}
    lines = ["v " + " ".join(xyz) for _, xyz in units]
    lines += [
        "f " + " ".join(str(new[n]) for n in face)
        for face in _read(src)[1]
        if all(n in new for n in face)
    ]
    dst.write_text("".join(line + "\n" for line in lines))


def resave(src: Path, dst: Path) -> None:
    vertices, faces = _read(src)
    lines = ["# saved again"]
    lines += ["v  " + "  ".join(f"{Decimal(c):.8f}" for c in xyz) for _, xyz in vertices]
    # relative indices: -1 is the last vertex
    lines += ["f " + " ".join(str(n - len(vertices) - 1) for n in face) for face in faces]
    dst.write_bytes("".join(line + "\r\n" for line in lines).encode())


def _round(number: str) -> str:
    value = Decimal(number)
    places = -int(value.as_tuple().exponent)
    if places > 0:
        return f"{value:.{places - 1}f}"
    return str(int(round(value, -1)))


def round_numbers(src: Path, dst: Path) -> None:
    vertices, _ = _read(src)
    join([(i, [_round(c) for c in xyz]) for i, xyz in vertices], dst, src)


def strip_names(src: Path, dst: Path) -> None:
    named = ("#", "o", "g", "s", "usemtl", "mtllib")
    lines = src.read_text().splitlines()
    dst.write_text("".join(x + "\n" for x in lines if x.split()[:1] and x.split()[0] not in named))
