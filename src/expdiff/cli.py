"""Command-line entry point: expdiff OLD NEW [options]."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from .core import Options, diff_tables, read_path, read_text
from .render import render_json, render_latex, render_markdown, render_svg, render_terminal, use_color

EXIT_OK, EXIT_FAIL, EXIT_USAGE = 0, 1, 2


def _csv_list(s: Optional[str]) -> List[str]:
    return [x.strip() for x in (s or "").split(",") if x.strip()]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="expdiff",
        description="Align two versions of an experiment results table and audit every metric change.",
    )
    p.add_argument("old", help="baseline table (.csv .tsv .jsonl .md .tex, or - for stdin)")
    p.add_argument("new", help="new table")
    p.add_argument("--key", help="comma-separated key columns (default: inferred)")
    p.add_argument("--format", default="auto", choices=["auto", "csv", "tsv", "jsonl", "markdown", "latex"])
    p.add_argument("--higher", help="metrics where higher is better")
    p.add_argument("--lower", help="metrics where lower is better")
    p.add_argument("--noise-k", type=float, default=2.0, help="noise band = k * pooled std (default 2.0)")
    p.add_argument("--min-delta", type=float, default=0.0, help="|delta| at or below this is NOISE")
    p.add_argument("--only", choices=["all", "changed", "regressed"], default="all", help="row/column filter")
    p.add_argument(
        "--json", nargs="?", const="-", metavar="PATH", help="write JSON audit report (- = stdout)"
    )
    p.add_argument("--md", metavar="PATH", help="write Markdown summary")
    p.add_argument("--latex", metavar="PATH", help="write booktabs LaTeX table")
    p.add_argument("--svg", metavar="PATH", help="write SVG heat matrix")
    p.add_argument(
        "--fail-on-regression",
        action="store_true",
        help="exit 1 when a regression, anomaly or hidden regression is found",
    )
    p.add_argument(
        "--require-baseline",
        action="store_true",
        help="reject missing baseline row keys or columns before writing reports (exit 2)",
    )
    p.add_argument("--color", choices=["auto", "always", "never"], default="auto")
    p.add_argument("--no-color", action="store_true", help="same as --color never")
    p.add_argument("--version", action="version", version=f"expdiff {__version__}")
    return p


def _load(path: str, fmt: str):
    if path == "-":
        return read_text(sys.stdin.read(), fmt, "<stdin>")
    return read_path(path, fmt)


def _same_file(a: Path, b: Path) -> bool:
    return a.resolve() == b.resolve() or (a.exists() and b.exists() and a.samefile(b))


def _validate_paths(a) -> None:
    if a.old == a.new == "-":
        raise ValueError("stdin may supply only one input table")
    outputs = [p for p in (a.json, a.md, a.latex, a.svg) if p]
    if outputs.count("-") > 1:
        raise ValueError("only one output may be written to stdout")
    used = [Path(p) for p in (a.old, a.new) if p != "-"]
    for p in map(Path, (p for p in outputs if p != "-")):
        if any(_same_file(p, other) for other in used):
            raise ValueError(f"output path conflicts with input or another report: {p}")
        used.append(p)


def _stdout(text: str) -> None:
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    sys.stdout.write(text.encode(encoding, errors="backslashreplace").decode(encoding))


def _write(path: str, text: str) -> None:
    if path == "-":
        _stdout(text)
    else:
        Path(path).write_text(text, encoding="utf-8")


def main(argv: Optional[List[str]] = None) -> int:
    a = build_parser().parse_args(argv)
    opts = Options(
        _csv_list(a.key) or None,
        _csv_list(a.higher),
        _csv_list(a.lower),
        a.noise_k,
        a.min_delta,
    )
    try:
        _validate_paths(a)
        if not all(math.isfinite(x) and x >= 0 for x in (a.noise_k, a.min_delta)):
            raise ValueError("--noise-k and --min-delta must be finite and nonnegative")
        rep = diff_tables(_load(a.old, a.format), _load(a.new, a.format), opts)
        if a.require_baseline and (rep.rows_removed or rep.cols_removed):
            rows, columns = sorted(rep.rows_removed), sorted(rep.cols_removed)
            raise ValueError(
                f"incomplete baseline: {len(rows)} row(s) {json.dumps(rows[:3])}, "
                f"{len(columns)} column(s) {json.dumps(columns[:3])}"
            )
        title = f"{Path(a.old).name} \u2192 {Path(a.new).name}"
        for path, fn in (
            (a.json, render_json),
            (a.md, render_markdown),
            (a.latex, render_latex),
            (a.svg, lambda r: render_svg(r, title)),
        ):
            if path:
                text = fn(rep)
                if path == "-" and fn is render_json:
                    text = json.dumps(rep.to_dict(), ensure_ascii=True, indent=2) + "\n"
                _write(path, text)
        if "-" not in (a.json, a.md, a.latex, a.svg):
            force = {"always": True, "never": False}.get("never" if a.no_color else a.color)
            names = (Path(a.old).name, Path(a.new).name)
            _stdout(render_terminal(rep, use_color(sys.stdout, force), sys.stdout, a.only, names))
    except (OSError, ValueError) as e:
        print(f"expdiff: error: {e}", file=sys.stderr)
        return EXIT_USAGE
    return EXIT_FAIL if a.fail_on_regression and rep.failing() else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
