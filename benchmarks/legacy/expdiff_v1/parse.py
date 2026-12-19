"""Table readers and composite-cell parsing (stdlib only)."""
from __future__ import annotations

import csv
import io
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

MISSING_TOKENS = {"", "-", "--", "---", "\u2014", "\u2013", "n/a", "na", "nan", "none", "null", "?", "\\", "/", "oom", "timeout", "fail", "failed", "\u2717", "\u00d7"}

_NUM = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
_UNIT = r"(%|ms|s|m|g|k|b|gb|mb|kb|x)?"
_PM_RE = re.compile(rf"^({_NUM})\s*{_UNIT}\s*(?:\u00b1|\+-|\+/-)\s*({_NUM})\s*{_UNIT}$", re.I)
_PAREN_RE = re.compile(rf"^({_NUM})\s*{_UNIT}\s*\(\s*\u00b1?\s*({_NUM})\s*{_UNIT}\s*\)$", re.I)
_PLAIN_RE = re.compile(rf"^({_NUM})\s*{_UNIT}$", re.I)
_THOUSANDS_RE = re.compile(r"(?<=\d),(?=\d{3}(?:\D|$))")

_LATEX_CMD_RE = re.compile(r"\\(?:textbf|mathbf|boldsymbol|bm|underline|uline|textit|emph|mathrm|text|textrm|textsf|mathit|textcolor\{[^{}]*\}|cellcolor\{[^{}]*\}|colorbox\{[^{}]*\})\s*\{([^{}]*)\}")
_LATEX_SUB_PM_RE = re.compile(r"_\{\s*(?:\\pm|\u00b1)\s*([^{}]*)\}")
_LATEX_SUP_RE = re.compile(r"\^\{[^{}]*\}|\^\\?[A-Za-z*]+")
_MARKERS_RE = re.compile(r"(?:\\dagger|\\ddagger|\\star|\\ast|\u2020|\u2021|\u00a7|\*)+$")
_HTML_RE = re.compile(r"</?(?:b|strong|u|i|em|sub|sup)>", re.I)


@dataclass(frozen=True)
class Value:
    """A parsed metric cell."""

    mean: float
    std: Optional[float] = None
    unit: str = ""
    n: int = 1
    dec: int = 0


def _decimals(num: str) -> int:
    num = num.lower().split("e")[0]
    return len(num.split(".")[1]) if "." in num else 0


def clean_cell(raw: str) -> str:
    s = raw.strip()
    s = _HTML_RE.sub("", s)
    s = _LATEX_SUB_PM_RE.sub(" \u00b1 \\1", s)
    for _ in range(3):
        s2 = _LATEX_CMD_RE.sub(r"\1", s)
        if s2 == s:
            break
        s = s2
    s = s.replace("\\pm", "\u00b1").replace("\\%", "%").replace("\\,", " ").replace("~", " ")
    s = s.replace("$", "").replace("{", "").replace("}", "")
    s = s.replace("**", "").replace("__", "")
    s = _LATEX_SUP_RE.sub("", s)
    s = _MARKERS_RE.sub("", s.strip())
    s = _THOUSANDS_RE.sub("", s)
    return s.strip()


def parse_value(raw: str) -> Optional[Value]:
    """Parse '94.12 ± 0.35', '94.12+-0.35', '94.12 (0.35)', '**94.1%**', '25.6M' ... -> Value; None if not numeric."""
    s = clean_cell(raw)
    if s.lower() in MISSING_TOKENS:
        return None
    m = _PM_RE.match(s) or _PAREN_RE.match(s)
    if m:
        mean_s, u1, std_s, u2 = m.group(1), m.group(2) or "", m.group(3), m.group(4) or ""
        unit = (u1 or u2).lower()
        mean, std = float(mean_s), float(std_s)
        if not (math.isfinite(mean) and math.isfinite(std)):
            return None
        return Value(mean, abs(std), unit, 1, _decimals(mean_s))
    m = _PLAIN_RE.match(s)
    if m:
        mean = float(m.group(1))
        if not math.isfinite(mean):
            return None
        return Value(mean, None, (m.group(2) or "").lower(), 1, _decimals(m.group(1)))
    return None


