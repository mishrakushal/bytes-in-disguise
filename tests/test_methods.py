"""The shared contract. Every method in the registry must pass it.

uv run pytest tests/test_methods.py -k maze
"""

import hashlib
import random
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path

import pytest

from bench import spec
from cds.frame import DecodeError
from cds.registry import METHODS

PAYLOADS = {
    "empty": b"",
    "one-byte": b"\x07",
    "zeros": bytes(64),
    "ones": b"\xff" * 64,
    "invalid-utf8": b"\xc3\x28\xa0\xa1\xe2\x28\xa1\xf0\x28\x8c\x28",
    "jingle": Path("samples/jingle_bells.txt").read_bytes(),
}
BENCH = [(kind, size) for kind in spec.KINDS for size in spec.SIZES.values()]
READY = [n for n in METHODS if find_spec(f"cds.methods.{n}")]

FRESH = """
import hashlib, sys
from pathlib import Path
from cds.registry import METHODS
print(hashlib.sha256(METHODS[sys.argv[1]].decode(Path(sys.argv[2]))).hexdigest())
"""


def check_in_fresh_process(name: str, data: bytes, tmp_path: Path) -> None:
    carrier = tmp_path / f"carrier{METHODS[name].ext}"
    METHODS[name].encode(data, carrier)
    cmd = [sys.executable, "-c", FRESH, name, str(carrier)]
    shown = subprocess.run(cmd, check=True, capture_output=True, text=True).stdout.strip()
    assert shown == hashlib.sha256(data).hexdigest()


@pytest.mark.parametrize("label", PAYLOADS)
@pytest.mark.parametrize("name", READY)
def test_small_payloads(name: str, label: str, tmp_path: Path) -> None:
    check_in_fresh_process(name, PAYLOADS[label], tmp_path)


@pytest.mark.parametrize(("kind", "size"), BENCH)
@pytest.mark.parametrize("name", READY)
def test_benchmark_payloads(name: str, kind: str, size: int, tmp_path: Path) -> None:
    check_in_fresh_process(name, spec.payload(kind, size, "dev-0"), tmp_path)


@pytest.mark.parametrize("name", READY)
def test_changed_carrier_never_gives_wrong_data(name: str, tmp_path: Path) -> None:
    data = spec.payload("random", 1000, "dev-0")
    carrier = tmp_path / f"carrier{METHODS[name].ext}"
    METHODS[name].encode(data, carrier)
    path = carrier if carrier.is_file() else sorted(carrier.iterdir())[0]
    good = path.read_bytes()
    rng = random.Random(name)
    cases = [b"", good[: len(good) // 2]]
    for share in (2, 20, 200, len(good) // 3):
        bad = bytearray(good)
        for _ in range(share):
            bad[rng.randrange(len(bad))] = rng.randrange(256)
        cases.append(bytes(bad))
    for case in cases:
        path.write_bytes(case)
        try:
            assert METHODS[name].decode(carrier) == data
        except DecodeError:
            pass


@pytest.mark.parametrize("name", READY)
def test_same_input_gives_same_carrier(name: str, tmp_path: Path) -> None:
    ext = METHODS[name].ext
    a, b = tmp_path / f"a{ext}", tmp_path / f"b{ext}"
    METHODS[name].encode(b"repeatable", a)
    METHODS[name].encode(b"repeatable", b)
    if a.is_file():
        assert a.read_bytes() == b.read_bytes()
    else:
        assert [p.read_bytes() for p in sorted(a.iterdir())] == [
            p.read_bytes() for p in sorted(b.iterdir())
        ]


def test_every_method_exists() -> None:
    missing = sorted(set(METHODS) - set(READY))
    if missing:
        pytest.xfail(f"not built yet: {', '.join(missing)}")
