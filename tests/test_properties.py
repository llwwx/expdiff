"""Stage-3 invariant proofs and Hypothesis property-based tests for expdiff."""

from __future__ import annotations

import math
import random

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from benchmarks.generate import generate
from benchmarks.legacy import expdiff_v1 as v1
from benchmarks.serialize import WRITERS
from expdiff import Options, diff_tables, parse_value, read_text
from expdiff.core import judge, scale_conflict

# --------------------------------------------------------------------------- strategies
_SAFE_STR = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-",
    min_size=1,
    max_size=10,
)
_FINITE = st.floats(min_value=-1e4, max_value=1e4, allow_nan=False, allow_infinity=False)
_STD = st.floats(min_value=0.0, max_value=10.0, allow_nan=False, allow_infinity=False)


@st.composite
def metric_table_pair(draw, with_std=True, with_seed=False):
    n_rows = draw(st.integers(min_value=2, max_value=6))
    keys = draw(st.lists(_SAFE_STR, min_size=n_rows, max_size=n_rows, unique=True))
    metrics = draw(
        st.lists(
            st.sampled_from(["OA", "AA", "Kappa", "RMSE", "MAE", "SAM", "PSNR", "F1", "Loss", "Custom"]),
            min_size=2,
            max_size=4,
            unique=True,
        )
    )
    header = ["method"] + (["seed"] if with_seed else []) + metrics
    n_seeds = draw(st.integers(min_value=2, max_value=4)) if with_seed else 1
    ra, rb = [], []
    for k in keys:
        for s in range(n_seeds):
            row_a = [k] + ([str(s)] if with_seed else [])
            row_b = [k] + ([str(s)] if with_seed else [])
            for _ in metrics:
                a = draw(st.floats(min_value=1.0, max_value=95.0, allow_nan=False, allow_infinity=False))
                b = draw(st.floats(min_value=1.0, max_value=95.0, allow_nan=False, allow_infinity=False))
                if with_std and not with_seed:
                    sa = draw(st.floats(min_value=0.05, max_value=2.0, allow_nan=False, allow_infinity=False))
                    sb = draw(st.floats(min_value=0.05, max_value=2.0, allow_nan=False, allow_infinity=False))
                    row_a.append(f"{a:.2f} ± {sa:.2f}")
                    row_b.append(f"{b:.2f} ± {sb:.2f}")
                else:
                    row_a.append(f"{a:.3f}")
                    row_b.append(f"{b:.3f}")
            ra.append(row_a)
            rb.append(row_b)
    return header, ra, rb


# --------------------------------------------------------------------------- invariants
@settings(max_examples=40, deadline=None)
@given(data=metric_table_pair(with_std=True, with_seed=False))
def test_reflexivity_identical_tables(data):
    header, ra, _ = data
    txt = WRITERS["csv"](header, ra)
    rep = diff_tables(read_text(txt, "csv"), read_text(txt, "csv")).to_dict()
    assert not rep["failing"]
    assert all(c["verdict"] == "UNCHANGED" and c["delta"] == 0.0 for c in rep["cells"])
    assert rep["audits"] == []


@settings(max_examples=40, deadline=None)
@given(data=metric_table_pair(with_std=False, with_seed=True), perm_seed=st.integers(0, 10000))
def test_row_order_invariance_including_seeds(data, perm_seed):
    """Invariant 1: shuffling rows in A and B (even raw per-seed runs) gives bit-identical output."""
    header, ra, rb = data
    rng = random.Random(perm_seed)
    ra2, rb2 = list(ra), list(rb)
    rng.shuffle(ra2)
    rng.shuffle(rb2)
    r1 = diff_tables(
        read_text(WRITERS["csv"](header, ra), "csv"), read_text(WRITERS["csv"](header, rb), "csv")
    ).to_dict()
    r2 = diff_tables(
        read_text(WRITERS["csv"](header, ra2), "csv"), read_text(WRITERS["csv"](header, rb2), "csv")
    ).to_dict()
    assert r1 == r2
    # Also reflexivity of shuffled seed table with itself
    rself = diff_tables(
        read_text(WRITERS["csv"](header, ra), "csv"), read_text(WRITERS["csv"](header, ra2), "csv")
    ).to_dict()
    assert not rself["failing"]
    assert all(c["verdict"] == "UNCHANGED" and c["delta"] == 0.0 for c in rself["cells"])


