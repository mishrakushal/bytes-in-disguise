import json
import random
from pathlib import Path

import pytest

from bench import damage, score, spec
from cds.registry import METHODS


@pytest.mark.parametrize("kind", spec.KINDS)
@pytest.mark.parametrize("size", spec.SIZES.values())
def test_payloads_are_exact_and_repeatable(kind: str, size: int) -> None:
    data = spec.payload(kind, size, "t")
    assert len(data) == size
    assert data == spec.payload(kind, size, "t")
    if kind == "json":
        json.loads(data)


def test_scores_by_hand() -> None:
    assert score.density_score(1) == 100
    assert score.density_score(10) == pytest.approx(66.667, abs=0.001)
    assert score.density_score(5000) == 0
    assert score.speed_score(1000) == 0
    assert score.speed_score(100_000) == 50
    assert score.speed_score(1e9) == 100
    # 64^.45 * 25^.45 * 1^.1 = (8 * 5)^.9
    got = score.balanced({"density": 64, "survival": 25, "speed": 0})
    assert got == pytest.approx(40**0.9)


def test_survival_average_equals_share_of_15() -> None:
    raw: dict[str, list[dict[str, object]]] = {"eligibility": [], "survival": [], "speed": []}
    for n, size in enumerate(spec.SIZES.values()):
        for kind in spec.KINDS:
            row = {"method": "maze", "kind": kind, "size": size, "status": "pass"}
            raw["eligibility"].append(row | {"carrier_bytes": size * 10})
        for i, test in enumerate(spec.TESTS["games"]):
            status = "pass" if i > n else "fail"  # 4, 3 and 2 passes
            raw["survival"].append({"method": "maze", "test": test, "size": size, "status": status})
        raw["speed"].append({"method": "maze", "size": size, "encode_s": 1, "decode_s": 1})
    out = score.score_method("maze", raw)
    assert out["scores"]["survival"] == pytest.approx(100 * 9 / 15)
    assert out["scores"]["density"] == pytest.approx(66.667, abs=0.001)


@pytest.mark.parametrize("name", ["card_decks", "pixel_grid"])
def test_damage_is_repeatable_and_real(name: str, tmp_path: Path) -> None:
    method = METHODS[name]
    src = tmp_path / f"src{method.ext}"
    method.encode(random.Random(0).randbytes(500), src)

    def content(path: Path) -> list[bytes]:
        return [p.read_bytes() for p in ([path] if path.is_file() else sorted(path.iterdir()))]

    for test in spec.TESTS[method.medium]:
        a, b = tmp_path / f"a-{test}{method.ext}", tmp_path / f"b-{test}{method.ext}"
        damage.apply(method, test, src, a, "x")
        damage.apply(method, test, src, b, "x")
        assert content(a) == content(b)
        assert content(a) != content(src)


def test_rewrap_keeps_paragraphs_and_splits_long_words() -> None:
    out = damage._rewrap("a b\nc\n\n" + "x" * 170)
    assert out == "a b c\n\n" + "x" * 80 + "\n" + "x" * 80 + "\n" + "x" * 10 + "\n"
