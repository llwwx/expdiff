"""Python-vs-JavaScript equivalence tests (runs space/engine.js under Node.js)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from benchmarks.generate import generate
from expdiff import Options, diff_tables, read_path, read_text

ROOT = Path(__file__).resolve().parents[1]
ENGINE_JS = ROOT / "space/engine.js"
EXAMPLES = ROOT / "examples"

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node.js not found in PATH")

_JS_DRIVER = r"""
const eng = require(process.argv[1]);
const chunks = [];
process.stdin.setEncoding("utf8");
process.stdin.on("data", (c) => chunks.push(c));
process.stdin.on("end", () => {
  const items = JSON.parse(chunks.join(""));
  const out = items.map((it) => {
    const ta = eng.readText(it.a, it.fmt || "auto");
    const tb = eng.readText(it.b, it.fmt || "auto");
    return eng.diffTables(ta, tb, it.opts || {}).toDict();
  });
  process.stdout.write(JSON.stringify(out));
});
"""


def _run_js_batch(items: list[dict]) -> list[dict]:
    proc = subprocess.run(
        [NODE, "-e", _JS_DRIVER, str(ENGINE_JS)],
        input=json.dumps(items, ensure_ascii=False),
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=False,
    )
    assert proc.returncode == 0, f"Node driver failed ({proc.returncode}):\n{proc.stderr}"
    return json.loads(proc.stdout)


def test_js_matches_python_on_all_8_examples():
    cases = sorted([p for p in (EXAMPLES / "broken").iterdir() if p.is_dir()] + [EXAMPLES / "healthy"])
    items = []
    expected = []
    for case in cases:
        v1, v2 = next(case.glob("v1.*")), next(case.glob("v2.*"))
        items.append(
            {"a": v1.read_text(encoding="utf-8"), "b": v2.read_text(encoding="utf-8"), "fmt": "auto"}
        )
        expected.append((case.name, diff_tables(read_path(str(v1)), read_path(str(v2))).to_dict()))
    got = _run_js_batch(items)
    for (name, py_rep), js_rep in zip(expected, got):
        assert js_rep == py_rep, f"JS mismatch on example {name}"


def test_js_matches_python_on_all_240_benchmark_cases():
    cases = generate(60)
    items = [{"a": c.a, "b": c.b, "fmt": c.fmt} for c in cases]
    js_reps = _run_js_batch(items)
    for i, (c, js_rep) in enumerate(zip(cases, js_reps)):
        py_rep = diff_tables(read_text(c.a, c.fmt), read_text(c.b, c.fmt)).to_dict()
        assert js_rep == py_rep, f"JS mismatch on benchmark case {i} ({c.family}/{c.fmt})"


def test_js_matches_python_on_adversarial_edge_cases():
    adversarial = [
        # Duplicate keys + ignored notes + BOM
        ("\ufeffmethod,OA,notes\nM,80,a\nM,81,b\nK,90,c\n", "method,OA,notes\nM,85,d\nK,90.5,e\n", "csv", {}),
        # Conflicting header marks ↑ vs ↓
        ("method,Foo ↑\nA,1.0\n", "method,Foo ↓\nA,2.0\n", "csv", {}),
        # Custom options (key, higher, lower, noise_k, min_delta)
        (
            "id,ScoreX,ScoreY\nR1,10.0 ± 0.5,20.0\nR2,15.0 ± 0.2,25.0\n",
            "id,ScoreX,ScoreY\nR1,10.4 ± 0.5,19.0\nR2,16.0 ± 0.2,25.05\n",
            "csv",
            {"key": ["id"], "higher": ["ScoreX"], "lower": ["ScoreY"], "noise_k": 1.5, "min_delta": 0.1},
        ),
        # Two seed columns + numeric hardware column bs
        (
            "method,seed,run,bs,acc,latency\nM,0,1,32,80.1,12.0\nM,1,2,32,80.9,12.2\n",
            "method,run,seed,bs,acc,latency\nM,2,1,64,84.9,8.2\nM,1,0,64,84.1,8.0\n",
            "csv",
            {},
        ),
        # Escaped pipe in Markdown + bold + parens std
        (
            "| Method | Acc ↑ |\n|---|---:|\n| A\\|B | **90.12 (0.35)** |\n",
            "| Method | Acc ↑ |\n|---|---:|\n| A\\|B | 91.50 ± 0.25 |\n",
            "markdown",
            {},
        ),
        # LaTeX multirow, multicolumn, comments, escaped &
        (
            "% header comment\n\\begin{tabular}{lll}\n\\toprule\n"
            "Dataset & Method & \\multicolumn{1}{c}{OA (\\%) $\\uparrow$} \\\\\n\\midrule\n"
            "\\multirow{2}{*}{D1} & A \\& B & $80.12_{\\pm 0.20}$ \\\\\n"
            " & C & 85.00 \\\\\n\\bottomrule\n\\end{tabular}\n",
            "\\begin{tabular}{lll}\n\\toprule\n"
            "Dataset & Method & OA (\\%) $\\uparrow$ \\\\\n\\midrule\n"
            "\\multirow{2}{*}{D1} & A \\& B & $82.40_{\\pm 0.18}$ \\\\\n"
            " & C & 84.90 \\\\\n\\bottomrule\n\\end{tabular}\n",
            "latex",
            {},
        ),
        # Row-wise + column-wise hidden regression with multiple aggregates
        (
            "subset,model,Overall ↑,Small ↑,Large ↑\n"
            "overall,Ours,75.0,60.0,80.0\n"
            "avg,Ours,75.0,60.0,80.0\n"
            "hard,Ours,50.0,45.0,55.0\n",
            "subset,model,Large ↑,Small ↑,Overall ↑\n"
            "hard,Ours,54.0,40.0,44.0\n"
            "avg,Ours,76.0,58.0,75.5\n"
            "overall,Ours,76.0,58.0,76.0\n",
            "csv",
            {},
        ),
        # Single-cell scale mismatch + missing value + quoted CSV comma
        (
            'dataset,method,OA,Latency (ms)\n"Pavia, U",Ours,0.9120,12.5\n"Pavia, U",Base,85.00,10.0\n',
            'dataset,method,OA,Latency (ms)\n"Pavia, U",Ours,91.05,\n"Pavia, U",Base,85.00,10.0\n',
            "csv",
            {},
        ),
    ]
    items = [{"a": a, "b": b, "fmt": fmt, "opts": opts} for a, b, fmt, opts in adversarial]
    js_reps = _run_js_batch(items)
    for i, ((a, b, fmt, opts), js_rep) in enumerate(zip(adversarial, js_reps)):
        py_opts = Options(
            key=opts.get("key"),
            higher=opts.get("higher", ()),
            lower=opts.get("lower", ()),
            noise_k=opts.get("noise_k", 2.0),
            min_delta=opts.get("min_delta", 0.0),
        )
        py_rep = diff_tables(read_text(a, fmt), read_text(b, fmt), py_opts).to_dict()
        assert js_rep == py_rep, f"JS mismatch on adversarial case {i}"