@settings(max_examples=40, deadline=None)
@given(data=metric_table_pair(with_std=True, with_seed=False), perm_seed=st.integers(0, 10000))
def test_column_order_invariance(data, perm_seed):
    """Invariant 2: permuting columns in A and B gives bit-identical output."""
    header, ra, rb = data
    rng = random.Random(perm_seed)
    pa = list(range(len(header)))
    pb = list(range(len(header)))
    rng.shuffle(pa)
    rng.shuffle(pb)
    ha2, ra2 = [header[j] for j in pa], [[r[j] for j in pa] for r in ra]
    hb2, rb2 = [header[j] for j in pb], [[r[j] for j in pb] for r in rb]
    r1 = diff_tables(
        read_text(WRITERS["csv"](header, ra), "csv"), read_text(WRITERS["csv"](header, rb), "csv")
    ).to_dict()
    r2 = diff_tables(
        read_text(WRITERS["csv"](ha2, ra2), "csv"), read_text(WRITERS["csv"](hb2, rb2), "csv")
    ).to_dict()
    assert r1 == r2


def test_column_order_invariance_two_seed_columns_and_subgroups():
    """Pins the 4 specific order-dependence bugs fixed in the Stage-3 rewrite."""
    # (a) Two seed-like columns ('seed' and 'run') in either column order
    h1 = ["method", "seed", "run", "acc"]
    rows1 = [
        ["Ours", "0", "10", "80.0"],
        ["Ours", "1", "11", "82.0"],
        ["Base", "0", "10", "75.0"],
        ["Base", "1", "11", "77.0"],
    ]
    rows1b = [
        ["Ours", "0", "10", "84.0"],
        ["Ours", "1", "11", "86.0"],
        ["Base", "0", "10", "75.0"],
        ["Base", "1", "11", "77.0"],
    ]
    perm = [0, 2, 1, 3]
    h2 = [h1[j] for j in perm]
    rows2 = [[r[j] for j in perm] for r in rows1]
    rows2b = [[r[j] for j in perm] for r in rows1b]
    r_a = diff_tables(
        read_text(WRITERS["csv"](h1, rows1), "csv"), read_text(WRITERS["csv"](h1, rows1b), "csv")
    ).to_dict()
    r_b = diff_tables(
        read_text(WRITERS["csv"](h2, rows2), "csv"), read_text(WRITERS["csv"](h2, rows2b), "csv")
    ).to_dict()
    assert r_a == r_b

    # (b) Column-wise subgroup audit detail text independent of column order
    hs1 = ["model", "Overall ↑", "Small ↑", "Large ↑"]
    hs2 = ["model", "Large ↑", "Small ↑", "Overall ↑"]
    sa = [["Ours", "75.0", "60.0", "80.0"]]
    sb = [["Ours", "76.0", "55.0", "74.0"]]
    sa2 = [[sa[0][0], sa[0][3], sa[0][2], sa[0][1]]]
    sb2 = [[sb[0][0], sb[0][3], sb[0][2], sb[0][1]]]
    rs1 = diff_tables(
        read_text(WRITERS["csv"](hs1, sa), "csv"), read_text(WRITERS["csv"](hs1, sb), "csv")
    ).to_dict()
    rs2 = diff_tables(
        read_text(WRITERS["csv"](hs2, sa2), "csv"), read_text(WRITERS["csv"](hs2, sb2), "csv")
    ).to_dict()
    assert rs1 == rs2

    # (c) Row-wise subgroup audit with two aggregate rows ('overall' and 'avg') independent of row order
    hr = ["subset", "model", "mIoU ↑"]
    ra = [["overall", "Ours", "75.0"], ["avg", "Ours", "75.0"], ["hard", "Ours", "50.0"]]
    rb = [["overall", "Ours", "76.0"], ["avg", "Ours", "75.5"], ["hard", "Ours", "44.0"]]
    rr1 = diff_tables(
        read_text(WRITERS["csv"](hr, ra), "csv"), read_text(WRITERS["csv"](hr, rb), "csv")
    ).to_dict()
    rr2 = diff_tables(
        read_text(WRITERS["csv"](hr, list(reversed(ra))), "csv"),
        read_text(WRITERS["csv"](hr, list(reversed(rb))), "csv"),
    ).to_dict()
    assert rr1 == rr2


