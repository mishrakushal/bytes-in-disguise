"""The source_code carrier is a Python file that compiles and imports quietly."""

import contextlib
import io
import random
from pathlib import Path
from typing import Any

import pytest

from cds.methods import source_code


@pytest.mark.parametrize("size", [0, 1, 1000, 10_000])
@pytest.mark.parametrize("fill", ["random", "zeros", "ones"])
def test_file_compiles_and_imports_quietly(fill: str, size: int, tmp_path: Path) -> None:
    data = {"random": random.Random(size).randbytes(size), "zeros": bytes(size)}.get(
        fill, b"\xff" * size
    )
    path = tmp_path / "carrier.py"
    source_code.encode(data, path)
    text = path.read_text()
    assert text.isascii()
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        exec(compile(text, str(path), "exec"), {"__name__": "carrier"})
    assert not out.getvalue()
    assert source_code.decode(path) == data


def test_functions_run(tmp_path: Path) -> None:
    path = tmp_path / "carrier.py"
    source_code.encode(random.Random(7).randbytes(1000), path)
    names: dict[str, Any] = {}
    exec(path.read_text(), names)
    functions = [f for n, f in names.items() if callable(f) and n != "__builtins__"]
    assert functions
    for function in functions:
        function(["acorn", "missing"])
