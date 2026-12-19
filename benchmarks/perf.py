"""Apples-to-apples performance, memory, code-size and accuracy comparison: v0 vs v1 vs v2.

    python -m benchmarks.perf
"""
from __future__ import annotations

import gc
import importlib
import json
import time
import tracemalloc
from pathlib import Path

from benchmarks.generate import big_table, generate
from benchmarks.run import RESULTS, evaluate, throughput
from scripts.loc import count as loc_count

ROOT = Path(__file__).resolve().parents[1]


def _engine(pkg: str):
    mod = importlib.import_module(pkg)

    def run(a, b, fmt, opts):
        return mod.diff_tables(mod.read_text(a, fmt), mod.read_text(b, fmt), opts).to_dict()

    return mod, run


def _engine_no_dict(pkg: str, n_rows: int, repeat: int = 3) -> dict:
    mod = importlib.import_module(pkg)
    a, b = big_table(n_rows)
    opts = mod.Options()
    gc.collect()
    best = float("inf")
    for _ in range(repeat):
        t0 = time.perf_counter()
        mod.diff_tables(mod.read_text(a, "csv"), mod.read_text(b, "csv"), opts)
        best = min(best, time.perf_counter() - t0)
    gc.collect()
    tracemalloc.start()
    mod.diff_tables(mod.read_text(a, "csv"), mod.read_text(b, "csv"), opts)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {
        "rows": n_rows,
        "cells": n_rows * 8,
        "seconds": round(best, 4),
        "rows_per_second": round(n_rows / best),
        "peak_mib": round(peak / 2**20, 2),
    }


def _parse_adapter(mod):
    def fn(s: str):
        v = mod.parse_value(s)
        if v is None:
            return None
        return (v[0], v[1]) if isinstance(v, tuple) else (v.mean, v.std)

    return fn


def main() -> int:
    cases = generate(60)
    out: dict = {"versions": {}}
    specs = [
        ("v0", "benchmarks.legacy.expdiff_v0", ROOT / "benchmarks/legacy/expdiff_v0", [2000, 10000]),
        ("v1", "benchmarks.legacy.expdiff_v1", ROOT / "benchmarks/legacy/expdiff_v1", [2000, 10000]),
        ("v2", "expdiff", ROOT / "src/expdiff", [2000, 10000, 50000, 100000]),
    ]
    for tag, pkg, path, sizes in specs:
        gc.collect()
        mod, run = _engine(pkg)
        acc = evaluate(cases, run, mod.Options(), _parse_adapter(mod))
        tp = []
        for n in sizes:
            gc.collect()
            tp.append(throughput(n, run, mod.Options(), repeat=1 if n >= 50000 else 3))
        core_10k = _engine_no_dict(pkg, 10000, repeat=3)
        loc = loc_count(path)
        out["versions"][tag] = {"loc": loc, "accuracy": acc, "throughput": tp, "core_only_10k": core_10k}
        t10 = next(x for x in tp if x["rows"] == 10000)
        print(
            f"{tag}: mods={loc['modules']} tokens={loc['tokens']:5d} chars={loc['chars']:5d} "
            f"max_len={loc['max_line_len']:3d} acc={acc['verdict_accuracy']:.4f} "
            f"10k_full={t10['seconds']:.4f}s ({t10['peak_mib']} MiB) "
            f"10k_core={core_10k['seconds']:.4f}s ({core_10k['peak_mib']} MiB)",
            flush=True,
        )
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "perf_compare.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
