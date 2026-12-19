"""Terminal, Markdown, LaTeX (booktabs), SVG and JSON renderers."""

from __future__ import annotations

import json
import os
import sys
import unicodedata
from html import escape
from typing import Dict, List, Optional, Tuple

from .core import VERDICTS, Cell, Report

PALETTE = {
    "IMPROVED": "#009E73",
    "REGRESSED": "#D55E00",
    "NOISE": "#8C8C8C",
    "CHANGED": "#0072B2",
    "UNCHANGED": "#BDBDBD",
    "ANOMALY": "#CC79A7",
}
ANSI = {
    "IMPROVED": "38;5;36",
    "REGRESSED": "38;5;166",
    "NOISE": "38;5;244",
    "CHANGED": "38;5;25",
    "UNCHANGED": "38;5;250",
    "ANOMALY": "1;38;5;175",
}
SYMBOL = {
    "IMPROVED": "\u25b2",
    "REGRESSED": "\u25bc",
    "NOISE": "\u2248",
    "CHANGED": "\u0394",
    "UNCHANGED": "=",
    "ANOMALY": "!",
}
ASCII_SYMBOL = {
    "IMPROVED": "+",
    "REGRESSED": "-",
    "NOISE": "~",
    "CHANGED": "d",
    "UNCHANGED": "=",
    "ANOMALY": "!",
}
ARROWS = {1: " \u2191", -1: " \u2193"}


def use_color(stream=None, force: Optional[bool] = None) -> bool:
    if force is not None:
        return force
    if os.environ.get("NO_COLOR", "") != "":
        return False
    return bool(getattr(stream or sys.stdout, "isatty", lambda: False)())


def width(s: str) -> int:
    return sum(
        2 if unicodedata.east_asian_width(ch) in "WF" else 0 if unicodedata.combining(ch) else 1 for ch in s
    )


def fmt_val(
    mean: Optional[float],
    std: Optional[float],
    dec: int,
    pm: str = "\u00b1",
    dash: str = "\u2014",
    scale: bool = False,
) -> str:
    if mean is None:
        return dash
    d = dec + 2 if scale and abs(mean) <= 1.0 else dec
    return f"{mean:.{d}f}" + (f"{pm}{std:.{d}f}" if std is not None else "")


def fmt_delta(c: Cell) -> str:
    if c.code == "SCALE_MISMATCH":
        return f"x100? {c.hint:+.{c.dec}f}" if c.hint is not None else "x100?"
    if c.code:
        return c.code.lower().replace("_", " ")
    return "" if c.delta is None else f"{c.delta:+.{c.dec}f}"


def _pol(rep: Report, m: str) -> int:
    return next((c.polarity for c in rep.cells if c.metric == m), 0)


def _symbols(stream) -> Dict[str, str]:
    try:
        ("".join(SYMBOL.values()) + "\u2192\u2014\u00b1").encode(getattr(stream, "encoding", None) or "utf-8")
        return SYMBOL
    except (UnicodeEncodeError, LookupError):
        return ASCII_SYMBOL


def render_terminal(
    rep: Report,
    color: bool = False,
    stream=None,
    only: str = "all",
    names: Tuple[str, str] = ("A", "B"),
) -> str:
    sym = _symbols(stream or sys.stdout)
    u = sym is SYMBOL
    arrow, pm, dash = ("\u2192", "\u00b1", "\u2014") if u else ("->", "+-", "-")
    by = {(c.key, c.metric): c for c in rep.cells}
    metrics, rows, added = list(rep.metrics), list(rep.order), set(rep.rows_added)
    if only != "all":
        keep = {
            "changed": {"IMPROVED", "REGRESSED", "CHANGED", "ANOMALY", "NOISE"},
            "regressed": {"REGRESSED", "ANOMALY"},
        }[only]
        rows = [k for k in rows if any((c := by.get((k, m))) and c.verdict in keep for m in metrics)]
        metrics = [m for m in metrics if any((c := by.get((k, m))) and c.verdict in keep for k in rows)]
    arr = ARROWS if u else {1: " (+)", -1: " (-)"}
    header = list(rep.key) + [m + arr.get(_pol(rep, m), "") for m in metrics]
    table: List[List[Tuple[str, Optional[str]]]] = [[(h, None) for h in header]]
    for k in rows:
        line: List[Tuple[str, Optional[str]]] = (
            [(("+ " if k in added else "") + x, None) for x in k] if rep.key else []
        )
        for m in metrics:
            c = by.get((k, m))
            if c is None:
                line.append(("", None))
            else:
                sc = c.code == "SCALE_MISMATCH"
                va = fmt_val(c.a, c.a_std, c.dec, pm, dash, sc)
                vb = fmt_val(c.b, c.b_std, c.dec, pm, dash, sc)
                line.append((f"{va} {arrow} {vb} {sym[c.verdict]}{fmt_delta(c)}", c.verdict))
        table.append(line)
    widths = [max(width(r[i][0]) for r in table if i < len(r)) for i in range(len(header))]

    def paint(t: str, v: Optional[str]) -> str:
        return f"\x1b[{ANSI[v]}m{t}\x1b[0m" if color and v else t

    paired_n = len(rep.order) - len(rep.rows_added)
    out = [
        f"expdiff  {names[0]} {arrow} {names[1]}   key: {', '.join(rep.key) or '(row position)'}",
        f"{paired_n} paired, {len(rep.rows_added)} added, {len(rep.rows_removed)} removed rows",
        "",
    ]
    for i, r in enumerate(table):
        out.append(
            "  ".join(paint(t + " " * max(0, widths[j] - width(t)), v) for j, (t, v) in enumerate(r)).rstrip()
        )
        if i == 0 and widths:
            out.append("  ".join("-" * w for w in widths))
    s = rep.summary()
    out += ["", "  ".join(paint(f"{sym[v]} {v.lower()} {s[v]}", v) for v in VERDICTS if s[v])]
    if rep.rows_removed:
        out.append("removed rows: " + "; ".join("/".join(k) for k in rep.rows_removed))
    if rep.cols_added or rep.cols_removed:
        added_s = ", ".join(rep.cols_added) or "-"
        rem_s = ", ".join(rep.cols_removed) or "-"
        out.append(f"columns added: {added_s}   removed: {rem_s}")
    for a in sorted(rep.audits, key=lambda x: x["code"]):
        out.append(paint(f"{sym['ANOMALY']} {a['code']}: {a['detail']}", "ANOMALY"))
    return "\n".join(out) + "\n"


