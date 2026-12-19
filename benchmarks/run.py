"""Score expdiff against the injected ground truth and measure throughput / peak memory.

python -m benchmarks.run            # accuracy on the full suite + 10k/100k-row throughput
"""

from __future__ import annotations

import argparse
import json
import time
import tracemalloc
from collections import Counter
from pathlib import Path
from typing import Callable, Dict, List, Optional

from benchmarks.generate import LABEL_TO_VERDICT, Case, big_table, generate

RESULTS = Path(__file__).resolve().parent / "results"
ALARM = {"REGRESSED", "ANOMALY"}
MEASURE_ERRORS = {"SCALE", "HW", "MISSING"}


def prf(tp: int, fp: int, fn: int) -> Dict[str, float]:
    p = tp / (tp + fp) if tp + fp else 1.0
    r = tp / (tp + fn) if tp + fn else 1.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f, 4), "tp": tp, "fp": fp, "fn": fn}


def predict(case: Case, engine: Callable, opts) -> Dict[str, object]:
    """Run an engine (callable(a_text, b_text, fmt, opts) -> report dict) and map cells onto truth keys."""
    try:
        rep = engine(case.a, case.b, case.fmt, opts)
    except Exception as e:  # parse failure counts as "nothing detected"
        return {"cells": {}, "hidden": set(), "error": repr(e)}
    cells: Dict[str, str] = {}
    positional = not rep["key"]
    for c in rep["cells"]:
        if positional:
            i = int(c["key"][0])
            if i >= len(case.a_order):
                continue
            k = case.a_order[i]
        else:
            k = "|".join(c["key"])
        cells[f"{k}::{c['metric']}"] = c["verdict"]
    hidden = {"|".join(a["key"]) for a in rep["audits"] if a["code"] == "HIDDEN_REGRESSION"}
    if positional:
        hidden = {case.a_order[int(h)] for h in hidden if h.isdigit() and int(h) < len(case.a_order)}
    return {"cells": cells, "hidden": hidden, "error": None}


def evaluate(
    cases: List[Case], engine: Callable, opts, parse_fn: Optional[Callable] = None
) -> Dict[str, object]:
    reg = Counter()
    meas = Counter()
    alarm = Counter()
    hid = Counter()
    exact = total = 0
    false_gain = non_gain = 0
    noise_alarm = noise_total = 0
    unaligned = 0
    errors = 0
    per_family: Dict[str, Counter] = {}
    for case in cases:
        pred = predict(case, engine, opts)
        errors += pred["error"] is not None
        fam = per_family.setdefault(case.family, Counter())
        for k, lab in case.truth.items():
            v = pred["cells"].get(k)
            if v is None:
                unaligned += 1
            want = LABEL_TO_VERDICT[lab]
            total += 1
            fam["total"] += 1
            if v == want:
                exact += 1
                fam["exact"] += 1
            # regression detection
            is_drop, said_drop = lab == "DROP", v == "REGRESSED"
            reg["tp"] += is_drop and said_drop
            reg["fp"] += (not is_drop) and said_drop
            reg["fn"] += is_drop and not said_drop
            # measurement-error (scale / hardware / missing) detection
            is_me, said_me = lab in MEASURE_ERRORS, v == "ANOMALY"
            meas["tp"] += is_me and said_me
            meas["fp"] += (not is_me) and said_me
            meas["fn"] += is_me and not said_me
            # pipeline gate: anything that should block a merge
            is_al, said_al = (lab == "DROP" or is_me), v in ALARM
            alarm["tp"] += is_al and said_al
            alarm["fp"] += (not is_al) and said_al
            alarm["fn"] += is_al and not said_al
            if lab != "GAIN":
                non_gain += 1
                false_gain += v == "IMPROVED"
            if lab == "NOISE":
                noise_total += 1
                noise_alarm += v in ("IMPROVED", "REGRESSED")
        truth_h = set(case.hidden)
        hid["tp"] += len(truth_h & pred["hidden"])
        hid["fp"] += len(pred["hidden"] - truth_h)
        hid["fn"] += len(truth_h - pred["hidden"])
    out = {
        "cells": total,
        "verdict_accuracy": round(exact / total, 4),
        "regression": prf(reg["tp"], reg["fp"], reg["fn"]),
        "measurement_error": prf(meas["tp"], meas["fp"], meas["fn"]),
        "gate": prf(alarm["tp"], alarm["fp"], alarm["fn"]),
        "hidden_subgroup": prf(hid["tp"], hid["fp"], hid["fn"]),
        "false_gain_rate": round(false_gain / non_gain, 4),
        "noise_false_alarm_rate": round(noise_alarm / noise_total, 4) if noise_total else 0.0,
        "unaligned_cells": unaligned,
        "engine_errors": errors,
        "per_family_accuracy": {f: round(c["exact"] / c["total"], 4) for f, c in sorted(per_family.items())},
    }
    if parse_fn is not None:
        ok = n = 0
        for case in cases:
            for raw, mean, std in case.values:
                n += 1
                v = parse_fn(raw)
                ok += (
                    v is not None
                    and abs(v[0] - mean) < 1e-9
                    and (
                        (std is None and v[1] is None)
                        or (std is not None and v[1] is not None and abs(v[1] - std) < 1e-9)
                    )
                )
        out["parse_accuracy"] = round(ok / n, 4)
        out["parse_cells"] = n
    return out


# --------------------------------------------------------------------------- engines
def current_engine(a: str, b: str, fmt: str, opts):
    from expdiff import diff_tables, read_text

    return diff_tables(read_text(a, fmt), read_text(b, fmt), opts).to_dict()


def throughput(n_rows: int, engine: Callable, opts, repeat: int = 3) -> Dict[str, float]:
    a, b = big_table(n_rows)
    best = float("inf")
    for _ in range(repeat):
        t0 = time.perf_counter()
        engine(a, b, "csv", opts)
        best = min(best, time.perf_counter() - t0)
    tracemalloc.start()
    engine(a, b, "csv", opts)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {
        "rows": n_rows,
        "cells": n_rows * 8,
        "seconds": round(best, 4),
        "rows_per_second": round(n_rows / best),
        "peak_mib": round(peak / 2**20, 2),
        "input_mib": round((len(a) + len(b)) / 2**20, 2),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=60, help="cases per family")
    ap.add_argument("--rows", default="10000,100000")
    ap.add_argument("--out", default=str(RESULTS / "benchmark.json"))
    args = ap.parse_args(argv)
    from expdiff import Options, parse_value

    cases = generate(args.n)
    acc = evaluate(
        cases,
        current_engine,
        Options(),
        lambda s: (lambda v: None if v is None else (v[0], v[1]))(parse_value(s)),
    )
    perf = [throughput(int(r), current_engine, Options()) for r in args.rows.split(",") if r]
    res = {
        "suite": {"cases": len(cases), "families": sorted({c.family for c in cases})},
        "accuracy": acc,
        "throughput": perf,
    }
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
