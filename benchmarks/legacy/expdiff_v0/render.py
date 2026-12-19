"""Terminal, Markdown, LaTeX (booktabs), SVG and JSON renderers."""
from __future__ import annotations

import json
import os
import sys
import unicodedata
from html import escape
from typing import Dict, List, Optional, Tuple

from .audit import VERDICTS, CellDiff, Report
from .parse import Value, canon

# Okabe-Ito colour-blind-safe diverging pair + neutral greys (shared with space/ and scripts/).
PALETTE = {
    "IMPROVED": "#009E73",
    "REGRESSED": "#D55E00",
    "NOISE": "#8C8C8C",
    "CHANGED": "#0072B2",
    "UNCHANGED": "#BDBDBD",
    "ANOMALY": "#CC79A7",
}
ANSI = {"IMPROVED": "38;5;36", "REGRESSED": "38;5;166", "NOISE": "38;5;244", "CHANGED": "38;5;25",
        "UNCHANGED": "38;5;250", "ANOMALY": "1;38;5;175"}
SYMBOL = {"IMPROVED": "\u25b2", "REGRESSED": "\u25bc", "NOISE": "\u2248", "CHANGED": "\u0394",
          "UNCHANGED": "=", "ANOMALY": "!"}
ASCII_SYMBOL = {"IMPROVED": "+", "REGRESSED": "-", "NOISE": "~", "CHANGED": "d", "UNCHANGED": "=", "ANOMALY": "!"}


def use_color(stream=None, force: Optional[bool] = None) -> bool:
    if force is not None:
        return force
    if os.environ.get("NO_COLOR", "") != "":
        return False
    stream = stream or sys.stdout
    return bool(getattr(stream, "isatty", lambda: False)())


def width(s: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 0 if unicodedata.combining(ch) else 1 for ch in s)


def pad(s: str, w: int) -> str:
    return s + " " * max(0, w - width(s))


def fmt_num(x: Optional[float], dec: int) -> str:
    if x is None:
        return "—"
    return f"{x:.{dec}f}"


def fmt_val(v, dec: int) -> str:
    if isinstance(v, Value):
        s = f"{v.mean:.{dec}f}"
        if v.std is not None:
            s += f"±{v.std:.{dec}f}"
        return s + (v.unit if v.unit not in ("", "%") else "")
    return " ".join(str(v).split()) or "—"


def fmt_delta(c: CellDiff) -> str:
    if c.code == "SCALE_MISMATCH":
        return f"x100? {c.hint:+.{c.dec}f}" if c.hint is not None else "x100?"
    if c.code:
        return c.code.lower().replace("_", " ")
    if c.delta is None:
        return ""
    return f"{c.delta:+.{c.dec}f}"


def _symbols(stream) -> Dict[str, str]:
    enc = getattr(stream, "encoding", None) or "utf-8"
    try:
        "".join(SYMBOL.values()).encode(enc)
        "\u2192\u2014\u00b1".encode(enc)
        return SYMBOL
    except (UnicodeEncodeError, LookupError):
        return ASCII_SYMBOL


