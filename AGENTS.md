# expdiff Engineering & Architecture Rules

All rules below are enforced automatically by `tests/test_rules.py`, `tests/test_js_parity.py`, and `ruff check`.

## 1. Zero-Dependency, Style & Code-Size Boundaries
- Keep `src/expdiff/` strictly limited to 5 Python modules (`__init__.py`, `__main__.py`, `core.py`, `render.py`, `cli.py`) plus `polarity.json`.
- Runtime code in `src/expdiff/` MUST use the Python 3.9+ standard library exclusively — zero third-party imports (`numpy`, `pandas`, `rich`, etc. are forbidden at runtime).
- Enforce `E501` (`line-length = 110`) across the repository (`src`, `tests`, `scripts`, `benchmarks`); zero lines over 110 characters in `src/expdiff/`.
- Measure code size honestly by lexical code tokens and code characters (via `scripts/loc.py`, invariant to line wrapping): `src/expdiff/` MUST remain no larger than the frozen `v1` reference (`benchmarks/legacy/expdiff_v1/`) in both tokens and code characters.
- Pass `ruff check src tests scripts benchmarks` with zero errors under `target-version = "py39"`.

## 2. Semantic Invariants & Determinism
- `Report.to_dict()` MUST be canonical and bit-for-bit invariant under arbitrary row permutations and column permutations in either table (including raw multi-seed tables, multi-seed-column tables, and row-/column-wise hidden subgroup audits).
- Seed aggregation MUST sort finite values ascending before explicit left-to-right IEEE-754 summation (`for x in xs: total += x`) so Python and JavaScript produce identical floats; never replace with `math.fsum` or order-dependent sums.
- Never average `LEX["hardware"]` columns (e.g., `gpu`, `batch_size`, `bs`) during seed aggregation; preserve them as grouping/audit columns.
- Default noise band MUST remain `noise_k = 2.0` (`±1σ` error bars overlap) across `Options`, `cli.py`, and `space/engine.js`.
- `diff_tables(A, B)` MUST preserve version-swap antisymmetry (`IMPROVED ↔ REGRESSED`, `delta(B, A) == -delta(A, B)`, `SCALE_MISMATCH` symmetric) and reflexivity (`diff_tables(T, T)` is 100% `UNCHANGED` and non-failing).

## 3. Single Source of Truth & Cross-Runtime Parity
- `src/expdiff/polarity.json` is the lexicon source of truth; `LEX_RAW` in `space/engine.js` MUST match `polarity.json` identically.
- `space/engine.js` MUST match `src/expdiff/core.py` with 100% exact JSON equality across all examples, all 240 benchmark cases, and adversarial edge cases (`tests/test_js_parity.py`).
- `space/examples.js` MUST be generated from `examples/` via `python scripts/build_space_examples.py` (never hand-edited out of sync).
- Keep the Okabe–Ito colorblind-safe palette (`#009E73`, `#D55E00`, `#8C8C8C`, `#0072B2`, `#BDBDBD`, `#CC79A7`) synchronized across `src/expdiff/render.py`, `space/engine.js`, `space/style.css`, and `scripts/make_figures.py`.

## 4. CLI, Rendering & Figures
- CLI exit codes MUST follow `0` (ok / pass), `1` (`--fail-on-regression` triggered), `2` (I/O, parse, or usage error).
- Terminal output MUST honor `NO_COLOR`, `--no-color`, `--color`, and non-UTF-8/ASCII streams without raising `UnicodeEncodeError`.
- Publication figures in `figures/` MUST be regenerated from real measured JSONs via `scripts/make_figures.py` at 800 dpi PNG + pure-vector EPS with zero PostScript transparency warnings.

## 5. Agent Rule Sync & Verification Workflow
- Keep `AGENTS.md` and `CLAUDE.md` byte-identical.
- Before finalizing any change, run `ruff check src tests scripts benchmarks` and `pytest -v`.
