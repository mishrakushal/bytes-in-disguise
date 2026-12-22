"""One measurement at a time. run.py (official) and dev.py (development) share this code."""

import signal
import tempfile
import time
from pathlib import Path
from typing import Any

from bench import damage, spec
from cds.frame import DecodeError
from cds.registry import METHODS


class _Timeout(BaseException):
    pass  # not an Exception, so that no decoder can catch it


def _alarm(*_: object) -> None:
    raise _Timeout


def _decode_status(name: str, src: Path, data: bytes) -> str:
    """pass, fail (DecodeError), timeout, or wrong (a broken contract)."""
    signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(spec.DECODE_TIMEOUT)
    try:
        return "pass" if METHODS[name].decode(src) == data else "wrong"
    except DecodeError:
        return "fail"
    except _Timeout:
        return "timeout"
    finally:
        signal.alarm(0)


def eligibility(name: str, kind: str, size: int, seed: str) -> dict[str, Any]:
    """Encode and decode one payload without damage."""
    data = spec.payload(kind, size, seed)
    with tempfile.TemporaryDirectory() as tmp:
        carrier = Path(tmp) / f"carrier{METHODS[name].ext}"
        row = {"method": name, "kind": kind, "size": size}
        try:
            METHODS[name].encode(data, carrier)
        except Exception as exc:  # the method is not eligible, the run goes on
            return row | {"status": "error", "carrier_bytes": 0, "error": type(exc).__name__}
        status = _decode_status(name, carrier, data)
        return row | {"status": status, "carrier_bytes": damage.carrier_size(carrier)}


def survival(name: str, test: str, size: int, seed: str) -> dict[str, Any]:
    """Encode random data, damage the carrier, decode it."""
    row: dict[str, Any] = {"method": name, "test": test, "size": size}
    if (name, test) in spec.INAPPLICABLE:
        return row | {"status": "inapplicable"}
    data = spec.payload("random", size, seed)
    ext = METHODS[name].ext
    with tempfile.TemporaryDirectory() as tmp:
        carrier, damaged = Path(tmp) / f"carrier{ext}", Path(tmp) / f"damaged{ext}"
        try:
            METHODS[name].encode(data, carrier)
        except Exception as exc:
            return row | {"status": "error", "error": type(exc).__name__}
        try:
            damage.apply(METHODS[name], test, carrier, damaged, f"{seed}/{size}")
        except Exception as exc:  # a fault in the benchmark, never a result of the method
            return row | {"status": "harness_error", "error": f"{type(exc).__name__}: {exc}"}
        return row | {"status": _decode_status(name, damaged, data)}


def speed(name: str, size: int, seed: str) -> dict[str, Any]:
    """Time one encode and one decode, in process, after a small warm-up."""
    method = METHODS[name]
    data = spec.payload("random", size, seed)
    with tempfile.TemporaryDirectory() as tmp:
        warm = Path(tmp) / f"warm{method.ext}"
        method.encode(b"warm-up", warm)
        method.decode(warm)
        carrier = Path(tmp) / f"carrier{method.ext}"
        t0 = time.perf_counter()
        method.encode(data, carrier)
        t1 = time.perf_counter()
        if method.decode(carrier) != data:
            raise RuntimeError(f"{name} did not restore the data")
        t2 = time.perf_counter()
    return {"method": name, "size": size, "encode_s": t1 - t0, "decode_s": t2 - t1}