def is_missing(raw: str) -> bool:
    return clean_cell(raw).lower() in MISSING_TOKENS


# ---------------------------------------------------------------- header names
_ARROW_UP = ("\u2191", "\\uparrow", "(+)", "\u25b2")
_ARROW_DOWN = ("\u2193", "\\downarrow", "(-)", "\u25bc")


def split_header(name: str) -> Tuple[str, int]:
    """Return (display name, marker polarity) where marker is +1 for ↑, -1 for ↓, 0 otherwise."""
    s = clean_header(name)
    mark = 0
    for tok in _ARROW_UP:
        if tok in s:
            mark = 1
            s = s.replace(tok, "")
    for tok in _ARROW_DOWN:
        if tok in s:
            mark = -1 if mark == 0 else 0
            s = s.replace(tok, "")
    s = s.replace("$", "").replace("{", "").replace("}", "")
    s = re.sub(r"\(\s*\)", "", s)
    return " ".join(s.split()), mark


def clean_header(name: str) -> str:
    s = name.strip()
    s = _HTML_RE.sub("", s)
    for _ in range(3):
        s2 = _LATEX_CMD_RE.sub(r"\1", s)
        if s2 == s:
            break
        s = s2
    s = s.replace("**", "").replace("__", "").replace("\\%", "%").replace("\\_", "_")
    return s.strip()


def canon(name: str) -> str:
    return " ".join(name.lower().split())


# ---------------------------------------------------------------- tables
@dataclass
class Table:
    header: List[str]
    rows: List[List[str]]
    marks: Dict[str, int] = field(default_factory=dict)
    source: str = ""
    fmt: str = ""


def _finish(header: List[str], rows: List[List[str]], source: str, fmt: str) -> Table:
    names: List[str] = []
    marks: Dict[str, int] = {}
    seen: Dict[str, int] = {}
    for h in header:
        disp, mark = split_header(h)
        if not disp:
            disp = f"col{len(names) + 1}"
        c = canon(disp)
        if c in seen:
            seen[c] += 1
            disp = f"{disp}.{seen[c]}"
            c = canon(disp)
        seen.setdefault(c, 0)
        names.append(disp)
        if mark:
            marks[c] = mark
    width = len(names)
    fixed = []
    for r in rows:
        r = [str(x) for x in r]
        if not any(x.strip() for x in r):
            continue
        if len(r) < width:
            r = r + [""] * (width - len(r))
        fixed.append(r[:width])
    return Table(names, fixed, marks, source, fmt)


def read_delimited(text: str, delim: str, source: str = "", fmt: str = "csv") -> Table:
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    data = [row for row in reader if row and any(c.strip() for c in row)]
    if not data:
        raise ValueError(f"{source or fmt}: empty table")
    return _finish(data[0], data[1:], source, fmt)


def read_jsonl(text: str, source: str = "") -> Table:
    header: List[str] = []
    recs = []
    for i, line in enumerate(text.splitlines()):
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as e:
            raise ValueError(f"{source or 'jsonl'}:{i + 1}: invalid JSON ({e.msg})") from None
        if not isinstance(obj, dict):
            raise ValueError(f"{source or 'jsonl'}:{i + 1}: expected an object per line")
        for k in obj:
            if k not in header:
                header.append(k)
        recs.append(obj)
    if not recs:
        raise ValueError(f"{source or 'jsonl'}: empty table")

    def cell(v: object) -> str:
        if v is None:
            return ""
        if isinstance(v, bool):
            return str(v).lower()
        if isinstance(v, float):
            return repr(v)
        return str(v)

    rows = [[cell(r.get(k)) for k in header] for r in recs]
    return _finish(header, rows, source, "jsonl")


def _split_md_row(line: str) -> List[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    cells, cur, i = [], [], 0
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s) and s[i + 1] == "|":
            cur.append("|")
            i += 2
            continue
        if ch == "|":
            cells.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
        i += 1
    cells.append("".join(cur).strip())
    return cells