def render_markdown(rep: Report) -> str:
    s = rep.summary()
    lines = ["## expdiff summary", "", "| verdict | cells |", "|---|---:|"]
    lines += [f"| {v} | {s[v]} |" for v in VERDICTS]
    lines += [
        "",
        f"Key: `{', '.join(rep.key) or 'row position'}` · "
        f"rows added {len(rep.rows_added)} · removed {len(rep.rows_removed)}",
        "",
    ]
    changed = [c for c in rep.cells if c.verdict != "UNCHANGED"]
    if changed:
        lines += ["| key | metric | A | B | Δ | verdict |", "|---|---|---:|---:|---:|---|"]
        for c in sorted(changed, key=lambda c: (VERDICTS.index(c.verdict), c.key, c.metric)):
            sc = c.code == "SCALE_MISMATCH"
            va = fmt_val(c.a, c.a_std, c.dec, " ± ", "—", sc)
            vb = fmt_val(c.b, c.b_std, c.dec, " ± ", "—", sc)
            lines.append(f"| {' / '.join(c.key)} | {c.metric} | {va} | {vb} | {fmt_delta(c)} | {c.verdict} |")
    if rep.audits:
        lines += ["", "### Audits", ""]
        lines += [f"- **{a['code']}** — {a['detail']}" for a in rep.audits]
    return "\n".join(lines) + "\n"


def _tex(s: str) -> str:
    for a, b in (
        ("\\", "\\textbackslash{}"),
        ("&", "\\&"),
        ("%", "\\%"),
        ("_", "\\_"),
        ("#", "\\#"),
        ("$", "\\$"),
    ):
        s = s.replace(a, b)
    return s


def render_latex(rep: Report) -> str:
    by = {(c.key, c.metric): c for c in rep.cells}
    rows = list(rep.order)
    marks: Dict[Tuple[tuple, str], str] = {}
    tcol = {"IMPROVED": "xdup", "REGRESSED": "xddown", "NOISE": "xdnoise"}
    for m in rep.metrics:
        pol = _pol(rep, m)
        if not pol:
            continue
        groups: Dict[tuple, List[Tuple[float, tuple]]] = {}
        for k in rows:
            c = by.get((k, m))
            if c and c.b is not None and c.code != "SCALE_MISMATCH":
                groups.setdefault(k[:1] if len(k) > 1 else (), []).append((c.b, k))
        for vals in groups.values():
            distinct = sorted({v for v, _ in vals}, reverse=pol > 0)
            for v, k in vals:
                if v == distinct[0]:
                    marks[(k, m)] = "best"
                elif len(distinct) > 1 and v == distinct[1]:
                    marks[(k, m)] = "second"
    head = ([_tex(k) for k in rep.key] or ["\\#"]) + [
        _tex(m) + {1: " $\\uparrow$", -1: " $\\downarrow$"}.get(_pol(rep, m), "") for m in rep.metrics
    ]
    colspec = "l" * max(1, len(rep.key)) + "c" * len(rep.metrics)
    out = [
        "% expdiff booktabs table -- requires \\usepackage{booktabs,xcolor}",
        "\\definecolor{xdup}{HTML}{009E73}"
        "\\definecolor{xddown}{HTML}{D55E00}"
        "\\definecolor{xdnoise}{HTML}{8C8C8C}",
        f"\\begin{{tabular}}{{{colspec}}}",
        "\\toprule",
        " & ".join(head) + " \\\\",
        "\\midrule",
    ]
    for k in rows:
        row = [_tex(x) for x in k] or ["-"]
        for m in rep.metrics:
            c = by.get((k, m))
            if not c or c.b is None:
                row.append("--")
                continue
            v = f"{c.b:.{c.dec}f}" + (f"_{{\\pm {c.b_std:.{c.dec}f}}}" if c.b_std is not None else "")
            mk = marks.get((k, m), "")
            if mk == "best":
                body = f"$\\mathbf{{{v}}}$"
            elif mk == "second":
                body = f"\\underline{{${v}$}}"
            else:
                body = f"${v}$"
            if c.verdict in tcol and c.delta is not None:
                body += f"\\textsuperscript{{\\textcolor{{{tcol[c.verdict]}}}{{{c.delta:+.{c.dec}f}}}}}"
            elif c.verdict == "ANOMALY":
                body += "\\textsuperscript{\\textcolor{xddown}{!}}"
            row.append(body)
        out.append(" & ".join(row) + " \\\\")
    return "\n".join(out + ["\\bottomrule", "\\end{tabular}"]) + "\n"