def render_terminal(rep: Report, color: bool = False, stream=None, only: str = "all",
                    names: Tuple[str, str] = ("A", "B")) -> str:
    stream = stream or sys.stdout
    sym = _symbols(stream)
    arrow = "\u2192" if sym is SYMBOL else "->"
    by: Dict[Tuple[Tuple[str, ...], str], CellDiff] = {(c.key, c.metric): c for c in rep.cells}
    metrics = list(rep.metrics)
    rows = list(rep.order)
    if only != "all":
        keep = {"changed": {"IMPROVED", "REGRESSED", "CHANGED", "ANOMALY", "NOISE"},
                "regressed": {"REGRESSED", "ANOMALY"}}[only]
        rows = [k for k in rows if any(by.get((k, m)) and by[(k, m)].verdict in keep for m in metrics)]
        metrics = [m for m in metrics if any(by.get((k, m)) and by[(k, m)].verdict in keep for k in rows)]
    added = set(rep.rows_added)

    def paint(text: str, verdict: Optional[str]) -> str:
        if not color or not verdict:
            return text
        return f"\x1b[{ANSI[verdict]}m{text}\x1b[0m"

    header = [k for k in rep.key] + [m + {1: " \u2191", -1: " \u2193"}.get(_pol(rep, m), "") if sym is SYMBOL
                                     else m + {1: " (+)", -1: " (-)"}.get(_pol(rep, m), "") for m in metrics]
    table: List[List[Tuple[str, Optional[str]]]] = [[(h, None) for h in header]]
    for k in rows:
        line: List[Tuple[str, Optional[str]]] = [(("+ " if k in added else "") + x, None) for x in k]
        if not rep.key:
            line = []
        for m in metrics:
            c = by.get((k, m))
            if c is None:
                line.append(("", None))
                continue
            core = f"{fmt_val_raw(c.a_raw, c.dec)} {arrow} {fmt_val_raw(c.b_raw, c.dec)}"
            line.append((f"{core} {sym[c.verdict]}{fmt_delta(c)}", c.verdict))
        table.append(line)
    widths = [max(width(r[i][0]) for r in table if i < len(r)) for i in range(len(header))]
    out = []
    title = f"expdiff  {names[0]} {arrow} {names[1]}   key: {', '.join(rep.key) or '(row position)'}"
    stats = (f"{len(rep.order) - len(rep.rows_added)} paired, {len(rep.rows_added)} added, "
             f"{len(rep.rows_removed)} removed rows")
    out.append(paint(title, None))
    out.append(stats)
    out.append("")
    for i, r in enumerate(table):
        cells = [paint(pad(t, widths[j]), v) for j, (t, v) in enumerate(r)]
        out.append("  ".join(cells).rstrip())
        if i == 0:
            out.append("  ".join("-" * w for w in widths))
    out.append("")
    s = rep.summary()
    out.append("  ".join(paint(f"{sym[v]} {v.lower()} {s[v]}", v) for v in VERDICTS if s[v]))
    if rep.rows_removed:
        out.append("removed rows: " + "; ".join("/".join(k) for k in rep.rows_removed))
    if rep.cols_added or rep.cols_removed:
        out.append(f"columns added: {', '.join(rep.cols_added) or '-'}   removed: {', '.join(rep.cols_removed) or '-'}")
    for a in sorted(rep.audits, key=lambda a: a["code"]):
        out.append(paint(f"{sym['ANOMALY']} {a['code']}: {a['detail']}", "ANOMALY"))
    return "\n".join(out) + "\n"


def fmt_val_raw(v, dec: int) -> str:
    return fmt_val(v, dec) if isinstance(v, Value) else (" ".join(str(v).split()) or "—")


def _pol(rep: Report, m: str) -> int:
    for c in rep.cells:
        if c.metric == m:
            return c.polarity
    return 0


# ---------------------------------------------------------------- markdown
def render_markdown(rep: Report) -> str:
    s = rep.summary()
    lines = ["## expdiff summary", "", "| verdict | cells |", "|---|---:|"]
    lines += [f"| {v} | {s[v]} |" for v in VERDICTS]
    lines += ["", f"Key: `{', '.join(rep.key) or 'row position'}` · rows added {len(rep.rows_added)} · "
                  f"removed {len(rep.rows_removed)}", ""]
    changed = [c for c in rep.cells if c.verdict != "UNCHANGED"]
    if changed:
        lines += ["| key | metric | A | B | Δ | verdict |", "|---|---|---:|---:|---:|---|"]
        for c in sorted(changed, key=lambda c: (VERDICTS.index(c.verdict), c.key, c.metric)):
            lines.append(f"| {' / '.join(c.key)} | {c.metric} | {fmt_val_raw(c.a_raw, c.dec)} | "
                         f"{fmt_val_raw(c.b_raw, c.dec)} | {fmt_delta(c)} | {c.verdict} |")
    if rep.audits:
        lines += ["", "### Audits", ""] + [f"- **{a['code']}** — {a['detail']}" for a in rep.audits]
    return "\n".join(lines).replace("\u00b1", " ± ") + "\n"


