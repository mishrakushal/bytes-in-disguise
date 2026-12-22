import random

import numpy as np
import pytest
import reedsolo

from cds import ecc
from cds.frame import DecodeError, pack, unpack


def test_frame_detects_change() -> None:
    frame = bytearray(pack(b"hello"))
    assert unpack(bytes(frame) + b"tail") == b"hello"
    frame[13] ^= 1
    with pytest.raises(DecodeError):
        unpack(bytes(frame))


def test_encoder_matches_reedsolo() -> None:
    msg = random.Random(1).randbytes(200)
    ours = ecc._rs_encode(np.frombuffer(msg, np.uint8)[None], 40).tobytes()
    assert ours == bytes(reedsolo.RSCodec(40).encode(msg))


@pytest.mark.parametrize("size", [0, 1, 200, 1000, 20_000])
def test_stream_corrects_errors_and_erasures(size: int) -> None:
    rng = random.Random(size)
    data = rng.randbytes(size)
    coded = bytearray(ecc.protect(data))
    assert ecc.stream_length(bytes(coded)) == len(coded)
    bad = rng.sample(range(24, len(coded)), (len(coded) - 24) // 25)
    for i in bad:
        coded[i] ^= 0x55
    assert ecc.recover(bytes(coded) + b"xx") == data
    assert ecc.recover(bytes(coded), erased=bad) == data
    header = range(3, 20)  # 17 lost header bytes: too many for errors, fine as erasures
    for i in header:
        coded[i] = 0
    assert ecc.recover(bytes(coded), erased=[*bad, *header]) == data


@pytest.mark.parametrize("bits", [48, 65, 225, 600])
@pytest.mark.parametrize("size", [0, 1, 1000, 20_000])
def test_units_survive_loss_reorder_copy_damage(bits: int, size: int) -> None:
    rng = random.Random(bits)
    code = ecc.UnitCode(bits)
    data = rng.randbytes(size)
    units = code.encode(data)
    assert all(0 <= u < 1 << bits for u in units)
    lost = rng.sample(range(len(units)), max(1, len(units) // 20))
    changed = [u ^ (1 << rng.randrange(bits)) if i in lost else u for i, u in enumerate(units)]
    kept = [u for i, u in enumerate(units) if i not in lost]
    rng.shuffle(kept)
    assert code.decode(changed) == data
    assert code.decode(kept + kept[:5]) == data
    if size >= 1000:  # tiny data has at least 4 parity units and can survive this
        with pytest.raises(DecodeError):
            code.decode(units[: len(units) // 2])


def test_digits() -> None:
    bases = [3, 5, 7]
    assert all(ecc.from_digits(ecc.to_digits(v, bases), bases) == v for v in range(105))