_MD_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


def read_markdown(text: str, source: str = "") -> Table:
    lines = [ln for ln in text.splitlines() if ln.strip().startswith("|")]
    if len(lines) < 2:
        raise ValueError(f"{source or 'markdown'}: no pipe table found")
    header = _split_md_row(lines[0])
    rows = [_split_md_row(ln) for ln in lines[1:] if not _MD_SEP_RE.match(ln)]
    return _finish(header, rows, source, "markdown")


_TAB_RE = re.compile(r"\\begin\{tabular\*?\}(?:\{[^{}]*\})?\s*(\{(?:[^{}]|\{[^{}]*\})*\})(.*?)\\end\{tabular\*?\}", re.S)
_RULE_RE = re.compile(r"\\(?:toprule|midrule|bottomrule|hline|specialrule\{[^{}]*\}\{[^{}]*\}\{[^{}]*\})(?:\[[^\]]*\])?|\\(?:cmidrule|cline)(?:\([^)]*\))?\{[^{}]*\}")
_MULTICOL_RE = re.compile(r"\\multicolumn\{(\d+)\}\{[^{}]*\}\{((?:[^{}]|\{[^{}]*\})*)\}")
_MULTIROW_RE = re.compile(r"\\multirow\{[^{}]*\}\{[^{}]*\}\{((?:[^{}]|\{[^{}]*\})*)\}")


def read_latex(text: str, source: str = "") -> Table:
    text = re.sub(r"(?<!\\)%.*", "", text)
    m = _TAB_RE.search(text)
    body = m.group(2) if m else text
    body = _RULE_RE.sub("", body)
    body = _MULTIROW_RE.sub(r"\1", body)
    raw_rows = re.split(r"\\\\(?:\[[^\]]*\])?", body)
    rows: List[List[str]] = []
    for rr in raw_rows:
        if not rr.strip():
            continue
        cells: List[str] = []
        for part in re.split(r"(?<!\\)&", rr):
            mc = _MULTICOL_RE.search(part)
            if mc:
                cells.extend([mc.group(2).strip()] * int(mc.group(1)))
            else:
                cells.append(part.replace("\\&", "&").strip())
        rows.append(cells)
    if not rows:
        raise ValueError(f"{source or 'latex'}: no tabular rows found")
    # previous-row fill for multirow blanks in leading key columns
    return _finish(rows[0], rows[1:], source, "latex")


def sniff(text: str) -> str:
    if "\\begin{tabular" in text or ("&" in text and "\\\\" in text):
        return "latex"
    first = next((ln for ln in text.splitlines() if ln.strip()), "")
    if first.lstrip().startswith("|"):
        return "markdown"
    if first.lstrip().startswith("{"):
        return "jsonl"
    if "\t" in first:
        return "tsv"
    return "csv"


EXT_FORMATS = {".csv": "csv", ".tsv": "tsv", ".tab": "tsv", ".jsonl": "jsonl", ".ndjson": "jsonl",
               ".md": "markdown", ".markdown": "markdown", ".tex": "latex"}


def read_text(text: str, fmt: str = "auto", source: str = "") -> Table:
    if text.startswith("\ufeff"):
        text = text[1:]
    if fmt == "auto":
        fmt = sniff(text)
    if fmt == "csv":
        return read_delimited(text, ",", source, "csv")
    if fmt == "tsv":
        return read_delimited(text, "\t", source, "tsv")
    if fmt == "jsonl":
        return read_jsonl(text, source)
    if fmt == "markdown":
        return read_markdown(text, source)
    if fmt == "latex":
        return read_latex(text, source)
    raise ValueError(f"unknown format: {fmt}")


def read_path(path: str, fmt: str = "auto") -> Table:
    p = Path(path)
    if fmt == "auto":
        fmt = EXT_FORMATS.get(p.suffix.lower(), "auto")
    return read_text(p.read_text(encoding="utf-8"), fmt, str(p))
