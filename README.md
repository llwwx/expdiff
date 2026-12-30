<div align="center">

<img src="assets/banner.svg" width="100%" alt="expdiff · Did the score change, or just the unit?">

**English** · [简体中文](README.zh-CN.md) · [CI](https://github.com/llwwx/expdiff/actions/workflows/ci.yml) · [License](LICENSE)

**Compare experiment tables by key. Separate scale mismatches, missing rows and noisy deltas from real regressions.**

</div>

**One minute · Did the new run drop a test set?** In this [baseline](examples/broken/09_incomplete_run/v1.csv) and [candidate](examples/broken/09_incomplete_run/v2.csv), validation accuracy improves from 0.80 to 0.83. The test row and RMSE column disappear. From a checkout with Python 3.9+, run

```bash
python -m pip install .
expdiff examples/broken/09_incomplete_run/v1.csv examples/broken/09_incomplete_run/v2.csv --key dataset --require-baseline
```

```text
expdiff: error: incomplete baseline: 1 row(s) [["Test"]], 1 column(s) ["rmse"]
```

`--require-baseline` checks aligned row keys and column names before writing any reports. Missing entries exit `2`. New keys and columns are fine. Use `--key` for a stable identity. This check does not count individual seeds or validate every value. Pair it with `--fail-on-regression` to check the remaining metrics too. In the [offline demo](space/index.html), choose **09 Incomplete Run** and enable **Require baseline**.

**Earlier interface** · [Download demo · 34.4 s · 1080p · 3.3 MB](https://github.com/llwwx/expdiff/releases/download/demo-20261230/expdiff-demo.mp4) · [Bilingual captions](https://github.com/llwwx/expdiff/releases/download/demo-20261230/expdiff-demo.vtt) · [Actual export `expdiff.json`](https://github.com/llwwx/expdiff/releases/download/demo-20261230/expdiff.json) · [Release](https://github.com/llwwx/expdiff/releases/tag/demo-20261230)

<a href="https://github.com/llwwx/expdiff/releases/tag/demo-20261230"><img src="assets/preview.webp" alt="Did a score improve because the test set went missing?" width="880"></a>

Open [assets/watch.html](assets/watch.html) in your local copy to play by chapter or watch a downloaded MP4 offline.

<div align="center">

[Why expdiff?](#why-expdiff) · [Quick start](#quick-start) · [Reading the result](#reading-the-result) · [Input, output and exit codes](#input-output-and-exit-codes) · [Release checks](#release-checks)

</div>

## Why expdiff?


Line-based `git diff` and naive `v2 - v1` scripts fail silently on real scientific tables:

| Failure Mode (see [`examples/broken/`](examples/broken/)) | Raw Snippet (`A → B`) | Naive `git` / `v2 − v1` | `expdiff` Verdict & Audit |
|---|---|---|---|
| **01 Scale mismatch** | `OA`: `0.8942 → 89.10` | False `+88.21` gain | `ANOMALY` · `SCALE_MISMATCH` (`x100? -0.32`) |
| **02 Polarity trap** | `RMSE`: `2.104 → 2.391` | False `+0.287` gain | `REGRESSED` (`RMSE ↓` polarity inferred) |
| **03 Reorder & `±`** | Rows reversed, cols permuted, `±` → `+-` | 100% lines flagged | Exact key alignment, only `Ours` changed (`+0.92 mIoU`) |
| **04 Seed noise** | `Acc`: `94.12±0.65 → 94.16±0.65` | False `+0.04` gain | `NOISE` (`|+0.04| ≤ 2.0 × pooled σ = 1.30`) |
| **05 Hidden subgroup** | `Overall +0.80`, `Hard −8.50` | Looks improved overall | `HIDDEN_REGRESSION` (CI gate **FAIL**) |
| **06 Unfair overhead** | `Latency`: `18.4 (V100) → 11.2 (A100)` | False `−39%` speedup | `ANOMALY` · `HARDWARE_CHANGED` + `OVERHEAD_MISSING` |
| **07 Raw seed logs** | 5-seed `JSONL` per `(task, method)` | Unaligned raw rows | Order-invariant `mean ± sample std` aggregation |

---

<p align="center">
  <img src="assets/concept.svg" width="960" alt="Read the units before subtracting the scores">
</p>

## Quick start

Python 3.9 or later. Install from the source checkout and audit a bundled failure case:

```bash
git clone https://github.com/llwwx/expdiff.git
cd expdiff
python -m pip install .
expdiff examples/broken/01_scale_mismatch/v1.csv examples/broken/01_scale_mismatch/v2.csv --fail-on-regression --no-color
```

Actual output excerpt:

```text
= unchanged 4  ! anomaly 8
! SCALE_MISMATCH: oa: 4 cell(s) mix a [0,1] ratio with a [0,100] percentage
! SCALE_MISMATCH: aa: 4 cell(s) mix a [0,1] ratio with a [0,100] percentage
```

Exit code `1` is expected. OA and AA mix different scales; these are anomalies, not genuine gains. Verify a healthy comparison that exits `0`:

```bash
expdiff examples/healthy/v1.tex examples/healthy/v2.tex --fail-on-regression --no-color
```

For your own files: `expdiff old.csv new.csv --key dataset,method --fail-on-regression`. Add `--json` for a complete machine-readable report. Run the bundled commands from the checkout; open the offline demo locally to use it in a browser.

<p align="center">
  <img src="assets/demo.svg" width="960" alt="examples/broken/01_scale_mismatch · CSV">
</p>

The terminal view runs in `examples/broken/01_scale_mismatch/`. [Ablation report](docs/ablation_report.md) · [Refactor report](docs/refactor_report.md) · [Offline demo](space/index.html)

## Reading the result

Both OA and AA switch from ratios to percentages in four rows. Unchanged Kappa values confirm that a blanket multiplication of the whole table would damage valid columns.

```python
from expdiff import diff_tables, read_path

folder = "examples/broken/01_scale_mismatch/"
report = diff_tables(read_path(folder + "v1.csv"), read_path(folder + "v2.csv"))
anomalies = [c for c in report.to_dict()["cells"] if c["code"] == "SCALE_MISMATCH"]
assert len(anomalies) == 8 and all(c["delta"] is None for c in anomalies)
```

After installing the package, this command can gate a CI job.

```bash
expdiff examples/healthy/v1.tex examples/healthy/v2.tex --fail-on-regression --no-color
```

## Input, output and exit codes

| Item | Contract |
| --- | --- |
| `--key` | Comma-separated identity columns. Use one `-` input at most for stdin. |
| `--higher` / `--lower` | Override direction for ambiguous metrics. |
| `--noise-k` / `--min-delta` | Both thresholds must be finite and nonnegative. |
| `--json` | Without a path the report goes to stdout. Keep all report paths distinct. |

`0` completed · `1` regression or anomaly with `--fail-on-regression` · `2` usage or file error.

Selected fields from the example report

```json
{"schema":"expdiff/1","key":["dataset","method"],"failing":true}
```

## Architecture & Capabilities

<p align="center">
  <img src="figures/fig1_overview.png" alt="expdiff architecture and six failure modes" width="100%"/>
</p>

- **Zero Runtime Dependencies**: Pure Python 3.9+ standard library (5 modules, strictly E501 ≤ 110 chars). Runs cleanly on air-gapped HPC nodes, laptops, and CI runners.
- **5 Input Formats (Auto-Sniffed)**: `CSV`, `TSV`, `JSONL` (including raw per-seed logs), `Markdown` pipe tables, and `LaTeX` `tabular`/`booktabs` (handles `\multirow`, `\multicolumn`, `\mathbf`, `\textbf`, `_{\pm ...}`, `%`, `*`, `†`, `**bold**`, `(std)`, `+-`, `+/-`).
- **5 Output Formats + CI Gate**:
  - Colorblind-safe **ANSI terminal table** (Okabe–Ito palette, automatic `NO_COLOR` & pure-ASCII fallback)
  - **Markdown** PR summary (`--md`)
  - Publication-ready **LaTeX `booktabs`** with best-bold / second-underline ranking and colored superscript deltas (`--latex`)
  - **SVG** diverging heatmap (`--svg`)
  - Canonical order-invariant **JSON (`expdiff/1`)** (`--json`)
  - **`--fail-on-regression`** exits with code `1` on any `REGRESSED`, `ANOMALY`, `SCALE_MISMATCH`, `HIDDEN_REGRESSION`, or `DUPLICATE_KEY` (`2` on input/usage error).
- **Offline Interactive Web Demo ([`space/index.html`](space/index.html))**: Line-for-line zero-dependency JavaScript port ([`space/engine.js`](space/engine.js)) verified for exact JSON equality with Python across the example, benchmark and adversarial fixtures ([`tests/test_js_parity.py`](tests/test_js_parity.py)).

---

## More workflows

```bash
# Enforce CI regression gate (exits 1 on regression / anomaly / hidden drop)
expdiff examples/broken/05_hidden_subgroup/v1.csv examples/broken/05_hidden_subgroup/v2.csv --fail-on-regression

# Diff raw multi-seed JSONL logs into mean ± std automatically
expdiff examples/broken/07_raw_seed_runs/v1.jsonl examples/broken/07_raw_seed_runs/v2.jsonl

# Diff two LaTeX booktabs tables and export Markdown + updated LaTeX + SVG + JSON
expdiff examples/healthy/v1.tex examples/healthy/v2.tex \
  --md summary.md --latex diff.tex --svg diff.svg --json report.json

# With your own old.csv / new.csv: stdin, metric direction, and regression filter
cat old.csv | expdiff - new.csv --format csv --higher custom_score --lower latency --only regressed
```

### CLI Options

| Flag | Default | Purpose |
|---|---|---|
| `--key COLS` | auto-inferred | Comma-separated primary key columns |
| `--format FMT` | `auto` | `auto`, `csv`, `tsv`, `jsonl`, `markdown`, `latex` |
| `--higher / --lower COLS` | header `↑↓` / lexicon | Override metric directionality |
| `--noise-k FLOAT` | `2.0` | Noise band `|Δ| ≤ k · √((σ_A² + σ_B²)/2)` (`k=2.0`: `±1σ` error bars overlap) |
| `--min-delta FLOAT` | `0.0` | Treat `|Δ| ≤ min-delta` as `NOISE` |
| `--only MODE` | `all` | Filter terminal table to `all`, `changed`, or `regressed` |
| `--json [PATH]` / `--md` / `--latex` / `--svg` | — | Export reports (`--json` without path writes JSON to stdout) |
| `--require-baseline` | off | Exit `2` before output if an aligned baseline row or column is missing. Diagnostics preview up to three of each. |
| `--fail-on-regression` | off | Exit `1` when failing verdicts or critical audits are present |
| `--color {auto,always,never}` / `--no-color` | `auto` | Respects `NO_COLOR` and TTY detection automatically |

Report paths must differ from both input tables and each other. Use exactly one `-` report destination to pipe a clean export without the terminal table; invalid thresholds or failed exports return exit code `2`. JSON redirected to a legacy ASCII terminal preserves Unicode with JSON escapes.

---

## Offline Static Web Demo

Open [`space/index.html`](space/index.html) directly in any modern browser (no server, no bundler, no network calls):

- One-click presets for all 9 bundled examples, including **09 Incomplete Run**
- Live paste or file upload for CSV / TSV / JSONL / Markdown / LaTeX with Swap `A ↔ B`
- Interactive controls for key columns, polarity overrides, noise-band slider (`k`), and filters
- Instant Diff Matrix, SVG Heatmap, LaTeX (`booktabs`), Markdown, and JSON (`expdiff/1`) tabs with copy & download

---

## Empirical Validation & Refactor Results

The numbers below are the recorded historical benchmark snapshots. Recent CLI safety fixes were not re-timed and these measurements must not be interpreted as newly measured current-HEAD code size or timing.

All evaluations run on a deterministic 240-case injected-truth benchmark (**8,210 paired cells** across four table families: remote sensing `rs`, segmentation ablation `seg`, raw multi-seed `seed`, and decorated LaTeX/Markdown `paper`; reproducible via `python -m benchmarks.ablation` and `python -m benchmarks.perf`).

### 1. Evidence-Driven Ablation Upgrades ([`docs/ablation_report.md`](docs/ablation_report.md))

<p align="center">
  <img src="figures/fig2_ablation.png" alt="Module ablation, noise band sweep, and before/after upgrade results" width="100%"/>
</p>

| Metric (240 cases, 8,210 cells) | Before (`v0`) | After (`v1` / `v2`) | Upgrade Driver |
|---|---:|---:|---|
| Verdict accuracy | 0.9773 | **0.9942** | Pooled-σ `k = 2.0` + per-cell scale guard |
| CI Gate F1 | 0.9796 | **0.9938** | Reduced noise & cost-column false alarms |
| Measurement-error F1 | 0.9817 | **1.0000** | Per-cell paired-ratio check catches single pasted fractions |
| Hidden-subgroup F1 | 0.8191 | **1.0000** | Exclude overhead/cost columns from subgroup candidates |
| Noise false-alarm rate | 12.77% | **2.45%** | `k = 2.0` (`±1σ` overlap) beats Welch t-test (`0.9903` acc) |
| False-gain rate | 1.54% | **0.27%** | Combined upgrades |

### 2. Stage-3 Refactor: Runtime, Memory & Honest Code Size ([`docs/refactor_report.md`](docs/refactor_report.md))

<p align="center">
  <img src="figures/fig3_perf_sloc.png" alt="10k-row runtime v0 vs v1 vs v2, linear scaling to 100k rows, and token-based code size" width="100%"/>
</p>

| Version | Modules | Code Tokens | Code Chars | Lines >110ch | 240-Case Acc | 10k Core (`diff`) | 10k Full (`+to_dict`) | Peak RAM @10k (Core / Full) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `v0` (pre-upgrade) | 6 | 12,332 | 35,380 | 28 | 0.9773 | 3.98 s | 4.04 s | 63.8 / 83.9 MiB |
| `v1` (reference) | 6 | 11,776 | 34,011 | 26 | 0.9942 | 2.31 s | 2.83 s | 57.2 / 83.9 MiB |
| **`v2` (benchmark snapshot)** | **5** | **10,767 (−8.6%)** | **30,572 (−10.1%)** | **0** | **0.9942** | **0.34 s (6.8× vs v1)** | **0.71 s (4.0× vs v1)** | **51.4 / 66.2 MiB (−21.1%)** |

*(Code size is reported by lexical tokens and code characters under strict `E501` ≤ 110 chars, which cannot be gamed by line-cramming. See [`docs/refactor_report.md`](docs/refactor_report.md) for a candid breakdown of stretch targets vs. measured pure-Python limits.)*

### 3. Live Audited Case Heatmaps

<p align="center">
  <img src="figures/fig4_case_heatmaps.png" alt="Four audited example heatmaps from examples/" width="100%"/>
</p>

---

## Repository Layout

```text
expdiff/
├── src/expdiff/           # Zero-dependency runtime package (5 modules, E501 <= 110)
│   ├── core.py            # Parsers, seed aggregation, alignment, audits, canonical Report
│   ├── render.py          # Terminal ANSI/ASCII, Markdown, LaTeX booktabs, SVG, JSON
│   ├── cli.py             # CLI entry point & exit-code contract
│   ├── polarity.json      # Metric direction, overhead, hardware, seed & aggregate lexicon
│   ├── __init__.py        # Public API exports
│   └── __main__.py        # `python -m expdiff` entry point
├── space/                 # Offline static web demo (HTML/CSS/JS, tested Python parity)
├── examples/              # 8 diagnostic cases and 1 healthy LaTeX pair, each with expected.json
├── benchmarks/            # Deterministic 240-case generator, ablation, perf & v0/v1 oracles
├── tests/                 # Example contracts, Hypothesis invariants, CLI, JS parity & rule checks
├── scripts/               # Code-size counter, space example bundler, 800 dpi PNG + EPS generator
├── figures/               # Publication figures (800 dpi PNG + pure-vector EPS)
├── docs/                  # Ablation report & Stage-3 refactor report
├── .github/workflows/     # Multi-OS Python + Node.js CI workflow
├── AGENTS.md / CLAUDE.md  # Automated engineering rules (verified by tests/test_rules.py)
└── 补充声明.txt            # Reproducibility, reference-style & scope declaration
```

## Development & Verification

```bash
# Run full lint (with E501) + test suite (examples, Hypothesis, v1 oracle, Node JS parity, rules)
ruff check src tests scripts benchmarks
pytest -v

# Re-run benchmarks and regenerate figures / space bundle
python -m benchmarks.ablation
python -m benchmarks.perf
python scripts/build_space_examples.py
python scripts/make_figures.py
```

## Scope & contribution

- Noise-band rules flag differences for investigation. They do not replace a formal significance test, prove experimental fairness, or certify absence of leakage.
- If automatic alignment is ambiguous, supply explicit `--key` and metric directions. Unit/scale and hardware diagnostics report evidence rather than rewriting your results.
- Report reproducible cases on [GitHub Issues](https://github.com/llwwx/expdiff/issues) with two minimized non-sensitive tables, the command, expected result and actual JSON. Core changes must satisfy the reproducibility, Python/JS parity, and stdlib-only constraints in [AGENTS.md](AGENTS.md).

## Release checks

<img src="assets/badges.svg" alt="expdiff 0.1.0 · Python · stdlib · Ruff">

Run from a fresh checkout in an isolated environment. See the [workflow](.github/workflows/ci.yml) for the full platform matrix.

Install Node.js for the browser parity tests.

```bash
python -m pip install ".[test]" build "ruff==0.17.8"
ruff check .
ruff format --check .
python -m pytest -v
python -m build
python tools/check_release.py dist
```

## License

See [LICENSE](LICENSE) for the MIT terms and [the reproducibility notes](补充声明.txt) for the environment, benchmark references, figures and scope.