# ---------------------------------------------------------------- latex
def _tex_escape(s: str) -> str:
    return s.replace("\\", "\\textbackslash{}").replace("&", "\\&").replace("%", "\\%").replace("_", "\\_") \
        .replace("#", "\\#").replace("$", "\\$")


def render_latex(rep: Report) -> str:
    by = {(c.key, c.metric): c for c in rep.cells}
    rows = list(rep.order)
    # rank B values per metric within groups that share the leading key column (e.g. per dataset)
    marks: Dict[Tuple[Tuple[str, ...], str], str] = {}
    for m in rep.metrics:
        pol = _pol(rep, m)
        if pol == 0:
            continue
        groups: Dict[Tuple[str, ...], List[Tuple[float, Tuple[str, ...]]]] = {}
        for k in rows:
            c = by.get((k, m))
            if c is None or c.b is None or c.code in ("SCALE_MISMATCH", "UNIT_MISMATCH"):
                continue
            g = k[:1] if len(k) > 1 else ()
            groups.setdefault(g, []).append((c.b, k))
        for vals in groups.values():
            distinct = sorted({v for v, _ in vals}, reverse=pol > 0)
            for v, k in vals:
                if v == distinct[0]:
                    marks[(k, m)] = "best"
                elif len(distinct) > 1 and v == distinct[1]:
                    marks[(k, m)] = "second"
    cols = "l" * max(1, len(rep.key)) + "c" * len(rep.metrics)
    head = [_tex_escape(k) for k in rep.key] or ["\\#"]
    for m in rep.metrics:
        p = _pol(rep, m)
        head.append(_tex_escape(m) + {1: " $\\uparrow$", -1: " $\\downarrow$"}.get(p, ""))
    out = ["% expdiff booktabs table -- requires \\usepackage{booktabs,xcolor}",
           "\\definecolor{xdup}{HTML}{009E73}\\definecolor{xddown}{HTML}{D55E00}\\definecolor{xdnoise}{HTML}{8C8C8C}",
           f"\\begin{{tabular}}{{{cols}}}", "\\toprule", " & ".join(head) + " \\\\", "\\midrule"]
    for k in rows:
        cells = [_tex_escape(x) for x in k] or ["-"]
        for m in rep.metrics:
            c = by.get((k, m))
            if c is None or c.b is None:
                cells.append("--")
                continue
            v = f"{c.b:.{c.dec}f}"
            if c.b_std is not None:
                v += f"_{{\\pm {c.b_std:.{c.dec}f}}}"
            mark = marks.get((k, m))
            if mark == "best":
                v = f"\\mathbf{{{v}}}"
            body = f"${v}$"
            if mark == "second":
                body = f"\\underline{{{body}}}"
            if c.verdict in ("IMPROVED", "REGRESSED", "NOISE") and c.delta is not None:
                col = {"IMPROVED": "xdup", "REGRESSED": "xddown", "NOISE": "xdnoise"}[c.verdict]
                body += f"\\textsuperscript{{\\textcolor{{{col}}}{{{c.delta:+.{c.dec}f}}}}}"
            elif c.verdict == "ANOMALY":
                body += "\\textsuperscript{\\textcolor{xddown}{!}}"
            cells.append(body)
        out.append(" & ".join(cells) + " \\\\")
    out += ["\\bottomrule", "\\end{tabular}"]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- json
def render_json(rep: Report) -> str:
    return json.dumps(rep.to_dict(), ensure_ascii=False, indent=2) + "\n"


# ---------------------------------------------------------------- svg
def _mix(hex_color: str, t: float) -> str:
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    t = max(0.0, min(1.0, t))
    return "#%02X%02X%02X" % tuple(round(255 + (c - 255) * t) for c in (r, g, b))