@settings(max_examples=30, deadline=None)
@given(data=metric_table_pair(with_std=True, with_seed=False))
def test_format_equivalence_all_five_formats(data):
    """Invariant 3: CSV, TSV, JSONL, Markdown, and LaTeX serialize/parse identically."""
    header, ra, rb = data
    base = diff_tables(
        read_text(WRITERS["csv"](header, ra), "csv"), read_text(WRITERS["csv"](header, rb), "csv")
    ).to_dict()
    for fmt in ("tsv", "jsonl", "markdown", "latex"):
        ta = read_text(WRITERS[fmt](header, ra), fmt)
        tb = read_text(WRITERS[fmt](header, rb), fmt)
        assert diff_tables(ta, tb).to_dict() == base, fmt


@settings(max_examples=40, deadline=None)
@given(data=metric_table_pair(with_std=True, with_seed=False))
def test_version_swap_antisymmetry(data):
    """Invariant 4: swapping A and B flips IMPROVED <-> REGRESSED and negates delta."""
    header, ra, rb = data
    ta, tb = read_text(WRITERS["csv"](header, ra), "csv"), read_text(WRITERS["csv"](header, rb), "csv")
    rab = diff_tables(ta, tb).to_dict()
    rba = diff_tables(tb, ta).to_dict()
    flip = {
        "IMPROVED": "REGRESSED",
        "REGRESSED": "IMPROVED",
        "NOISE": "NOISE",
        "CHANGED": "CHANGED",
        "UNCHANGED": "UNCHANGED",
        "ANOMALY": "ANOMALY",
    }
    assert rab["key"] == rba["key"]
    assert rab["metrics"] == rba["metrics"]
    assert len(rab["cells"]) == len(rba["cells"])
    for c1, c2 in zip(rab["cells"], rba["cells"]):
        assert c1["key"] == c2["key"] and c1["metric"] == c2["metric"]
        assert c2["verdict"] == flip[c1["verdict"]]
        assert c1["code"] == c2["code"]
        assert c1["a"] == c2["b"] and c1["b"] == c2["a"]
        if c1["delta"] is not None:
            assert c2["delta"] == pytest.approx(-c1["delta"], abs=1e-12)


@settings(max_examples=100, deadline=None)
@given(x=_FINITE, y=_FINITE)
def test_scale_conflict_symmetry_and_bounds(x, y):
    assert scale_conflict(x, y) == scale_conflict(y, x)
    if x == 0.0 or y == 0.0:
        assert not scale_conflict(x, y)
    if abs(x) <= 1.0 and abs(y) <= 1.0:
        assert not scale_conflict(x, y)
    if abs(x) > 1.0 and abs(y) > 1.0:
        assert not scale_conflict(x, y)


@settings(max_examples=60, deadline=None)
@given(
    p=st.floats(min_value=0.05, max_value=0.999, allow_nan=False, allow_infinity=False),
    drift=st.floats(min_value=-0.1, max_value=0.1, allow_nan=False, allow_infinity=False),
)
def test_scale_conflict_catches_ratio_vs_percent(p, drift):
    pct = max(1.01, min(99.99, p * 100.0 * (1.0 + drift)))
    if 50.0 <= pct / p <= 200.0:
        assert scale_conflict(p, pct)
        assert scale_conflict(pct, p)


