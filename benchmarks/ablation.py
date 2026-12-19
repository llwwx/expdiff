"""Module- and branch-level ablation of the expdiff audit engine on the injected-truth suite.

    python -m benchmarks.ablation              # pre-upgrade engine (v0) and current engine, same cases

Each row removes or degrades one mechanism under identical cases, seeds and scoring.
"""

from __future__ import annotations

import argparse
import contextlib
import dataclasses
import importlib
import json
from pathlib import Path

from benchmarks.generate import generate
from benchmarks.run import RESULTS, evaluate

ENGINES = {"v0": "benchmarks.legacy.expdiff_v0", "current": "benchmarks.legacy.expdiff_v1"}


def engine_for(pkg: str):
    mod = importlib.import_module(pkg)

    def run(a, b, fmt, opts):
        return mod.diff_tables(mod.read_text(a, fmt), mod.read_text(b, fmt), opts).to_dict()

    return mod, run


@contextlib.contextmanager
def patched(module, **attrs):
    old = {k: getattr(module, k) for k in attrs}
    for k, v in attrs.items():
        setattr(module, k, v)
    try:
        yield
    finally:
        for k, v in old.items():
            setattr(module, k, v)


def v0_branches(A):
    """Branch-level variants of the pre-upgrade heuristics."""
    orig_scale = A.scale_conflict

    def ratio_ok(sa, pairs):
        ratios = sorted(
            abs(y.mean / x.mean) if sa == "unit" else abs(x.mean / y.mean)
            for x, y in pairs
            if x.mean and y.mean
        )
        return bool(ratios) and 50.0 <= ratios[len(ratios) // 2] <= 200.0

    def routes(keep):
        def f(name, va, vb, pairs):
            sa, sb = A.column_scale(va), A.column_scale(vb)
            if {sa, sb} != {"unit", "pct"}:
                return False
            hits = {
                "pctsign": any(v.unit == "%" for v in va + vb),
                "lexicon": A.lex_match(name, "bounded"),
                "ratio": ratio_ok(sa, pairs),
            }
            return any(hits[r] for r in keep)

        return f

    orig_pol = A.polarity_of

    def pol_fullname_only(name, marks, opts):
        c = A.canon(name)
        if c in marks:
            return marks[c]
        hi, lo = c in A.LEX["higher"], c in A.LEX["lower"]
        return 1 if hi and not lo else -1 if lo and not hi else 0

    def key_nonnumeric_only(a, b, opts):
        ca, cb = [A.canon(h) for h in a.header], [A.canon(h) for h in b.header]
        common = [c for c in ca if c in cb]
        keys = [
            c
            for c in common
            if not (A.column_is_numeric(a, ca.index(c), opts) and A.column_is_numeric(b, cb.index(c), opts))
        ]
        return sorted(keys or common[:1], key=A._key_rank)

    orig_sub = A.subgroup_audit

    def sub_rows_only(cells, key):
        col = {json.dumps(x, sort_keys=True) for x in orig_sub(cells, [])}
        return [x for x in orig_sub(cells, key) if json.dumps(x, sort_keys=True) not in col]

    return {
        "scale guard: % sign route only": {"scale_conflict": routes({"pctsign"})},
        "scale guard: bounded-lexicon route only": {"scale_conflict": routes({"lexicon"})},
        "scale guard: paired-ratio route only": {"scale_conflict": routes({"ratio"})},
        "scale guard: all three routes (v0)": {"scale_conflict": orig_scale},
        "polarity: full-name lexicon only": {"polarity_of": pol_fullname_only},
        "polarity: ignore header marks": {"polarity_of": lambda n, m, o: orig_pol(n, {}, o)},
        "polarity: header marks only": {"polarity_of": lambda n, m, o: m.get(A.canon(n), 0)},
        "key: non-numeric columns only": {"infer_key": key_nonnumeric_only},
        "key: first column only": {"infer_key": lambda a, b, o: [A.canon(a.header[0])]},
        "subgroup: column route only": {"subgroup_audit": lambda cells, key: orig_sub(cells, [])},
        "subgroup: row route only": {"subgroup_audit": sub_rows_only},
    }


def current_branches(A):
    """Branch checks for the upgraded engine: does each upgrade earn its place?"""
    orig_sub = A.subgroup_audit

    def sub_with_cost_columns(cells, key):
        saved = A.lex_match

        def lm(name, group):
            return False if group == "overhead" else saved(name, group)

        A.lex_match = lm
        try:
            return orig_sub(cells, key)
        finally:
            A.lex_match = saved

    def unit_mismatch_judge():
        orig = A.judge

        def j(a, b, pol, opts):
            if a.unit and b.unit and a.unit != b.unit:
                return "ANOMALY", None
            return orig(a, b, pol, opts)

        return j

    return {
        "subgroup: cost columns counted as subgroups (v0 bug)": {"subgroup_audit": sub_with_cost_columns},
        "re-add unit-suffix mismatch check": {"judge": unit_mismatch_judge()},
    }


MODULES = {
    "full model": {},
    "M1 semantic alignment off (row position)": {"align_by_key": False},
    "M1 composite cells off (float() only)": {"rich_cells": False},
    "M1 seed aggregation off": {"aggregate_seeds": False},
    "M1 all off": {"align_by_key": False, "rich_cells": False, "aggregate_seeds": False},
    "M2 polarity off (naive v2-v1 sign)": {"use_polarity": False},
    "M2 scale guard off": {"check_scale": False},
    "M2 all off": {"use_polarity": False, "check_scale": False},
    "M3 noise band off": {"use_noise": False},
    "M4 overhead audit off": {"audit_overhead": False},
    "M4 subgroup audit off": {"audit_subgroup": False},
    "M4 all off": {"audit_overhead": False, "audit_subgroup": False},
}

KEYS = [
    "verdict_accuracy",
    "gate",
    "regression",
    "measurement_error",
    "hidden_subgroup",
    "false_gain_rate",
    "noise_false_alarm_rate",
    "unaligned_cells",
    "engine_errors",
    "per_family_accuracy",
]


def slim(r):
    out = {k: r[k] for k in KEYS if k in r}
    for k in ("gate", "regression", "measurement_error", "hidden_subgroup"):
        out[k] = {m: r[k][m] for m in ("precision", "recall", "f1")}
    return out


def line(name, r):
    print(
        f"{name:52s} acc={r['verdict_accuracy']:.4f} gate={r['gate']['f1']:.4f} "
        f"reg={r['regression']['f1']:.4f} "
        f"meas={r['measurement_error']['f1']:.4f} hid={r['hidden_subgroup']['f1']:.4f} "
        f"fgain={r['false_gain_rate']:.4f} noiseFA={r['noise_false_alarm_rate']:.4f}",
        flush=True,
    )


def run(tag: str, n: int):
    A, engine = engine_for(ENGINES[tag])
    audit = importlib.import_module(ENGINES[tag] + ".audit")
    cases = generate(n)
    base = A.Options()
    res = {"engine": tag, "cases": len(cases), "modules": {}, "noise": {}, "branches": {}}
    print(f"== engine {tag}")
    for name, kw in MODULES.items():
        r = evaluate(cases, engine, dataclasses.replace(base, **kw))
        res["modules"][name] = slim(r)
        line(name, r)
    sweep = [("std", k) for k in (0.5, 1.0, 1.5, 2.0, 2.5, 3.0)]
    if tag == "v0":
        sweep.append(("welch", 1.0))
    for mode, k in sweep:
        kw = {"noise_k": k} if tag != "v0" else {"noise_k": k, "noise_mode": mode}
        r = evaluate(cases, engine, dataclasses.replace(base, **kw))
        res["noise"][f"{mode} k={k}"] = slim(r)
        line(f"noise {mode} k={k}", r)
    branches = v0_branches(audit) if tag == "v0" else current_branches(audit)
    for name, attrs in branches.items():
        with patched(audit, **attrs):
            r = evaluate(cases, engine, base)
        res["branches"][name] = slim(r)
        line(name, r)
    if tag == "current":
        res["parse_accuracy"] = {
            "composite parser": _parse_acc(cases, _rich),
            "float() only": _parse_acc(cases, _naive),
        }
    return res


def _rich(s):
    from expdiff import parse_value

    v = parse_value(s)
    return None if v is None else (v[0], v[1])


def _naive(s):
    try:
        return (float(s.strip()), None)
    except ValueError:
        return None


def _parse_acc(cases, fn):
    ok = n = 0
    for case in cases:
        for raw, mean, std in case.values:
            n += 1
            v = fn(raw)
            ok += (
                v is not None
                and abs(v[0] - mean) < 1e-9
                and (
                    (std is None and v[1] is None)
                    or (std is not None and v[1] is not None and abs(v[1] - std) < 1e-9)
                )
            )
    return {"accuracy": round(ok / n, 4), "cells": n}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--engines", default="v0,current")
    ap.add_argument("--out", default=str(RESULTS / "ablation.json"))
    args = ap.parse_args(argv)
    res = {tag: run(tag, args.n) for tag in args.engines.split(",")}
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
