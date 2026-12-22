import json
import re
from pathlib import Path

from cds.registry import METHODS

ROOT = Path(__file__).parent.parent


def test_page_holds_the_official_results() -> None:
    page = (ROOT / "dashboard/index.html").read_text(encoding="utf-8")
    found = re.search(r'<script type="application/json" id="data">(.*?)</script>', page, re.S)
    assert found
    shown = json.loads(found[1])
    results = json.loads((ROOT / "results/results.json").read_text(encoding="utf-8"))
    award = json.loads((ROOT / "awards.json").read_text(encoding="utf-8"))["most_creative"]
    assert shown["award"] == award and award in {None, *METHODS}
    assert {m["name"] for m in shown["methods"]} == set(METHODS)
    for key, value in results.items():
        if key != "methods":
            assert shown[key] == value
    for page_method, method in zip(shown["methods"], results["methods"], strict=True):
        assert page_method | method == page_method
