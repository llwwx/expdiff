"""expdiff core: read experiment tables, align two versions, judge every metric cell. Stdlib only.

A parsed cell is ``(mean, std | None, decimals)``; a missing or non-numeric cell is ``None``.
``Report.to_dict()`` is canonical (rows sorted by key, metrics by name, order-invariant).
``space/engine.js`` mirrors this module line-for-line; ``tests/test_js_parity.py`` enforces parity.
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
from collections import namedtuple
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

LEX = {
    k: frozenset(v)
    for k, v in json.loads(
        resources.files(__package__).joinpath("polarity.json").read_text(encoding="utf-8")
    ).items()
}
VERDICTS = ("IMPROVED", "REGRESSED", "NOISE", "CHANGED", "UNCHANGED", "ANOMALY")
OK = ("IMPROVED", "NOISE", "UNCHANGED")
FAILING_AUDITS = frozenset({"DUPLICATE_KEY", "HIDDEN_REGRESSION", "SCALE_MISMATCH"})
KEY_PRIORITY = (
    "dataset",
    "data",
    "task",
    "domain",
    "scene",
    "split",
    "subset",
    "method",
    "model",
    "backbone",
    "encoder",
    "variant",
    "setting",
    "config",
    "ablation",
    "name",
    "exp",
    "experiment",
)
MISSING = frozenset(
    {
        "",
        "-",
        "--",
        "---",
        "\u2014",
        "\u2013",
        "n/a",
        "na",
        "nan",
        "none",
        "null",
        "?",
        "\\",
        "/",
        "oom",
        "timeout",
        "fail",
        "failed",
        "\u2717",
        "\u00d7",
    }
)
WS = " \t\n\r\f\v\u00a0\u2009\u202f"
EXT_FORMATS = {
    ".csv": "csv",
    ".tsv": "tsv",
    ".tab": "tsv",
    ".jsonl": "jsonl",
    ".ndjson": "jsonl",
    ".md": "markdown",
    ".markdown": "markdown",
    ".tex": "latex",
}

_NUM = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
_U = r"(?:%|ms|s|m|g|k|b|gb|mb|kb|x)?"
_CELL = re.compile(
    rf"({_NUM})\s*{_U}\s*(?:(?:\u00b1|\+-|\+/-)\s*({_NUM})\s*{_U}|\(\s*\u00b1?\s*({_NUM})\s*{_U}\s*\))?",
    re.I | re.A,
)
_HTML = re.compile(r"</?(?:b|strong|u|i|em|sub|sup)>", re.I | re.A)
_SUBPM = re.compile(r"_\{\s*(?:\\pm|\u00b1)\s*([^{}]*)\}", re.A)
_CMD = re.compile(
    r"\\(?:textbf|mathbf|boldsymbol|bm|underline|uline|textit|emph|mathrm|text|textrm|textsf|mathit"
    r"|textcolor\{[^{}]*\}|cellcolor\{[^{}]*\}|colorbox\{[^{}]*\})\s*\{([^{}]*)\}",
    re.A,
)
_SUP = re.compile(r"\^\{[^{}]*\}|\^\\?[A-Za-z*]+", re.A)
_MARK = re.compile(r"(?:\\dagger|\\ddagger|\\star|\\ast|\u2020|\u2021|\u00a7|\*)+$")
_THOUS = re.compile(r"(?<=\d),(?=\d{3}(?:\D|$))", re.A)
_EMPTY_PAREN = re.compile(r"\(\s*\)")
_BRACK = re.compile(r"\(.*?\)|\[.*?\]")
_NONALNUM = re.compile(r"[^0-9a-z]+")
_MD_SEP = re.compile(r"\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*")
_TEX_CMT = re.compile(r"(?<!\\)%[^\n]*")
_TEX_ROW = re.compile(r"\\\\(?:\[[^\]]*\])?")
_TEX_AMP = re.compile(r"(?<!\\)&")
_TABULAR = re.compile(
    r"\\begin\{tabular\*?\}(?:\{[^{}]*\})?\s*\{(?:[^{}]|\{[^{}]*\})*\}(.*?)\\end\{tabular\*?\}",
    re.S,
)
_RULE = re.compile(
    r"\\(?:toprule|midrule|bottomrule|hline|specialrule\{[^{}]*\}\{[^{}]*\}\{[^{}]*\})(?:\[[^\]]*\])?"
    r"|\\(?:cmidrule|cline)(?:\([^)]*\))?\{[^{}]*\}"
)
_MULTICOL = re.compile(r"\\multicolumn\{(\d+)\}\{[^{}]*\}\{((?:[^{}]|\{[^{}]*\})*)\}")
_MULTIROW = re.compile(r"\\multirow\{[^{}]*\}\{[^{}]*\}\{((?:[^{}]|\{[^{}]*\})*)\}")


def squash(s: str) -> str:
    return " ".join(s.split())


def canon(s: str) -> str:
    return " ".join(s.split()).lower()


def _strip_cmds(s: str) -> str:
    s = _HTML.sub("", s.strip(WS)) if "<" in s else s.strip(WS)
    for _ in range(3 if "\\" in s else 0):
        s, n = _CMD.subn(r"\1", s)
        if not n:
            break
    return s


def clean_cell(raw: str) -> str:
    s = squash(raw)
    if "<" in s:
        s = _HTML.sub("", s)
    if "_" in s:
        s = _SUBPM.sub(" \u00b1 \\1", s)
    if "\\" in s:
        s = _strip_cmds(s).replace("\\pm", "\u00b1").replace("\\%", "%").replace("\\,", " ")
    for ch in ("$", "{", "}", "**", "__"):
        s = s.replace(ch, "")
    s = s.replace("~", " ")
    if "^" in s:
        s = _SUP.sub("", s)
    return _THOUS.sub("", _MARK.sub("", s.strip(" "))).strip(" ")


def _dec(s: str) -> int:
    i = s.find(".")
    if i < 0:
        return 0
    e = s.find("e", i)
    if e < 0:
        e = s.find("E", i)
    return (len(s) if e < 0 else e) - i - 1


def parse_value(raw) -> Optional[tuple]:
    """Parse composite cells like '94.12 ± 0.35', '94.12 (0.35)', '**94.1%**' -> (mean, std, dec)."""
    if raw.__class__ is tuple:
        return raw
    s = raw.strip(WS)
    if not s:
        return None
    try:
        sep = "\u00b1" if "\u00b1" in s else ("+-" if "+-" in s else "")
        if sep:
            a, _, b = s.partition(sep)
            a, b = a.strip(WS), b.strip(WS)
            if a and b and "_" not in a and "_" not in b and a.isascii() and b.isascii():
                x, y = float(a), float(b)
                if math.isfinite(x) and math.isfinite(y):
                    return (x, abs(y), _dec(a))
        elif "_" not in s and s.isascii():
            x = float(s)
            if math.isfinite(x):
                return (x, None, _dec(s))
    except ValueError:
        pass
    m = _CELL.fullmatch(clean_cell(s))
    if m is None:
        return None
    x = float(m.group(1))
    sd = m.group(2) or m.group(3)
    y = None if sd is None else abs(float(sd))
    if not math.isfinite(x) or (y is not None and not math.isfinite(y)):
        return None
    return (x, y, _dec(m.group(1)))


def is_missing(raw) -> bool:
    if raw.__class__ is tuple:
        return False
    s = raw.strip(WS)
    return not s or s.lower() in MISSING or clean_cell(s).lower() in MISSING


def clean_header(name: str) -> str:
    if "\\" not in name and "<" not in name and "**" not in name and "__" not in name:
        return name.strip(WS)
    s = _strip_cmds(name)
    return s.replace("**", "").replace("__", "").replace("\\%", "%").replace("\\_", "_").strip(WS)


def split_header(name: str) -> Tuple[str, int]:
    """'OA (\\%) $\\uparrow$' -> ('OA (%)', +1)."""
    s, mark = clean_header(name), 0
    for toks, sign in (
        (("\u2191", "\\uparrow", "(+)", "\u25b2"), 1),
        (("\u2193", "\\downarrow", "(-)", "\u25bc"), -1),
    ):
        for tok in toks:
            if tok in s:
                mark = sign if mark in (0, sign) else 0
                s = s.replace(tok, "")
    for ch in "${}":
        s = s.replace(ch, "")
    return squash(_EMPTY_PAREN.sub("", s)), mark


def tokens(name: str) -> List[str]:
    return [t for t in _NONALNUM.split(_BRACK.sub(" ", canon(name))) if t]


def lex_match(name: str, group: str) -> bool:
    words = LEX[group]
    toks = tokens(name)
    return canon(name) in words or "".join(toks) in words or any(t in words for t in toks)


class Table(namedtuple("_Table", "header rows marks source")):
    @property
    def names(self) -> List[str]:
        return [canon(h) for h in self.header]


def _table(header: Sequence[str], rows, source: str) -> Table:
    names: List[str] = []
    marks: Dict[str, int] = {}
    seen: Dict[str, int] = {}
    for h in header:
        disp, mark = split_header(str(h))
        base = disp or f"col{len(names) + 1}"
        cb = canon(base)
        disp, c = base, cb
        while c in seen:
            seen[cb] += 1
            disp = f"{base}.{seen[cb]}"
            c = canon(disp)
        seen.setdefault(c, 0)
        names.append(disp)
        if mark:
            marks[c] = mark
    w = len(names)
    body = []
    for r in rows:
        if r and len(r) == w and type(r[0]) is str:
            if r[0].strip() or any(x.strip(WS) for x in r):
                body.append(r)
        elif r:
            srow = [str(x) for x in r]
            if any(x.strip(WS) for x in srow):
                body.append((srow + [""] * (w - len(srow)))[:w])
    return Table(names, body, marks, source)


def _jsonl(text: str, source: str) -> Table:
    header: List[str] = []
    seen = set()
    recs = []
    for i, line in enumerate(text.split("\n")):
        if not line.strip(WS):
            continue
        try:
            obj = json.loads(line, parse_float=str, parse_int=str, parse_constant=str)
        except json.JSONDecodeError as e:
            raise ValueError(f"{source}:{i + 1}: invalid JSON ({e.msg})") from None
        if not isinstance(obj, dict):
            raise ValueError(f"{source}:{i + 1}: expected an object per line")
        for k in obj:
            if k not in seen:
                seen.add(k)
                header.append(k)
        recs.append(obj)
    if not recs:
        raise ValueError(f"{source}: empty table")
    rows = [
        [
            "" if (v := r.get(k)) is None else ("true" if v else "false") if isinstance(v, bool) else str(v)
            for k in header
        ]
        for r in recs
    ]
    return _table(header, rows, source)


def _md_cells(line: str) -> List[str]:
    s = line.strip(WS)
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [c.replace("\x00", "|").strip(WS) for c in s.replace("\\|", "\x00").split("|")]


def _markdown(text: str, source: str) -> Table:
    lines = [ln for ln in text.split("\n") if ln.strip(WS).startswith("|")]
    if len(lines) < 2:
        raise ValueError(f"{source}: no pipe table found")
    body = [_md_cells(ln) for ln in lines[1:] if not _MD_SEP.fullmatch(ln)]
    return _table(_md_cells(lines[0]), body, source)


def _latex_cell(part: str) -> List[str]:
    mc = _MULTICOL.search(part)
    if mc:
        return [mc.group(2).strip(WS)] * int(mc.group(1))
    return [part.replace("\\&", "&").strip(WS)]


def _latex(text: str, source: str) -> Table:
    text = _TEX_CMT.sub("", text)
    m = _TABULAR.search(text)
    body = _MULTIROW.sub(r"\1", _RULE.sub("", m.group(1) if m else text))
    rows = [
        [x for part in _TEX_AMP.split(rr) for x in _latex_cell(part)]
        for rr in _TEX_ROW.split(body)
        if rr.strip(WS)
    ]
    if not rows:
        raise ValueError(f"{source}: no tabular rows found")
    return _table(rows[0], rows[1:], source)


def sniff(text: str) -> str:
    if "\\begin{tabular" in text or ("&" in text and "\\\\" in text):
        return "latex"
    first = next((ln.strip(WS) for ln in text.split("\n") if ln.strip(WS)), "")
    if first.startswith("|"):
        return "markdown"
    if first.startswith("{"):
        return "jsonl"
    return "tsv" if "\t" in first else "csv"


def read_text(text: str, fmt: str = "auto", source: str = "") -> Table:
    if text.startswith("\ufeff"):
        text = text[1:]
    fmt = sniff(text) if fmt == "auto" else fmt
    source = source or fmt
    if fmt in ("csv", "tsv"):
        delim = "," if fmt == "csv" else "\t"
        data = [
            r for r in csv.reader(io.StringIO(text), delimiter=delim) if r and any(c.strip(WS) for c in r)
        ]
        if not data:
            raise ValueError(f"{source}: empty table")
        return _table(data[0], data[1:], source)
    readers = {"jsonl": _jsonl, "markdown": _markdown, "latex": _latex}
    if fmt not in readers:
        raise ValueError(f"unknown format: {fmt}")
    return readers[fmt](text, source)


def read_path(path: str, fmt: str = "auto") -> Table:
    p = Path(path)
    actual_fmt = EXT_FORMATS.get(p.suffix.lower(), "auto") if fmt == "auto" else fmt
    return read_text(p.read_text(encoding="utf-8"), actual_fmt, str(p))


@dataclass
class Options:
    key: Optional[Sequence[str]] = None
    higher: Sequence[str] = ()
    lower: Sequence[str] = ()
    noise_k: float = 2.0  # |delta| <= k * pooled std (k = 2: ±1 std error bars overlap)
    min_delta: float = 0.0


Cell = namedtuple("Cell", "key metric a b a_std b_std delta polarity verdict code hint dec")


class Report(
    namedtuple(
        "_Report",
        "key metrics cols_added cols_removed rows_added rows_removed dup_a dup_b cells audits order",
    )
):
    def summary(self) -> Dict[str, int]:
        s = dict.fromkeys(VERDICTS, 0)
        for c in self.cells:
            s[c.verdict] += 1
        return s

    def failing(self) -> bool:
        return any(c.verdict in ("REGRESSED", "ANOMALY") for c in self.cells) or any(
            a["code"] in FAILING_AUDITS for a in self.audits
        )

    def to_dict(self) -> dict:
        ordered = sorted(self.cells, key=lambda c: (c.key, c.metric))
        row_groups = (
            ("added", self.rows_added),
            ("removed", self.rows_removed),
            ("duplicate_a", self.dup_a),
            ("duplicate_b", self.dup_b),
        )
        return {
            "schema": "expdiff/1",
            "key": list(self.key),
            "metrics": sorted(self.metrics),
            "columns": {"added": sorted(self.cols_added), "removed": sorted(self.cols_removed)},
            "rows": {n: sorted(list(k) for k in v) for n, v in row_groups},
            "cells": [
                {
                    "key": list(c.key),
                    "metric": c.metric,
                    "a": c.a,
                    "b": c.b,
                    "a_std": c.a_std,
                    "b_std": c.b_std,
                    "delta": c.delta,
                    "polarity": c.polarity,
                    "verdict": c.verdict,
                    "code": c.code,
                    "hint": c.hint,
                }
                for c in ordered
            ],
            "audits": sorted(
                self.audits,
                key=lambda a: (a["code"], json.dumps(a, sort_keys=True, ensure_ascii=False)),
            ),
            "summary": self.summary(),
            "failing": self.failing(),
        }


def polarity_of(name: str, marks: Dict[str, int], opts: Options) -> int:
    c = canon(name)
    bare = canon(_BRACK.sub(" ", name))
    for names, sign in ((opts.higher, 1), (opts.lower, -1)):
        if c in names or bare in names:
            return sign
    if c in marks:
        return marks[c]
    toks = tokens(name)
    for cand in ([c, "".join(toks)], toks):
        hi = any(t in LEX["higher"] for t in cand)
        lo = any(t in LEX["lower"] for t in cand)
        if hi or lo:
            return 0 if hi and lo else (1 if hi else -1)
    return 0


def _parse_col(t: Table, j: int) -> Optional[List[Optional[tuple]]]:
    out: List[Optional[tuple]] = []
    seen = False
    for r in t.rows:
        p = r[j] if r[j].__class__ is tuple else parse_value(r[j])
        if p is not None:
            seen = True
        elif not is_missing(r[j]):
            return None
        out.append(p)
    return out if seen else None


def aggregate_seeds(t: Table) -> Table:
    """Collapse raw multi-run rows (one row per seed) into mean ± sample std, order-independently."""
    names = t.names
    seed = {j for j, c in enumerate(names) if c in LEX["seed"]}
    if not seed:
        return t
    parsed = {
        j: _parse_col(t, j)
        for j in range(len(names))
        if j not in seed and names[j] not in LEX["key_hint"] and names[j] not in LEX["hardware"]
    }
    mets = [j for j, vals in parsed.items() if vals is not None]
    grp = [j for j in range(len(names)) if j not in seed and j not in mets]
    groups: Dict[tuple, List[int]] = {}
    for i, r in enumerate(t.rows):
        groups.setdefault(tuple(str(r[j]).strip(WS) for j in grp), []).append(i)
    rows = []
    for g, idxs in groups.items():
        row: list = list(g)
        for j in mets:
            vals = [parsed[j][i] for i in idxs if parsed[j][i] is not None]
            if not vals:
                row.append("")
                continue
            xs = sorted(v[0] for v in vals)
            total = 0.0
            for x in xs:
                total += x
            mean = total / len(xs)
            ss = 0.0
            for x in xs:
                ss += (x - mean) * (x - mean)
            std = math.sqrt(ss / (len(xs) - 1)) if len(xs) > 1 else None
            row.append((mean, std, max(v[2] for v in vals)))
        rows.append(row)
    return Table([t.header[j] for j in grp + mets], rows, t.marks, t.source)


def _key_rank(c: str) -> tuple:
    return (KEY_PRIORITY.index(c) if c in KEY_PRIORITY else len(KEY_PRIORITY), c)


def _index(t: Table, kj: List[int]):
    idx: Dict[tuple, int] = {}
    dups: Dict[tuple, None] = {}
    prev: Dict[int, str] = {}
    keys: List[tuple] = []
    for i, r in enumerate(t.rows):
        parts = []
        for j in kj:
            cell = r[j] if isinstance(r[j], str) else str(r[j][0])
            if cell.strip(WS) or j not in prev:
                prev[j] = cell
            else:
                cell = prev[j]
            parts.append(squash(clean_header(cell)))
        k = tuple(parts)
        keys.append(k)
        if k in idx:
            dups[k] = None
        idx[k] = i
    clean_idx = {k: v for k, v in idx.items() if k not in dups}
    return clean_idx, list(dups), [k for k in keys if k not in dups], keys


def judge(x: tuple, y: tuple, pol: int, opts: Options) -> str:
    d = y[0] - x[0]
    if d == 0:
        return "UNCHANGED"
    if abs(d) <= opts.min_delta:
        return "NOISE"
    if x[1] is not None or y[1] is not None:
        sa, sb = x[1] or 0.0, y[1] or 0.0
        if abs(d) <= opts.noise_k * math.sqrt((sa * sa + sb * sb) / 2.0):
            return "NOISE"
    return "CHANGED" if pol == 0 else ("IMPROVED" if pol * d > 0 else "REGRESSED")


def scale_conflict(x: float, y: float) -> bool:
    ax, ay = abs(x), abs(y)
    lo, hi = (ax, ay) if ax <= ay else (ay, ax)
    return 0.0 < lo <= 1.0 < hi <= 100.0 and 50.0 <= hi / lo <= 200.0


def _drop_ignored(t: Table) -> Table:
    keep = [j for j, c in enumerate(t.names) if c not in LEX["ignore"]]
    if len(keep) == len(t.header):
        return t
    return Table([t.header[j] for j in keep], [[r[j] for j in keep] for r in t.rows], t.marks, t.source)


def _col(t: Table, cmap: Dict[str, int], cache: Dict[int, Optional[list]], c: str):
    j = cmap[c]
    if j not in cache:
        cache[j] = _parse_col(t, j)
    return cache[j]


def diff_tables(a: Table, b: Table, opts: Optional[Options] = None) -> Report:
    opts = opts or Options()
    opts = Options(
        opts.key,
        {canon(x) for x in opts.higher},
        {canon(x) for x in opts.lower},
        opts.noise_k,
        opts.min_delta,
    )
    a, b = aggregate_seeds(_drop_ignored(a)), aggregate_seeds(_drop_ignored(b))
    na, nb = a.names, b.names
    ia_col = {c: j for j, c in enumerate(na)}
    ib_col = {c: j for j, c in enumerate(nb)}
    common = [c for c in na if c in ib_col]
    pa_c: Dict[int, Optional[list]] = {}
    pb_c: Dict[int, Optional[list]] = {}

    if opts.key:
        key = [canon(k) for k in opts.key]
        for t, cmap in ((a, ia_col), (b, ib_col)):
            miss = [k for k in key if k not in cmap]
            if miss:
                raise ValueError(f"key column(s) {miss} not found in {t.source or 'table'}")
    else:
        keys = [
            c
            for c in common
            if c in LEX["key_hint"]
            or not (
                c in LEX["hardware"]
                or lex_match(c, "overhead")
                or lex_match(c, "higher")
                or lex_match(c, "lower")
                or (_col(a, ia_col, pa_c, c) is not None and _col(b, ib_col, pb_c, c) is not None)
            )
        ]
        fallback = [min(common, key=_key_rank)] if common else []
        key = sorted(keys or fallback, key=_key_rank)

    labels = [c for c in common if c in LEX["hardware"]]
    metrics = [
        c
        for c in common
        if c not in key
        and c not in labels
        and (_col(a, ia_col, pa_c, c) is not None or _col(b, ib_col, pb_c, c) is not None)
    ]
    marks = {}
    for c in set(a.marks) | set(b.marks):
        ma, mb = a.marks.get(c, 0), b.marks.get(c, 0)
        marks[c] = ma if mb in (0, ma) else (mb if not ma else 0)

    ia, dup_a, order_a, keys_a = _index(a, [ia_col[k] for k in key])
    ib, dup_b, order_b, keys_b = _index(b, [ib_col[k] for k in key])
    paired = [k for k in order_a if k in ib]
    runtime = {m for m in metrics if lex_match(m, "runtime")}
    hw_changed = {
        lc: {
            k
            for k in paired
            if str(a.rows[ia[k]][ia_col[lc]]).strip(WS) != str(b.rows[ib[k]][ib_col[lc]]).strip(WS)
        }
        for lc in labels
    }
    moved = set().union(*hw_changed.values()) if hw_changed else set()
    cells: List[Cell] = []
    audits: List[dict] = []

    for m in metrics:
        ja, jb = ia_col[m], ib_col[m]
        va, vb = _col(a, ia_col, pa_c, m), _col(b, ib_col, pb_c, m)
        pol, is_rt = polarity_of(m, marks, opts), m in runtime
        scale_rows = []
        for k in paired:
            x = va[ia[k]] if va is not None else parse_value(a.rows[ia[k]][ja])
            y = vb[ib[k]] if vb is not None else parse_value(b.rows[ib[k]][jb])
            if x is None and y is None:
                continue
            if x is None or y is None:
                cells.append(
                    Cell(
                        k,
                        m,
                        x and x[0],
                        y and y[0],
                        x and x[1],
                        y and y[1],
                        None,
                        pol,
                        "ANOMALY",
                        "MISSING_VALUE",
                        None,
                        (x or y)[2],
                    )
                )
            elif scale_conflict(x[0], y[0]):
                hint, dec = (y[0] - x[0] * 100.0, y[2]) if abs(x[0]) <= 1.0 else (y[0] * 100.0 - x[0], x[2])
                cells.append(
                    Cell(k, m, x[0], y[0], x[1], y[1], None, pol, "ANOMALY", "SCALE_MISMATCH", hint, dec)
                )
                scale_rows.append(list(k))
            else:
                bad = is_rt and k in moved
                delta = None if bad else y[0] - x[0]
                verdict = "ANOMALY" if bad else judge(x, y, pol, opts)
                code = "HARDWARE_CHANGED" if bad else None
                cells.append(
                    Cell(k, m, x[0], y[0], x[1], y[1], delta, pol, verdict, code, None, max(x[2], y[2]))
                )
        if scale_rows:
            audits.append(
                {
                    "code": "SCALE_MISMATCH",
                    "metric": m,
                    "rows": sorted(scale_rows),
                    "detail": f"{m}: {len(scale_rows)} cell(s) mix a [0,1] ratio with a [0,100] percentage",
                }
            )

    for side, t, names, rkeys, cache in (("A", a, na, keys_a, pa_c), ("B", b, nb, keys_b, pb_c)):
        for j, c in enumerate(names):
            if lex_match(c, "overhead") and c not in key:
                vc = cache.get(j)
                miss = sorted(
                    list(rkeys[i])
                    for i, r in enumerate(t.rows)
                    if (vc[i] is None if vc is not None else is_missing(r[j]))
                )
                if miss and len(miss) < len(rkeys):
                    audits.append(
                        {
                            "code": "OVERHEAD_MISSING",
                            "side": side,
                            "metric": c,
                            "rows": miss,
                            "detail": f"{c}: {len(miss)} row(s) without a value in {side}",
                        }
                    )
            if c in LEX["hardware"]:
                vals = sorted({str(r[j]).strip(WS) for r in t.rows} - {""})
                if len(vals) > 1:
                    audits.append(
                        {
                            "code": "HARDWARE_INCONSISTENT",
                            "side": side,
                            "column": c,
                            "values": vals,
                            "detail": f"{c} differs across rows in {side}: {', '.join(vals)}",
                        }
                    )

    for lc, rows in hw_changed.items():
        if rows:
            audits.append(
                {
                    "code": "HARDWARE_CHANGED",
                    "column": lc,
                    "rows": sorted(list(k) for k in rows),
                    "detail": f"{lc} changed between versions for {len(rows)} row(s)",
                }
            )
    audits += subgroup_audit(cells, key, metrics, paired)
    for side, ds in (("A", dup_a), ("B", dup_b)):
        for k in ds:
            audits.append(
                {
                    "code": "DUPLICATE_KEY",
                    "side": side,
                    "key": list(k),
                    "detail": f"duplicate key {'/'.join(k)} in {side}",
                }
            )

    rows_added = [k for k in order_b if k not in ia]
    rows_removed = [k for k in order_a if k not in ib]
    return Report(
        key,
        metrics,
        [c for c in nb if c not in ia_col],
        [c for c in na if c not in ib_col],
        rows_added,
        rows_removed,
        dup_a,
        dup_b,
        cells,
        audits,
        paired + rows_added,
    )


def subgroup_audit(
    cells: List[Cell], key: List[str], metrics: Sequence[str], paired: Sequence[tuple]
) -> List[dict]:
    """Aggregate metric holds (column 'Overall' or row 'subset=overall') while a subgroup regresses."""
    keep = {m for m in metrics if not lex_match(m, "overhead")}
    agg_cols = {m for m in keep if any(t in LEX["aggregate"] for t in tokens(m))}
    agg_pos = [pos for pos in range(len(key)) if any(canon(k[pos]) in LEX["aggregate"] for k in paired)]
    if not agg_cols and not agg_pos:
        return []
    out: List[dict] = []
    by_row: Dict[tuple, List[Cell]] = {}
    for c in cells:
        if c.metric in keep:
            by_row.setdefault(c.key, []).append(c)
    if agg_cols:
        for k, cs in by_row.items():
            agg = [c for c in cs if c.metric in agg_cols]
            sub = sorted(c.metric for c in cs if c.metric not in agg_cols and c.verdict == "REGRESSED")
            if agg and sub and all(c.verdict in OK for c in agg):
                names = sorted(c.metric for c in agg)
                out.append(
                    {
                        "code": "HIDDEN_REGRESSION",
                        "key": list(k),
                        "aggregate": names,
                        "regressed": sub,
                        "detail": (
                            f"{'/'.join(k)}: aggregate {', '.join(names)} holds "
                            f"while {', '.join(sub)} regress"
                        ),
                    }
                )
    for pos in agg_pos:
        groups: Dict[tuple, Dict[str, List[Cell]]] = {}
        for k, cs in by_row.items():
            groups.setdefault(k[:pos] + k[pos + 1 :], {})[k[pos]] = cs
        for members in groups.values():
            for lab in sorted(x for x in members if canon(x) in LEX["aggregate"]):
                agg_map = {c.metric: c for c in members[lab]}
                for other, cs in members.items():
                    if other == lab or canon(other) in LEX["aggregate"]:
                        continue
                    for c in cs:
                        g = agg_map.get(c.metric)
                        if c.verdict == "REGRESSED" and g is not None and g.verdict in OK:
                            out.append(
                                {
                                    "code": "HIDDEN_REGRESSION",
                                    "key": list(c.key),
                                    "aggregate": [g.metric],
                                    "regressed": [c.metric],
                                    "detail": (
                                        f"{'/'.join(g.key)} {g.metric} {g.verdict.lower()} "
                                        f"while {'/'.join(c.key)} regresses"
                                    ),
                                }
                            )
    return out
