"""Automated enforcement of every engineering rule declared in AGENTS.md / CLAUDE.md."""

from __future__ import annotations

import ast
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

from expdiff.cli import build_parser
from expdiff.core import Options
from expdiff.render import PALETTE
from scripts.loc import count as loc_count

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "src/expdiff"
REF_V1 = ROOT / "benchmarks/legacy/expdiff_v1"
MAX_LINE_LENGTH = 110


def _is_stdlib_module(name: str) -> bool:
    """Return True if ``name`` is a Python stdlib module (compatible with Python 3.9+)."""
    stdlib_names = getattr(sys, "stdlib_module_names", None)
    if stdlib_names is not None:
        return name in stdlib_names
    if name in sys.builtin_module_names:
        return True
    spec = importlib.util.find_spec(name)
    if spec is None:
        return False
    if spec.origin in ("built-in", "frozen"):
        return True
    if spec.origin is None:
        return False
    origin = Path(spec.origin).resolve()
    if any(part in ("site-packages", "dist-packages") for part in origin.parts):
        return False
    if ROOT in origin.parents:
        return False
    paths = sysconfig.get_paths()
    roots = [Path(paths[k]).resolve() for k in ("stdlib", "platstdlib") if paths.get(k)]
    roots.append(Path(sys.base_prefix).resolve() / "DLLs")
    return any(origin == r or r in origin.parents for r in roots)


def test_rule_package_module_boundary():
    files = {p.name for p in PKG.iterdir() if p.is_file()}
    assert files == {"__init__.py", "__main__.py", "core.py", "render.py", "cli.py", "polarity.json"}


def test_rule_zero_third_party_runtime_imports():
    allowed = {"__future__", "expdiff"}
    for py in sorted(PKG.glob("*.py")):
        tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    assert top in allowed or _is_stdlib_module(top), (
                        f"{py.name} imports non-stdlib module {top!r}"
                    )
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                top = node.module.split(".")[0]
                assert top in allowed or _is_stdlib_module(top), (
                    f"{py.name} imports non-stdlib module {top!r}"
                )


def test_rule_code_size_not_larger_than_v1_and_line_length_bounded():
    """Verify v2 stays smaller than frozen v1 by tokens & chars without line-cramming."""
    cur = loc_count(PKG)
    ref = loc_count(REF_V1)
    assert cur["modules"] == 5
    assert cur["lines_over_110"] == 0, f"Found {cur['lines_over_110']} line(s) > {MAX_LINE_LENGTH} chars"
    assert cur["max_line_len"] <= MAX_LINE_LENGTH
    assert cur["tokens"] <= ref["tokens"], f"tokens {cur['tokens']} > v1 {ref['tokens']}"
    assert cur["chars"] <= ref["chars"], f"code chars {cur['chars']} > v1 {ref['chars']}"


def test_rule_default_noise_k_is_two_everywhere():
    assert Options().noise_k == 2.0
    assert build_parser().parse_args(["a.csv", "b.csv"]).noise_k == 2.0
    js = (ROOT / "space/engine.js").read_text(encoding="utf-8")
    assert "rawOpts.noiseK : 2.0" in js


def test_rule_no_fsum_in_core_for_js_parity():
    src = (PKG / "core.py").read_text(encoding="utf-8")
    assert "fsum" not in src


def test_rule_lexicon_synced_between_python_and_js():
    py_lex = json.loads((PKG / "polarity.json").read_text(encoding="utf-8"))
    node = shutil.which("node")
    if node is None:
        return
    out = subprocess.check_output(
        [
            node,
            "-e",
            "const e = require(process.argv[1]); console.log(JSON.stringify(e.LEX_RAW));",
            str(ROOT / "space/engine.js"),
        ],
        text=True,
        encoding="utf-8",
    )
    assert json.loads(out) == py_lex


def test_rule_okabe_ito_palette_synced():
    expected = {"#009E73", "#D55E00", "#8C8C8C", "#0072B2", "#BDBDBD", "#CC79A7"}
    assert set(PALETTE.values()) == expected
    for rel in ("space/engine.js", "space/style.css"):
        txt = (ROOT / rel).read_text(encoding="utf-8").upper()
        for hx in expected:
            assert hx in txt, f"{hx} missing from {rel}"


def test_rule_space_examples_bundle_up_to_date():
    bundle = (ROOT / "space/examples.js").read_text(encoding="utf-8")
    m = re.search(r"window\.EXPDIFF_EXAMPLES\s*=\s*(\[.*\]);", bundle, re.S)
    assert m is not None
    items = json.loads(m.group(1))
    assert len(items) == 8
    by_id = {it["id"]: it for it in items}
    cases = sorted(
        [p for p in (ROOT / "examples/broken").iterdir() if p.is_dir()] + [ROOT / "examples/healthy"]
    )
    assert set(by_id) == {c.name for c in cases}
    for c in cases:
        v1 = next(c.glob("v1.*")).read_text(encoding="utf-8")
        v2 = next(c.glob("v2.*")).read_text(encoding="utf-8")
        assert by_id[c.name]["a"] == v1 and by_id[c.name]["b"] == v2


def test_rule_agents_and_claude_md_identical():
    assert (ROOT / "AGENTS.md").read_bytes() == (ROOT / "CLAUDE.md").read_bytes()


def test_rule_figures_png_and_eps_present():
    for stem in ("fig1_overview", "fig2_ablation", "fig3_perf_sloc", "fig4_case_heatmaps"):
        png = ROOT / f"figures/{stem}.png"
        eps = ROOT / f"figures/{stem}.eps"
        assert png.is_file() and png.stat().st_size > 100_000, png
        assert eps.is_file() and eps.stat().st_size > 50_000, eps
        raw = png.read_bytes()
        idx = raw.find(b"pHYs")
        assert idx > 0
        x_ppm = int.from_bytes(raw[idx + 4 : idx + 8], "big")
        assert abs(x_ppm - round(800 / 0.0254)) <= 5, f"{png.name} dpi mismatch: {x_ppm} ppm"
    assert (ROOT / "assets/terminal-demo.svg").is_file()
