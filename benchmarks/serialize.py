"""Write a header + rows of strings as CSV / TSV / JSONL / Markdown / LaTeX (dev-side helper)."""

from __future__ import annotations

import csv
import io
import json
from typing import List, Sequence


def to_csv(header: Sequence[str], rows: Sequence[Sequence[str]], delim: str = ",") -> str:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=delim, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue()


def to_tsv(header, rows) -> str:
    return to_csv(header, rows, "\t")


def to_jsonl(header, rows) -> str:
    return "".join(json.dumps(dict(zip(header, r)), ensure_ascii=False) + "\n" for r in rows)


def _md(s: str) -> str:
    return s.replace("|", "\\|")


def to_markdown(header, rows) -> str:
    lines = ["| " + " | ".join(_md(h) for h in header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(_md(c) for c in r) + " |" for r in rows]
    return "\n".join(lines) + "\n"


def _tex(s: str) -> str:
    return s.replace("&", "\\&").replace("%", "\\%")


def to_latex(header, rows) -> str:
    out: List[str] = [
        "\\begin{tabular}{" + "l" * len(header) + "}",
        "\\toprule",
        " & ".join(_tex(h) for h in header) + " \\\\",
        "\\midrule",
    ]
    out += [" & ".join(_tex(c) for c in r) + " \\\\" for r in rows]
    out += ["\\bottomrule", "\\end{tabular}"]
    return "\n".join(out) + "\n"


WRITERS = {"csv": to_csv, "tsv": to_tsv, "jsonl": to_jsonl, "markdown": to_markdown, "latex": to_latex}