@settings(max_examples=60, deadline=None)
@given(
    a=_FINITE,
    b=_FINITE,
    sa=_STD,
    sb=_STD,
    pol=st.sampled_from([-1, 0, 1]),
    k1=st.floats(min_value=0.0, max_value=5.0, allow_nan=False),
    k2=st.floats(min_value=0.0, max_value=5.0, allow_nan=False),
)
def test_noise_band_monotonicity(a, b, sa, sb, pol, k1, k2):
    if k1 > k2:
        k1, k2 = k2, k1
    v1 = judge((a, sa, 2), (b, sb, 2), pol, Options(noise_k=k1))
    v2 = judge((a, sa, 2), (b, sb, 2), pol, Options(noise_k=k2))
    if v1 == "NOISE":
        assert v2 == "NOISE"
    if a != b and v1 == "UNCHANGED":
        pytest.fail("non-zero delta cannot be UNCHANGED")


@settings(max_examples=60, deadline=None)
@given(
    mean=st.floats(min_value=-999.0, max_value=999.0, allow_nan=False, allow_infinity=False),
    std=st.floats(min_value=0.01, max_value=99.0, allow_nan=False, allow_infinity=False),
)
def test_composite_cell_parser_decorations_equivalent(mean, std):
    ms, ss = f"{mean:.2f}", f"{std:.2f}"
    want = (float(ms), float(ss), 2)
    forms = [
        f"{ms} ± {ss}",
        f"{ms}±{ss}",
        f"{ms} +- {ss}",
        f"{ms} +/- {ss}",
        f"{ms} ({ss})",
        f"{ms} (±{ss})",
        f"**{ms} ± {ss}**",
        f"<b>{ms} ± {ss}</b>",
        f"${ms}_{{\\pm {ss}}}$",
        f"$\\mathbf{{{ms}_{{\\pm {ss}}}}}$^\\dagger",
        f"\\textbf{{{ms} \\pm {ss}}}*",
        f"{ms}% ± {ss}%",
    ]
    for raw in forms:
        got = parse_value(raw)
        assert got is not None, raw
        assert got[0] == pytest.approx(want[0], abs=1e-12), raw
        assert got[1] == pytest.approx(want[1], abs=1e-12), raw
        assert got[2] == want[2], raw


def test_parse_value_rejects_non_finite_and_python_underscores():
    for bad in (
        "",
        "nan",
        "NaN",
        "inf",
        "-inf",
        "Infinity",
        "1_000",
        "1_000 ± 0.1",
        "N/A",
        "OOM",
        "--",
        "abc",
    ):
        assert parse_value(bad) is None, bad


def test_v2_matches_v1_reference_oracle_on_all_240_benchmark_cases():
    """Stage-3 oracle check: v2 matches frozen v1 on all 240 cases (modulo ULP seed & detail sort)."""
    cases = generate(60)
    assert len(cases) == 240
    for i, c in enumerate(cases):
        r1 = v1.diff_tables(v1.read_text(c.a, c.fmt), v1.read_text(c.b, c.fmt)).to_dict()
        r2 = diff_tables(read_text(c.a, c.fmt), read_text(c.b, c.fmt)).to_dict()
        assert r1["key"] == r2["key"], f"case {i}"
        assert r1["metrics"] == r2["metrics"], f"case {i}"
        assert r1["columns"] == r2["columns"], f"case {i}"
        assert r1["rows"] == r2["rows"], f"case {i}"
        assert r1["summary"] == r2["summary"], f"case {i}"
        assert r1["failing"] == r2["failing"], f"case {i}"
        assert [a["code"] for a in r1["audits"]] == [a["code"] for a in r2["audits"]], f"case {i}"
        assert len(r1["cells"]) == len(r2["cells"]), f"case {i}"
        for c1, c2 in zip(r1["cells"], r2["cells"]):
            assert c1["key"] == c2["key"] and c1["metric"] == c2["metric"], f"case {i}"
            assert (
                c1["verdict"] == c2["verdict"]
                and c1["code"] == c2["code"]
                and c1["polarity"] == c2["polarity"]
            ), f"case {i}"
            for fld in ("a", "b", "a_std", "b_std", "delta", "hint"):
                if c1[fld] is None or c2[fld] is None:
                    assert c1[fld] == c2[fld], f"case {i} {fld}"
                else:
                    assert math.isclose(c1[fld], c2[fld], rel_tol=1e-12, abs_tol=1e-12), f"case {i} {fld}"
