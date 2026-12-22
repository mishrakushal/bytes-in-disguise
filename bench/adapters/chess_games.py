"""Unit: one PGN game, headers and movetext. Symbol: one half-move, changed to another legal
move of the same position. Parser: python-chess (chess.pgn).
"""

import io
import random
import re
from pathlib import Path

import chess.pgn


def split(src: Path) -> list[str]:
    games = re.split(r"\n\n(?=\[Event )", src.read_text().strip("\n"))
    return [g + "\n" for g in games if g]


def join(units: list[str], dst: Path, src: Path) -> None:
    dst.write_text("\n".join(units))


def mutate(unit: str, rng: random.Random) -> str:
    game = chess.pgn.read_game(io.StringIO(unit))
    assert game and not game.errors
    board, choices = game.board(), []
    for ply, move in enumerate(game.mainline_moves()):
        others = [m for m in board.legal_moves if m != move]
        if others:
            choices.append((ply, board.san(move), [board.san(m) for m in others]))
        board.push(move)
    ply, old, texts = rng.choice(choices)
    head, movetext = unit.split("\n\n", 1)
    words = re.split(r"(\s+)", movetext)
    at = [i for i, w in enumerate(words) if w and not w.isspace() and not w.endswith(".")][ply]
    assert words[at] == old
    words[at] = rng.choice(texts)
    return head + "\n\n" + "".join(words)
