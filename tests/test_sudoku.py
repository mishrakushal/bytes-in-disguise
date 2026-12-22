"""Every printed grid is a solved sudoku, and grid numbers round trip."""

import random
from pathlib import Path

from cds.methods import sudoku


def test_numbers_round_trip() -> None:
    rng = random.Random(1)
    top = 2**sudoku.BITS
    for value in [0, 1, top - 1, *(rng.randrange(top) for _ in range(300))]:
        grid = sudoku.to_grid(value)
        assert sudoku.is_valid(grid)
        assert sudoku.from_grid(grid) == value


def test_book_holds_only_valid_grids(tmp_path: Path) -> None:
    book = tmp_path / "book.txt"
    sudoku.encode(bytes(1000), book)
    grids = sudoku._grids(book.read_text())
    assert len(grids) > 100
    assert all(sudoku.is_valid(g) for g in grids)
    assert len({tuple(g) for g in grids}) == len(grids)


def test_one_changed_digit_is_invalid() -> None:
    grid = sudoku.to_grid(12345)
    grid[4] = grid[4][:4] + str(int(grid[4][4]) % 9 + 1) + grid[4][5:]
    assert not sudoku.is_valid(grid)
