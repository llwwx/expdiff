"""Hand-verified expectations for every example pair (examples/*/expected.json)."""

import json
from pathlib import Path

import pytest

from expdiff import diff_tables, read_path

ROOT = Path(__file__).resolve().parents[1] / "examples"
CASES = sorted([p for p in (ROOT / "broken").iterdir() if p.is_dir()] + [ROOT / "healthy"])


def pair(case: Path):
    v1 = next(case.glob("v1.*"))
    v2 = next(case.glob("v2.*"))
    return read_path(str(v1)), read_path(str(v2))


@pytest.mark.parametrize("case", CASES, ids=[c.name for c in CASES])
def test_example_matches_expectation(case):
    exp = json.loads((case / "expected.json").read_text(encoding="utf-8"))
    rep = diff_tables(*pair(case)).to_dict()
    got = {"/".join(c["key"] + [c["metric"]]): [c["verdict"], c["code"]] for c in rep["cells"]}
    for cell, want in exp["cells"].items():
        assert got[cell] == want, cell
    assert sorted({a["code"] for a in rep["audits"]}) == sorted(exp["audits"])
    assert rep["failing"] == exp["failing"]
    for cell, want in exp.get("hint", {}).items():
        hit = [c for c in rep["cells"] if "/".join(c["key"] + [c["metric"]]) == cell][0]
        assert hit["hint"] == pytest.approx(want, abs=1e-9)
    if "added" in exp:
        assert rep["rows"]["added"] == exp["added"]
    if "removed" in exp:
        assert rep["rows"]["removed"] == exp["removed"]
    if "removed_columns" in exp:
        assert rep["columns"]["removed"] == exp["removed_columns"]