def render_svg(rep: Report, title: str = "expdiff metric diff") -> str:
    by = {(c.key, c.metric): c for c in rep.cells}
    rows = list(rep.order)
    metrics = list(rep.metrics)
    scale: Dict[str, float] = {}
    for m in metrics:
        ds = [abs(c.delta) for c in rep.cells if c.metric == m and c.delta is not None and c.verdict != "NOISE"]
        scale[m] = max(ds) if ds else 1.0
    cw, ch, lw, top = 92, 26, max([110] + [7 * len(" / ".join(k)) + 16 for k in rows]), 64
    w = lw + cw * len(metrics) + 24
    h = top + ch * len(rows) + 64
    f = "font-family=\"Helvetica, Arial, sans-serif\""
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" {f}>',
         '<defs><pattern id="hatch" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
         '<rect width="5" height="5" fill="#F2F2F2"/><line x1="0" y1="0" x2="0" y2="5" stroke="#C8C8C8" '
         'stroke-width="1.6"/></pattern></defs>',
         f'<rect width="{w}" height="{h}" fill="#FFFFFF"/>',
         f'<text x="12" y="22" font-size="13" font-weight="bold" fill="#222">{escape(title)}</text>']
    for j, m in enumerate(metrics):
        p = _pol(rep, m)
        lab = m + {1: " \u2191", -1: " \u2193"}.get(p, "")
        o.append(f'<text x="{lw + j * cw + cw / 2}" y="{top - 10}" font-size="11" text-anchor="middle" '
                 f'fill="#222">{escape(lab)}</text>')
    for i, k in enumerate(rows):
        y = top + i * ch
        o.append(f'<text x="{lw - 8}" y="{y + ch / 2 + 4}" font-size="11" text-anchor="end" fill="#333">'
                 f'{escape(" / ".join(k))}</text>')
        for j, m in enumerate(metrics):
            x = lw + j * cw
            c = by.get((k, m))
            fill, txt, stroke = "#FFFFFF", "", "#FFFFFF"
            if c is not None:
                if c.verdict in ("IMPROVED", "REGRESSED"):
                    t = 0.25 + 0.75 * min(1.0, abs(c.delta) / (scale[m] or 1.0))
                    fill = _mix(PALETTE[c.verdict], t)
                elif c.verdict == "NOISE":
                    fill = "url(#hatch)"
                elif c.verdict == "CHANGED":
                    fill = _mix(PALETTE["CHANGED"], 0.18)
                elif c.verdict == "UNCHANGED":
                    fill = "#F7F7F7"
                else:
                    fill, stroke = "#FFFFFF", PALETTE["ANOMALY"]
                txt = fmt_delta(c) if c.verdict != "ANOMALY" else "! " + (c.code or "").split("_")[0].lower()
            o.append(f'<rect x="{x + 1}" y="{y + 1}" width="{cw - 2}" height="{ch - 2}" rx="2" fill="{fill}" '
                     f'stroke="{stroke}" stroke-width="1.5"/>')
            if txt:
                dark = c is not None and c.verdict in ("IMPROVED", "REGRESSED") and fill not in ("#FFFFFF",) and \
                    sum(int(fill[q:q + 2], 16) for q in (1, 3, 5)) < 420
                col = "#FFFFFF" if dark else ("#7A2E62" if c and c.verdict == "ANOMALY" else "#222")
                o.append(f'<text x="{x + cw / 2}" y="{y + ch / 2 + 4}" font-size="10.5" text-anchor="middle" '
                         f'fill="{col}">{escape(txt)}</text>')
    ly = top + ch * len(rows) + 26
    lx = 12
    for v in ("IMPROVED", "REGRESSED", "NOISE", "CHANGED", "ANOMALY"):
        fill = {"NOISE": "url(#hatch)", "ANOMALY": "#FFFFFF"}.get(v, PALETTE[v])
        stroke = PALETTE["ANOMALY"] if v == "ANOMALY" else "none"
        o.append(f'<rect x="{lx}" y="{ly - 10}" width="14" height="12" rx="2" fill="{fill}" stroke="{stroke}"/>')
        o.append(f'<text x="{lx + 19}" y="{ly}" font-size="10.5" fill="#333">{v.lower()}</text>')
        lx += 24 + 7 * len(v)
    o.append("</svg>")
    return "\n".join(o) + "\n"


def _canon_metric(m: str) -> str:
    return canon(m)