def render_json(rep: Report) -> str:
    return json.dumps(rep.to_dict(), ensure_ascii=False, indent=2) + "\n"


def _mix(hex_color: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    rgb = (round(255 + (int(hex_color[i : i + 2], 16) - 255) * t) for i in (1, 3, 5))
    return "#{:02X}{:02X}{:02X}".format(*rgb)


def render_svg(rep: Report, title: str = "expdiff metric diff") -> str:
    by = {(c.key, c.metric): c for c in rep.cells}
    rows, metrics = list(rep.order), list(rep.metrics)
    scale = {
        m: max(
            [
                abs(c.delta)
                for c in rep.cells
                if c.metric == m and c.delta is not None and c.verdict != "NOISE"
            ]
            or [1.0]
        )
        for m in metrics
    }
    cw, ch, top = 92, 26, 64
    lw = max([110] + [7 * len(" / ".join(k)) + 16 for k in rows])
    w, h = lw + cw * len(metrics) + 24, top + ch * len(rows) + 64
    o = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" font-family="Helvetica, Arial, sans-serif">',
        '<defs><pattern id="hatch" width="5" height="5" patternUnits="userSpaceOnUse" '
        'patternTransform="rotate(45)"><rect width="5" height="5" fill="#F2F2F2"/>'
        '<line x1="0" y1="0" x2="0" y2="5" stroke="#C8C8C8" stroke-width="1.6"/></pattern></defs>',
        f'<rect width="{w}" height="{h}" fill="#FFFFFF"/>',
        f'<text x="12" y="22" font-size="13" font-weight="bold" fill="#222">{escape(title)}</text>',
    ]
    for j, m in enumerate(metrics):
        lab = m + ARROWS.get(_pol(rep, m), "")
        o.append(
            f'<text x="{lw + j * cw + cw / 2}" y="{top - 10}" font-size="11" '
            f'text-anchor="middle" fill="#222">{escape(lab)}</text>'
        )
    for i, k in enumerate(rows):
        y = top + i * ch
        o.append(
            f'<text x="{lw - 8}" y="{y + ch / 2 + 4}" font-size="11" '
            f'text-anchor="end" fill="#333">{escape(" / ".join(k))}</text>'
        )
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
                    stroke = PALETTE["ANOMALY"]
                if c.verdict == "ANOMALY":
                    txt = "! " + (c.code or "").split("_")[0].lower()
                else:
                    txt = fmt_delta(c)
            o.append(
                f'<rect x="{x + 1}" y="{y + 1}" width="{cw - 2}" height="{ch - 2}" '
                f'rx="2" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>'
            )
            if txt:
                dark = (
                    c is not None
                    and c.verdict in ("IMPROVED", "REGRESSED")
                    and sum(int(fill[q : q + 2], 16) for q in (1, 3, 5)) < 420
                )
                col = "#FFFFFF" if dark else ("#7A2E62" if c and c.verdict == "ANOMALY" else "#222")
                o.append(
                    f'<text x="{x + cw / 2}" y="{y + ch / 2 + 4}" font-size="10.5" '
                    f'text-anchor="middle" fill="{col}">{escape(txt)}</text>'
                )
    ly, lx = top + ch * len(rows) + 26, 12
    for v in ("IMPROVED", "REGRESSED", "NOISE", "CHANGED", "ANOMALY"):
        fill = "url(#hatch)" if v == "NOISE" else ("#FFFFFF" if v == "ANOMALY" else PALETTE[v])
        stroke = PALETTE["ANOMALY"] if v == "ANOMALY" else "none"
        o.append(
            f'<rect x="{lx}" y="{ly - 10}" width="14" height="12" rx="2" '
            f'fill="{fill}" stroke="{stroke}"/>'
            f'<text x="{lx + 19}" y="{ly}" font-size="10.5" fill="#333">{v.lower()}</text>'
        )
        lx += 24 + 7 * len(v)
    return "\n".join(o + ["</svg>"]) + "\n"
