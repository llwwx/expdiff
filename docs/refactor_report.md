# `expdiff` Stage-3 Refactor, Invariants & Verification Report

All numbers in this report are measured apples-to-apples by `python -m benchmarks.perf` (with explicit `gc.collect()` between versions) and persisted in [`benchmarks/results/perf_compare.json`](../benchmarks/results/perf_compare.json), with code size measured by `python scripts/loc.py` under `ruff` `E501` (`line-length = 110`).

---

## 1. Honest Assessment of Stretch Targets

Earlier exploratory notes referenced two stretch targets for Stage 3 (`100×` speedup and `−50%` code reduction). **Neither stretch target was reached under fair, non-gamed measurement**, and we report the actual numbers plainly:

1. **Speedup (`6.8×` core / `4.0×` full vs. `v1`, not `100×`)**: An early one-off baseline run recorded 56.11 s on 10k rows, which was an unrepresentative outlier; repeated apples-to-apples runs of `v0` and `v1` take 4.04 s and 2.83 s full (3.98 s and 2.31 s core). Against the frozen `v1` reference, `v2` achieves a solid **`6.8×` core diff speedup** (`2.31 s → 0.34 s`) and **`4.0×` full pipeline speedup** (`2.83 s → 0.71 s`) in pure Python stdlib. Reaching `100×` (~0.02–0.03 s for 160,000 composite `±` cells + 80,000 JSON dicts) is beyond pure CPython without native C/Rust extensions.
2. **Code size (`−8.6%` tokens / `−10.1%` chars vs. `v1`, not `−50%`)**: An earlier SLOC count of 498 relied on disabling `E501` and packing up to 329 characters onto single lines. With `E501` (`line-length = 110`) re-enabled and standard `ruff format` applied, `src/expdiff/` has **0 lines over 110 chars** (vs. 26 in `v1`, max 199), **5 modules** (down from 6), **10,767 lexical code tokens** (`−8.6%` vs. `v1`'s 11,776; `−12.7%` vs. `v0`'s 12,332), and **30,572 code characters** (`−10.1%` vs. `v1`'s 34,011).

---

## 2. Code-Size Comparison (Wrapping-Invariant Metrics, `E501` Enabled)

Because raw line counts can be gamed by joining statements onto long lines, [`scripts/loc.py`](../scripts/loc.py) measures lexical code tokens and code characters (excluding comments, whitespace, and docstrings) alongside `lines_over_110` and `max_line_len`:

| Package | Modules | Code Tokens | Code Chars | SLOC | Max Line | Lines >110ch |
|---|---:|---:|---:|---:|---:|---:|
| `v0` (`benchmarks/legacy/expdiff_v0`) | 6 | 12,332 | 35,380 | 1,048 | 199 | 28 |
| `v1` (`benchmarks/legacy/expdiff_v1`, ref) | 6 | 11,776 | 34,011 | 999 | 199 | 26 |
| **`v2` (`src/expdiff`, `ruff format`)** | **5** | **10,767 (−8.6%)** | **30,572 (−10.1%)** | **1,141** | **110** | **0** |

Per-file breakdown (`v1` vs. `v2`):

| Component | `v1` Tokens / Chars | `v2` Tokens / Chars | Delta |
|---|---:|---:|---:|
| Core (`parse.py` + `audit.py` → `core.py`) | 7,375 / 20,539 | **6,556 / 17,823** | **−11.1% tok / −13.2% ch** |
| Renderers (`render.py`) | 3,534 / 9,961 | **3,361 / 9,436** | −4.9% tok / −5.3% ch |
| CLI & glue (`cli.py`, `__init__`, `__main__`) | 867 / 3,511 | **850 / 3,313** | −2.0% tok / −5.6% ch |

---

## 3. Speed, Memory & Scaling

Measured on synthetic 8-metric `mean ± std` CSV pairs (`benchmarks.generate.big_table`) on the same machine (CPython 3.12.16, Windows x64, best of 3 runs at 2k/10k, `gc.collect()` before each measurement):

| Version | 10k Core (`read + diff`) | 10k Full (`+ to_dict`) | Core Peak RAM @10k | Full Peak RAM @10k | 240-Case Acc |
|---|---:|---:|---:|---:|---:|
| `v0` (pre-upgrade) | 3.985 s (2,509 r/s) | 4.040 s (2,476 r/s) | 63.75 MiB | 83.90 MiB | 0.9773 |
| `v1` (reference) | 2.306 s (4,337 r/s) | 2.835 s (3,528 r/s) | 57.18 MiB | 83.90 MiB | 0.9942 |
| **`v2` (current)** | **0.339 s (29,519 r/s)** | **0.709 s (14,103 r/s)** | **51.43 MiB** | **66.19 MiB** | **0.9942** |
| **vs. `v1` reference** | **6.8× faster** | **4.0× faster** | **−10.1%** | **−21.1%** | **Identical** |

### Linear O(N) Scaling of `v2` up to 100,000 Rows (800,000 Cells)

| Rows | Metric Cells | Input Size (MiB) | `v2` Full Wall Time (s) | Throughput (rows/s) | Peak Traced RAM (MiB) |
|---:|---:|---:|---:|---:|---:|
| 2,000 | 16,000 | 0.45 | 0.089 | 22,490 | 13.33 |
| 10,000 | 80,000 | 2.24 | 0.709 | 14,103 | 66.19 |
| 50,000 | 400,000 | 11.29 | 6.986 | 7,157 | 330.46 |
| 100,000 | 800,000 | 22.61 | 14.397 | 6,946 | 661.09 |

### Key Algorithmic & Representation Optimizations

1. **Single-pass column parsing (`_parse_col` + lazy cache)**: `v1` parsed every cell 3× (`infer_key`, `metrics` detection, and main diff loop) and ran `is_missing()` regex cleaning *before* parsing numbers. `v2` tries `parse_value()` first, caches each column once, and reuses cached `None` positions for `OVERHEAD_MISSING`.
2. **ASCII fast path in `parse_value()`**: Plain decimal and `mean ± std` / `mean +- std` cells bypass all 7 regex passes and `clean_cell()` while preserving exact ASCII / non-underscore parity with JavaScript.
3. **Zero-copy row indexing (`_index`)**: Maps canonical keys to integer row indices instead of cloning 20,000 row lists.
4. **Precomputed `subgroup_audit()` short-circuit**: Computes overhead/aggregate sets once per metric (8 items) and checks aggregate row labels over `paired` keys (10k items) instead of re-running regex tokenization on every cell (80k items).
5. **Compact `namedtuple` storage**: `Cell`, `Table`, and `Report` use lightweight `namedtuple` records (and `Cell` drops duplicate `a_raw`/`b_raw` strings). In `v2` full runs, ~42.8 MiB of the 66.2 MiB peak RAM is simply the 80,000 Python `dict` objects materialized inside `Report.to_dict()`.

---

## 4. Four Order-Dependence Invariant Bugs Fixed in `v2`

Comparing `v1` against formal permutation invariants exposed four subtle order-dependence bugs, all fixed in [`src/expdiff/core.py`](../src/expdiff/core.py) and pinned in [`tests/test_properties.py`](../tests/test_properties.py):

1. **Floating-point seed summation depended on row order**: Summing per-seed runs in input order shifted IEEE-754 means by 1 ULP, causing `diff(T, shuffle_rows(T))` to emit spurious non-zero deltas. **Fix**: sort `xs` ascending before explicit left-to-right `total += x` and `ss += (x - mean) ** 2` loops (matching JavaScript bit-for-bit).
2. **Row-wise `subgroup_audit` depended on row order with multiple aggregate labels**: `v1` overwrote earlier aggregate labels when both `overall` and `avg` appeared. **Fix**: iterate `sorted(agg_labs)` independently and emit deterministic audits per aggregate label.
3. **Column-wise `subgroup_audit` detail text followed column order**: `detail` interpolated `c.metric` in input column order (`"small, large"` vs. `"large, small"`). **Fix**: sort both `aggregate` and `regressed` names before formatting `detail`.
4. **First-wins `seed_column()` depended on column order**: With two seed-like columns (e.g., `seed` and `run`), `v1` dropped only the first column found. **Fix**: drop all `LEX["seed"]` columns symmetrically.

Additional edge-case hardening fixed in `v2`:
- Exclude `LEX["hardware"]` columns (such as numeric `bs` / `batch_size`) from seed averaging so hardware labels stay intact as grouping/audit metadata.
- Prevent column-name deduplication collisions when headers contain both `A` and `A.1` followed by another `A`.

---

## 5. Verification Matrix

| Test Suite | Coverage | Result |
|---|---|---|
| [`tests/test_examples.py`](../tests/test_examples.py) | 8 hand-verified examples (7 broken + 1 healthy) | **8/8 PASS** |
| [`tests/test_properties.py`](../tests/test_properties.py) | Reflexivity, row/column permutation invariance (incl. seeds & 2 seed cols), 5-format equivalence, A↔B swap antisymmetry, scale-conflict bounds, noise monotonicity, composite cell decorations, 240-case `v1`↔`v2` oracle equivalence | **12/12 PASS** |
| [`tests/test_cli_and_render.py`](../tests/test_cli_and_render.py) | CLI exit codes `0`/`1`/`2`, stdin `-`, overrides, `--only`, `NO_COLOR`, pure-ASCII fallback, all 5 renderers across all 8 examples, XML-valid SVG, LaTeX booktabs, BOM/escaped pipes/duplicate keys/numeric hardware in seed JSONL | **6/6 PASS** |
| [`tests/test_js_parity.py`](../tests/test_js_parity.py) | Node.js execution of `space/engine.js` vs. Python `expdiff` across 8 examples + 240 benchmark cases + 8 adversarial cases (**256/256 exact JSON equality**) | **3/3 PASS** |
| [`tests/test_rules.py`](../tests/test_rules.py) | Automated enforcement of `AGENTS.md` / `CLAUDE.md` rules (stdlib-only AST scan, module boundary, `v2 <= v1` tokens & chars with `0` lines >110 chars, palette & lexicon sync, `AGENTS.md == CLAUDE.md`, 800 dpi PNG + EPS checks) | **10/10 PASS** |

See [`figures/fig3_perf_sloc.png`](../figures/fig3_perf_sloc.png) for runtime, scaling, and wrapping-invariant code-size visuals.
