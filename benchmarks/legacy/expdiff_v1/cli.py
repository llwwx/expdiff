"""Command-line entry point: expdiff OLD NEW [options]."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

__version__ = "0.1.0-ref"
from .audit import Options, diff_tables
from .parse import read_path, read_text
from .render import render_json, render_latex, render_markdown, render_svg, render_terminal, use_color

EXIT_OK, EXIT_FAIL, EXIT_USAGE = 0, 1, 2


def _csv_list(s: Optional[str]) -> List[str]:
    return [x.strip() for x in (s or "").split(",") if x.strip()]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="expdiff",
        description="Align two versions of an experiment results table and audit every metric change.")
    p.add_argument("old", help="baseline table (.csv .tsv .jsonl .md .tex, or - for stdin)")
    p.add_argument("new", help="new table")
    p.add_argument("--key", help="comma-separated key columns (default: inferred)")
    p.add_argument("--format", default="auto", choices=["auto", "csv", "tsv", "jsonl", "markdown", "latex"])
    p.add_argument("--higher", help="metrics where higher is better (overrides header marks and lexicon)")
    p.add_argument("--lower", help="metrics where lower is better")
    p.add_argument("--noise-k", type=float, default=1.0, help="noise band = k * pooled std (default 1.0)")
    p.add_argument("--min-delta", type=float, default=0.0, help="|delta| at or below this is NOISE")
    p.add_argument("--only", choices=["all", "changed", "regressed"], default="all", help="row/column filter")
    p.add_argument("--json", nargs="?", const="-", metavar="PATH", help="write JSON audit report (- = stdout)")
    p.add_argument("--md", metavar="PATH", help="write Markdown summary")
    p.add_argument("--latex", metavar="PATH", help="write booktabs LaTeX table")
    p.add_argument("--svg", metavar="PATH", help="write SVG heat matrix")
    p.add_argument("--fail-on-regression", action="store_true",
                   help="exit 1 when a regression, anomaly or hidden subgroup regression is found")
    p.add_argument("--color", choices=["auto", "always", "never"], default="auto")
    p.add_argument("--no-color", action="store_true", help="same as --color never")
    p.add_argument("--version", action="version", version=f"expdiff {__version__}")
    return p


def _load(path: str, fmt: str):
    if path == "-":
        return read_text(sys.stdin.read(), fmt, "<stdin>")
    return read_path(path, fmt)


def _write(path: str, text: str) -> None:
    if path == "-":
        sys.stdout.write(text)
    else:
        Path(path).write_text(text, encoding="utf-8")


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    opts = Options(key=_csv_list(args.key) or None, higher=_csv_list(args.higher), lower=_csv_list(args.lower),
                   noise_k=args.noise_k, min_delta=args.min_delta)
    try:
        a = _load(args.old, args.format)
        b = _load(args.new, args.format)
        rep = diff_tables(a, b, opts)
    except (OSError, ValueError) as e:
        print(f"expdiff: error: {e}", file=sys.stderr)
        return EXIT_USAGE
    if args.json:
        _write(args.json, render_json(rep))
    if args.md:
        _write(args.md, render_markdown(rep))
    if args.latex:
        _write(args.latex, render_latex(rep))
    if args.svg:
        _write(args.svg, render_svg(rep, f"{Path(args.old).name} \u2192 {Path(args.new).name}"))
    if args.json != "-":
        force = {"always": True, "never": False}.get("never" if args.no_color else args.color)
        sys.stdout.write(render_terminal(rep, use_color(sys.stdout, force), sys.stdout, args.only,
                                         (Path(args.old).name, Path(args.new).name)))
    return EXIT_FAIL if args.fail_on_regression and rep.failing() else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
