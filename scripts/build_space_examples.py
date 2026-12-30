"""Bundle examples/ into space/examples.js so the offline static demo shares a single source of truth."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
OUT = ROOT / "space/examples.js"

LABELS = {
    "01_scale_mismatch": ("01 Scale Mismatch", "0–1 vs 0–100%", "broken"),
    "02_polarity_trap": ("02 Polarity Trap", "RMSE ↑ is bad", "broken"),
    "03_reorder_pm": ("03 Reorder & ±", "Permuted CSV", "broken"),
    "04_seed_noise": ("04 Seed Noise", "+0.04 inside ±0.65", "broken"),
    "05_hidden_subgroup": ("05 Hidden Subgroup", "Hard −8.5 masked", "broken"),
    "06_unfair_overhead": ("06 Unfair Overhead", "GPU & missing cost", "broken"),
    "07_raw_seed_runs": ("07 Raw Seed JSONL", "5-seed aggregation", "broken"),
    "09_incomplete_run": ("09 Incomplete Run", "Test & RMSE omitted", "broken"),
    "healthy": ("08 Healthy LaTeX", "Clean booktabs diff", "healthy"),
}


def build() -> str:
    cases = sorted(
        [p for p in (EXAMPLES / "broken").iterdir() if p.is_dir()] + [EXAMPLES / "healthy"],
        key=lambda p: "08" if p.name == "healthy" else p.name,
    )
    items = []
    for case in cases:
        exp = json.loads((case / "expected.json").read_text(encoding="utf-8"))
        v1 = next(case.glob("v1.*"))
        v2 = next(case.glob("v2.*"))
        title, tag, kind = LABELS[case.name]
        items.append(
            {
                "id": case.name,
                "title": title,
                "tag": tag,
                "kind": kind,
                "story": exp["story"],
                "fileA": v1.name,
                "fileB": v2.name,
                "a": v1.read_text(encoding="utf-8"),
                "b": v2.read_text(encoding="utf-8"),
            }
        )
    js = "// Auto-generated from examples/ by scripts/build_space_examples.py — do not edit by hand.\n"
    js += "window.EXPDIFF_EXAMPLES = " + json.dumps(items, ensure_ascii=False, indent=2) + ";\n"
    with OUT.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(js)
    return js


if __name__ == "__main__":
    build()
    print(f"Wrote {OUT}")
