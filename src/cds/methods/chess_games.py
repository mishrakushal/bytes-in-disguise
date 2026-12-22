"""Chess games: the choice among the legal moves is the data. One game holds one unit.

The legal moves of a position are put in a fixed order (from, to, promotion). The game spells
a number in the mixed radix of the move counts and stops when the number is complete. Its low
5 bits are a nonce: if a game ends too early, the next nonce gives another game. The headers
are cover and carry nothing.
"""

import hashlib
import random
import re
from pathlib import Path

import chess

from cds.ecc import UnitCode

CODE = UnitCode(399)  # about 85 half-moves per game
NONCE_BITS = 5
LIMIT = 1 << (CODE.bits + NONCE_BITS)
LETTERS = ["", "", "N", "B", "R", "Q", "K"]
NAMES = [
    f"{last}, {first}"
    for last in ("Berg", "Costa", "Dahl", "Evans", "Fiedler", "Haas", "Ito", "Kovac",
                 "Lind", "Moreau", "Novak", "Okafor", "Pavlik", "Rossi", "Silva", "Weber")
    for first in ("A.", "J.", "M.", "S.")
]  # fmt: skip
EVENTS = ["Club Championship", "Winter Open", "City League", "Rapid Weekend", "Team Match"]
SITES = ["Riverside", "Lakeview", "Hillcrest", "Old Town", "Harbour"]


def _mask(nonce: int) -> int:
    raw = hashlib.shake_256(b"chess-nonce" + bytes([nonce])).digest(50)
    return int.from_bytes(raw, "big") >> (400 - CODE.bits)


def _moves(board: chess.Board) -> list[chess.Move]:
    return sorted(
        board.generate_legal_moves(),
        key=lambda m: m.from_square << 9 | m.to_square << 3 | (m.promotion or 0),
    )


def _san(board: chess.Board, move: chess.Move, legal: list[chess.Move]) -> str:
    """Standard notation without the check mark, from the legal list we already have."""
    start, end = move.from_square, move.to_square
    piece = board.piece_type_at(start)
    assert piece
    if piece == chess.KING and abs(start - end) == 2:
        return "O-O" if end > start else "O-O-O"
    if piece == chess.PAWN:
        head = chess.FILE_NAMES[start & 7] + "x" if (start ^ end) & 7 else ""
        tail = "=" + LETTERS[move.promotion] if move.promotion else ""
        return head + chess.SQUARE_NAMES[end] + tail
    others = [
        m.from_square
        for m in legal
        if m.to_square == end
        and m.from_square != start
        and board.piece_type_at(m.from_square) == piece
    ]
    mark = ""
    if others:
        if all(o & 7 != start & 7 for o in others):
            mark = chess.FILE_NAMES[start & 7]
        elif all(o >> 3 != start >> 3 for o in others):
            mark = chess.RANK_NAMES[start >> 3]
        else:
            mark = chess.SQUARE_NAMES[start]
    taken = "x" if board.piece_type_at(end) else ""
    return LETTERS[piece] + mark + taken + chess.SQUARE_NAMES[end]


def _play(value: int) -> tuple[list[str], chess.Board] | None:
    """The half-moves that spell value, or None if the game ends first."""
    board, sans, scale = chess.Board(), [], 1
    while scale < LIMIT:
        legal = _moves(board)
        if not legal or board.is_insufficient_material():
            return None
        value, pick = divmod(value, len(legal))
        scale *= len(legal)
        sans.append(_san(board, legal[pick], legal))
        board.push(legal[pick])
        if board.is_check():
            sans[-1] += "+"
    return sans, board


def _game(number: int, unit: int) -> str:
    for nonce in range(1 << NONCE_BITS):
        played = _play((unit ^ _mask(nonce)) << NONCE_BITS | nonce)
        if played:
            break
    else:
        raise ValueError("no nonce gives a full game")
    sans, board = played
    cover = random.Random(f"chess-cover/{number}")
    white, black = cover.sample(NAMES, 2)
    result = cover.choice(["1-0", "0-1", "1/2-1/2"])
    if board.is_checkmate():
        sans[-1] = sans[-1][:-1] + "#"
        result = "0-1" if board.turn else "1-0"
    elif board.is_stalemate() or board.is_insufficient_material():
        result = "1/2-1/2"
    tags = {
        "Event": cover.choice(EVENTS),
        "Site": cover.choice(SITES),
        "Date": f"2019.{1 + number // 28 % 12:02}.{1 + number % 28:02}",
        "Round": str(1 + number % 9),
        "White": white,
        "Black": black,
        "Result": result,
    }
    lines, line = [], ""
    words = [(f"{i // 2 + 1}. " if i % 2 == 0 else "") + san for i, san in enumerate(sans)]
    for word in " ".join([*words, result]).split():
        if line and len(line) + 1 + len(word) > 80:
            lines.append(line)
            line = ""
        line = f"{line} {word}" if line else word
    head = "".join(f'[{key} "{text}"]\n' for key, text in tags.items())
    return head + "\n" + "\n".join([*lines, line]) + "\n"


def _read(movetext: str) -> int | None:
    """The unit that a game spells, or None for a short or illegal game."""
    board, value, scale = chess.Board(), 0, 1
    for token in movetext.split():
        if token.endswith("."):
            continue
        token = token.rstrip("+#")
        legal = _moves(board)
        end = token.split("=")[0][-2:]
        if token.startswith("O-O"):
            end = ("g" if token == "O-O" else "c") + ("1" if board.turn else "8")
        if end not in chess.SQUARE_NAMES:
            return None
        square = chess.SQUARE_NAMES.index(end)
        picks = [
            i
            for i, m in enumerate(legal)
            if m.to_square == square and _san(board, m, legal) == token
        ]
        if len(picks) != 1:
            return None
        value += picks[0] * scale
        scale *= len(legal)
        board.push(legal[picks[0]])
        if scale >= LIMIT:
            nonce = value & ((1 << NONCE_BITS) - 1)
            return (value >> NONCE_BITS) ^ _mask(nonce) if value < LIMIT else None
    return None


def encode(data: bytes, out: Path) -> None:
    out.write_text("\n".join(_game(i, u) for i, u in enumerate(CODE.encode(data))))


def decode(src: Path) -> bytes:
    text = src.read_text(errors="replace")
    games = re.split(r"^(?:\[.*\n)+", text, flags=re.M)  # the movetext between header blocks
    units = (_read(game) for game in games)
    return CODE.decode(u for u in units if u is not None)
