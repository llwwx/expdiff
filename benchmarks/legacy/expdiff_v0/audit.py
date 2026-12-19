"""Alignment, seed aggregation, polarity, scale checks and verdicts."""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from importlib import resources
from typing import Dict, List, Optional, Sequence, Tuple

from .parse import Table, Value, canon, clean_cell, clean_header, is_missing, parse_value

VERDICTS = ("IMPROVED", "REGRESSED", "NOISE", "CHANGED", "UNCHANGED", "ANOMALY")


def load_lexicon() -> Dict[str, frozenset]:
    data = json.loads(resources.files(__package__).joinpath("polarity.json").read_text(encoding="utf-8"))
    return {k: frozenset(v) for k, v in data.items()}


LEX = load_lexicon()


@dataclass
class Options:
    key: Optional[List[str]] = None
    higher: Sequence[str] = ()
    lower: Sequence[str] = ()
    noise_k: float = 1.0
    min_delta: float = 0.0
    noise_mode: str = "std"  # "std": |d| <= k*pooled std ; "welch": Welch t-test when run counts are known
    # ablation switches (all True = full model)
    align_by_key: bool = True
    use_polarity: bool = True
    use_noise: bool = True
    check_scale: bool = True
    audit_overhead: bool = True
    audit_subgroup: bool = True
    rich_cells: bool = True
    aggregate_seeds: bool = True


def tokens(name: str) -> List[str]:
    s = re.sub(r"\(.*?\)|\[.*?\]", " ", canon(name))
    return [t for t in re.split(r"[^0-9a-z]+", s) if t]


def lex_match(name: str, group: str) -> bool:
    words = LEX[group]
    c = canon(name)
    if c in words:
        return True
    toks = tokens(name)
    if "".join(toks) in words:
        return True
    return any(t in words for t in toks)


def polarity_of(name: str, marks: Dict[str, int], opts: Options) -> int:
    c = canon(name)
    if c in {canon(x) for x in opts.higher}:
        return 1
    if c in {canon(x) for x in opts.lower}:
        return -1
    if c in marks:
        return marks[c]
    toks = tokens(name)
    full = "".join(toks)
    for cand in ([c, full], toks):
        hi = any(t in LEX["higher"] for t in cand)
        lo = any(t in LEX["lower"] for t in cand)
        if hi != lo:
            return 1 if hi else -1
        if hi and lo:
            return 0
    return 0


# ---------------------------------------------------------------- values
def cell_value(raw, opts: Options) -> Optional[Value]:
    if isinstance(raw, Value):
        return raw
    if opts.rich_cells:
        return parse_value(raw)
    try:
        x = float(raw.strip())
    except ValueError:
        return None
    return Value(x, None, "", 1, 0) if math.isfinite(x) else None


def column_is_numeric(t: Table, j: int, opts: Options) -> bool:
    seen = False
    for r in t.rows:
        raw = r[j]
        if not isinstance(raw, Value) and is_missing(raw):
            continue
        if cell_value(raw, opts) is None:
            return False
        seen = True
    return seen


# ---------------------------------------------------------------- seeds
def seed_column(t: Table) -> Optional[int]:
    for j, h in enumerate(t.header):
        if canon(h) in LEX["seed"]:
            return j
    return None


def aggregate_seeds(t: Table, opts: Options) -> Tuple[Table, Dict[str, int]]:
    """Collapse raw multi-run rows (one row per seed) into mean ± sample std."""
    sj = seed_column(t)
    if sj is None or not opts.aggregate_seeds:
        return t, {}
    metric_cols = [j for j in range(len(t.header)) if j != sj and column_is_numeric(t, j, opts)
                   and canon(t.header[j]) not in LEX["key_hint"]]
    group_cols = [j for j in range(len(t.header)) if j != sj and j not in metric_cols]
    groups: Dict[Tuple[str, ...], List[List[str]]] = {}
    order: List[Tuple[str, ...]] = []
    for r in t.rows:
        g = tuple(r[j].strip() for j in group_cols)
        if g not in groups:
            groups[g] = []
            order.append(g)
        groups[g].append(r)
    header = [t.header[j] for j in group_cols] + [t.header[j] for j in metric_cols]
    rows = []
    counts: Dict[str, int] = {}
    for g in order:
        members = groups[g]
        row = list(g)
        for j in metric_cols:
            vals = [cell_value(m[j], opts) for m in members]
            vals = [v for v in vals if v is not None]
            if not vals:
                row.append("")
                continue
            total = 0.0
            for v in vals:
                total += v.mean
            mean = total / len(vals)
            unit = vals[0].unit if all(v.unit == vals[0].unit for v in vals) else ""
            std = None
            if len(vals) > 1:
                ss = 0.0
                for v in vals:
                    ss += (v.mean - mean) * (v.mean - mean)
                std = math.sqrt(ss / (len(vals) - 1))
            row.append(Value(mean, std, unit, len(vals), max(v.dec for v in vals)))
        rows.append(row)
        counts["|".join(g)] = len(members)
    return Table(header, rows, dict(t.marks), t.source, t.fmt), counts


# ---------------------------------------------------------------- keys
KEY_PRIORITY = ["dataset", "data", "task", "domain", "scene", "split", "subset", "method", "model", "backbone",
                "encoder", "variant", "setting", "config", "ablation", "name", "exp", "experiment"]


def _key_rank(name: str) -> Tuple[int, str]:
    c = canon(name)
    return (KEY_PRIORITY.index(c) if c in KEY_PRIORITY else len(KEY_PRIORITY), c)


def infer_key(a: Table, b: Table, opts: Options) -> List[str]:
    if opts.key:
        want = [canon(k) for k in opts.key]
        for t in (a, b):
            have = {canon(h) for h in t.header}
            missing = [k for k in want if k not in have]
            if missing:
                raise ValueError(f"key column(s) {missing} not found in {t.source or 'table'}")
        return want
    common = [canon(h) for h in a.header if canon(h) in {canon(x) for x in b.header}]
    keys = []
    for c in common:
        if c not in LEX["key_hint"] and (c in LEX["hardware"] or lex_match(c, "overhead")
                                         or lex_match(c, "higher") or lex_match(c, "lower")):
            continue
        ja = [canon(h) for h in a.header].index(c)
        jb = [canon(h) for h in b.header].index(c)
        if c in LEX["key_hint"] or not (column_is_numeric(a, ja, opts) and column_is_numeric(b, jb, opts)):
            keys.append(c)
    if not keys and common:
        keys = [sorted(common, key=_key_rank)[0]]
    return sorted(keys, key=_key_rank)


def key_of(t: Table, row: List[str], key: List[str]) -> Tuple[str, ...]:
    idx = {canon(h): j for j, h in enumerate(t.header)}
    return tuple(" ".join(clean_header(str(row[idx[k]])).split()) for k in key)


def fill_down(t: Table, key: List[str]) -> Table:
    """Blank key cells inherit the value above (LaTeX \\multirow / merged-cell tables)."""
    idx = {canon(h): j for j, h in enumerate(t.header)}
    cols = [idx[k] for k in key if k in idx]
    rows = []
    prev: Dict[int, str] = {}
    for r in t.rows:
        r = list(r)
        for j in cols:
            if isinstance(r[j], str) and not r[j].strip() and j in prev:
                r[j] = prev[j]
            elif isinstance(r[j], str):
                prev[j] = r[j]
        rows.append(r)
    return Table(t.header, rows, t.marks, t.source, t.fmt)


# ---------------------------------------------------------------- scale
def column_scale(vals: List[Value]) -> str:
    if not vals:
        return "none"
    if any(v.unit == "%" for v in vals):
        return "pct"
    mx = max(abs(v.mean) for v in vals)
    if mx <= 1.0:
        return "unit"
    if mx <= 100.0:
        return "pct"
    return "raw"


def scale_conflict(name: str, va: List[Value], vb: List[Value], pairs: List[Tuple[Value, Value]]) -> bool:
    sa, sb = column_scale(va), column_scale(vb)
    if {sa, sb} != {"unit", "pct"}:
        return False
    if any(v.unit == "%" for v in va + vb):
        return True
    if lex_match(name, "bounded"):
        return True
    ratios = sorted(abs(y.mean / x.mean) if sa == "unit" else abs(x.mean / y.mean)
                    for x, y in pairs if x.mean and y.mean)
    if not ratios:
        return False
    med = ratios[len(ratios) // 2]
    return 50.0 <= med <= 200.0


# ---------------------------------------------------------------- report
@dataclass
class CellDiff:
    key: Tuple[str, ...]
    metric: str
    a: Optional[float]
    b: Optional[float]
    a_std: Optional[float]
    b_std: Optional[float]
    delta: Optional[float]
    polarity: int
    verdict: str
    code: Optional[str] = None
    hint: Optional[float] = None
    a_raw: str = ""
    b_raw: str = ""
    dec: int = 2


@dataclass
class Report:
    key: List[str]
    metrics: List[str]
    cols_added: List[str]
    cols_removed: List[str]
    rows_added: List[Tuple[str, ...]]
    rows_removed: List[Tuple[str, ...]]
    dup_a: List[Tuple[str, ...]]
    dup_b: List[Tuple[str, ...]]
    cells: List[CellDiff]
    audits: List[dict] = field(default_factory=list)
    order: List[Tuple[str, ...]] = field(default_factory=list)
    seeds: Dict[str, Dict[str, int]] = field(default_factory=dict)

    def summary(self) -> Dict[str, int]:
        s = {v: 0 for v in VERDICTS}
        for c in self.cells:
            s[c.verdict] += 1
        return s

    def failing(self) -> bool:
        return any(c.verdict in ("REGRESSED", "ANOMALY") for c in self.cells) or any(
            a["code"] in ("DUPLICATE_KEY", "HIDDEN_REGRESSION", "SCALE_MISMATCH") for a in self.audits)

    def to_dict(self) -> dict:
        def num(x: Optional[float]) -> Optional[float]:
            return None if x is None else float(x)

        cells = sorted(self.cells, key=lambda c: (list(c.key), canon(c.metric)))
        return {
            "schema": "expdiff/1",
            "key": list(self.key),
            "metrics": sorted(canon(m) for m in self.metrics),
            "columns": {"added": sorted(self.cols_added), "removed": sorted(self.cols_removed)},
            "rows": {
                "added": sorted(list(k) for k in self.rows_added),
                "removed": sorted(list(k) for k in self.rows_removed),
                "duplicate_a": sorted(list(k) for k in self.dup_a),
                "duplicate_b": sorted(list(k) for k in self.dup_b),
            },
            "cells": [
                {"key": list(c.key), "metric": canon(c.metric), "a": num(c.a), "b": num(c.b),
                 "a_std": num(c.a_std), "b_std": num(c.b_std), "delta": num(c.delta),
                 "polarity": c.polarity, "verdict": c.verdict, "code": c.code, "hint": num(c.hint)}
                for c in cells
            ],
            "audits": sorted(self.audits, key=lambda a: (a["code"], json.dumps(a, sort_keys=True))),
            "summary": self.summary(),
            "failing": self.failing(),
        }


# two-sided 95% Student t critical values, df = 1..30 (df > 30 uses 1.960)
T95 = (12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160, 2.145, 2.131,
       2.120, 2.110, 2.101, 2.093, 2.086, 2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042)


def t_crit(df: float) -> float:
    d = int(math.floor(df))
    if d < 1:
        return T95[0]
    return T95[d - 1] if d <= 30 else 1.960


def judge(a: Value, b: Value, pol: int, opts: Options) -> Tuple[str, Optional[float]]:
    delta = b.mean - a.mean
    if delta == 0:
        return "UNCHANGED", delta
    if abs(delta) <= opts.min_delta:
        return "NOISE", delta
    if opts.use_noise and opts.noise_mode == "welch" and a.n > 1 and b.n > 1 and a.std is not None \
            and b.std is not None:
        va, vb = a.std * a.std / a.n, b.std * b.std / b.n
        se2 = va + vb
        if se2 == 0.0:
            pass
        else:
            df = se2 * se2 / (va * va / (a.n - 1) + vb * vb / (b.n - 1))
            if abs(delta) <= t_crit(df) * math.sqrt(se2):
                return "NOISE", delta
    elif opts.use_noise and (a.std is not None or b.std is not None):
        sa = a.std or 0.0
        sb = b.std or 0.0
        band = opts.noise_k * math.sqrt((sa * sa + sb * sb) / 2.0)
        if abs(delta) <= band:
            return "NOISE", delta
    if not opts.use_polarity:
        return ("IMPROVED" if delta > 0 else "REGRESSED"), delta
    if pol == 0:
        return "CHANGED", delta
    return ("IMPROVED" if pol * delta > 0 else "REGRESSED"), delta


def diff_tables(a: Table, b: Table, opts: Optional[Options] = None) -> Report:
    opts = opts or Options()
    a, seeds_a = aggregate_seeds(a, opts)
    b, seeds_b = aggregate_seeds(b, opts)
    ca = [canon(h) for h in a.header]
    cb = [canon(h) for h in b.header]
    key = infer_key(a, b, opts) if opts.align_by_key else []
    common = [c for c in ca if c in cb]
    label_cols = [c for c in common if c in LEX["hardware"]]
    metrics = [c for c in common if c not in key and c not in label_cols
               and (column_is_numeric(a, ca.index(c), opts) or column_is_numeric(b, cb.index(c), opts))]
    cols_added = [c for c in cb if c not in ca]
    cols_removed = [c for c in ca if c not in cb]
    display = {canon(h): h for h in a.header}
    marks = {}
    for c in set(a.marks) | set(b.marks):
        ma, mb = a.marks.get(c, 0), b.marks.get(c, 0)
        marks[c] = ma if ma == mb or not mb else (mb if not ma else 0)
    if opts.align_by_key:
        a, b = fill_down(a, key), fill_down(b, key)

    # ---- index rows
    def index(t: Table) -> Tuple[Dict[Tuple[str, ...], List[str]], List[Tuple[str, ...]], List[Tuple[str, ...]]]:
        idx: Dict[Tuple[str, ...], List[str]] = {}
        dups: List[Tuple[str, ...]] = []
        order: List[Tuple[str, ...]] = []
        for i, r in enumerate(t.rows):
            k = key_of(t, r, key) if opts.align_by_key else (str(i),)
            if k in idx:
                if k not in dups:
                    dups.append(k)
                continue
            idx[k] = r
            order.append(k)
        for k in dups:
            del idx[k]
        return idx, dups, [k for k in order if k not in dups]

    ia, dup_a, order_a = index(a)
    ib, dup_b, order_b = index(b)
    paired = [k for k in order_a if k in ib]
    rows_added = [k for k in order_b if k not in ia]
    rows_removed = [k for k in order_a if k not in ib]

    cells: List[CellDiff] = []
    audits: List[dict] = []
    for m in metrics:
        ja, jb = ca.index(m), cb.index(m)
        pol = polarity_of(display.get(m, m), marks, opts) if opts.use_polarity else 1
        va_all = [v for v in (cell_value(r[ja], opts) for r in a.rows) if v is not None]
        vb_all = [v for v in (cell_value(r[jb], opts) for r in b.rows) if v is not None]
        pairs = []
        for k in paired:
            x, y = cell_value(ia[k][ja], opts), cell_value(ib[k][jb], opts)
            if x is not None and y is not None:
                pairs.append((x, y))
        mismatch = opts.check_scale and scale_conflict(m, va_all, vb_all, pairs)
        if mismatch:
            audits.append({"code": "SCALE_MISMATCH", "metric": m,
                           "detail": f"{m}: {column_scale(va_all)} scale in A vs {column_scale(vb_all)} scale in B"})
        for k in paired:
            ra, rb = ia[k][ja], ib[k][jb]
            x, y = cell_value(ra, opts), cell_value(rb, opts)
            ra = ra if isinstance(ra, Value) else " ".join(clean_cell(ra).split())
            rb = rb if isinstance(rb, Value) else " ".join(clean_cell(rb).split())
            if x is None and y is None:
                continue
            dec = max(x.dec if x else 0, y.dec if y else 0)
            if x is None or y is None:
                cells.append(CellDiff(k, m, x.mean if x else None, y.mean if y else None,
                                      x.std if x else None, y.std if y else None, None, pol, "ANOMALY",
                                      "MISSING_VALUE", None, ra, rb, dec))
                continue
            if mismatch:
                if column_scale(va_all) == "unit":
                    hint, dec = y.mean - x.mean * 100.0, y.dec
                else:
                    hint, dec = y.mean * 100.0 - x.mean, x.dec
                cells.append(CellDiff(k, m, x.mean, y.mean, x.std, y.std, None, pol, "ANOMALY",
                                      "SCALE_MISMATCH", hint, ra, rb, dec))
                continue
            if opts.check_scale and x.unit != y.unit and x.unit and y.unit:
                cells.append(CellDiff(k, m, x.mean, y.mean, x.std, y.std, None, pol, "ANOMALY",
                                      "UNIT_MISMATCH", None, ra, rb, dec))
                continue
            verdict, delta = judge(x, y, pol, opts)
            cells.append(CellDiff(k, m, x.mean, y.mean, x.std, y.std, delta, pol, verdict, None, None, ra, rb, dec))

    if opts.audit_overhead:
        audits.extend(overhead_audit(a, b, ia, ib, paired, key, metrics, label_cols, cells, opts))
    if opts.audit_subgroup:
        audits.extend(subgroup_audit(cells, key))
    for k in dup_a:
        audits.append({"code": "DUPLICATE_KEY", "side": "A", "key": list(k), "detail": f"duplicate key {k} in A"})
    for k in dup_b:
        audits.append({"code": "DUPLICATE_KEY", "side": "B", "key": list(k), "detail": f"duplicate key {k} in B"})

    rep = Report(key, metrics, cols_added, cols_removed, rows_added, rows_removed, dup_a, dup_b, cells, audits,
                 order=paired + rows_added, seeds={"A": seeds_a, "B": seeds_b})
    return rep


def overhead_audit(a: Table, b: Table, ia: dict, ib: dict, paired: list, key: List[str], metrics: List[str],
                   label_cols: List[str], cells: List[CellDiff], opts: Options) -> List[dict]:
    out: List[dict] = []
    ca = [canon(h) for h in a.header]
    cb = [canon(h) for h in b.header]
    over = [m for m in metrics if lex_match(m, "runtime")]
    # partial coverage inside one table
    for side, t, cols in (("A", a, ca), ("B", b, cb)):
        for m in [c for c in cols if lex_match(c, "overhead") and c not in key]:
            j = cols.index(m)
            have = [isinstance(r[j], Value) or not is_missing(r[j]) for r in t.rows]
            if any(have) and not all(have):
                miss = [list(key_of(t, r, key)) for r, h in zip(t.rows, have) if not h]
                out.append({"code": "OVERHEAD_MISSING", "side": side, "metric": m, "rows": sorted(miss),
                            "detail": f"{m}: {len(miss)} row(s) without a value in {side}"})
        for lc in [c for c in cols if c in LEX["hardware"]]:
            j = cols.index(lc)
            labels = sorted({str(r[j]).strip() for r in t.rows if str(r[j]).strip()})
            if len(labels) > 1:
                out.append({"code": "HARDWARE_INCONSISTENT", "side": side, "column": lc, "values": labels,
                            "detail": f"{lc} differs across rows in {side}: {', '.join(labels)}"})
    # hardware label changed for a paired row -> overhead deltas are not comparable
    for lc in label_cols:
        ja, jb = ca.index(lc), cb.index(lc)
        changed = {k for k in paired if ia[k][ja].strip() != ib[k][jb].strip()}
        if not changed:
            continue
        for c in cells:
            if c.key in changed and c.metric in over and c.verdict != "ANOMALY":
                c.verdict, c.code, c.delta = "ANOMALY", "HARDWARE_CHANGED", None
        out.append({"code": "HARDWARE_CHANGED", "column": lc, "rows": sorted(list(k) for k in changed),
                    "detail": f"{lc} changed between versions for {len(changed)} row(s)"})
    return out


def subgroup_audit(cells: List[CellDiff], key: List[str]) -> List[dict]:
    """Flag rows/groups whose aggregate metric looks fine while a subgroup regresses."""
    out: List[dict] = []
    by_row: Dict[Tuple[str, ...], List[CellDiff]] = {}
    for c in cells:
        by_row.setdefault(c.key, []).append(c)
    # (1) column-wise: aggregate column vs subgroup columns in the same row
    for k, cs in by_row.items():
        agg = [c for c in cs if any(t in LEX["aggregate"] for t in tokens(c.metric))]
        sub = [c for c in cs if c not in agg and c.verdict == "REGRESSED"]
        if agg and sub and all(c.verdict in ("IMPROVED", "NOISE", "UNCHANGED") for c in agg):
            out.append({"code": "HIDDEN_REGRESSION", "key": list(k), "aggregate": sorted(canon(c.metric) for c in agg),
                        "regressed": sorted(canon(c.metric) for c in sub),
                        "detail": f"{'/'.join(k)}: aggregate {', '.join(c.metric for c in agg)} holds while "
                                  f"{', '.join(c.metric for c in sub)} regress"})
    # (2) row-wise: a key component that is an aggregate label (e.g. subset=overall)
    for pos in range(len(key)):
        groups: Dict[Tuple[str, ...], Dict[str, List[CellDiff]]] = {}
        for k, cs in by_row.items():
            rest = k[:pos] + k[pos + 1:]
            groups.setdefault(rest, {})[k[pos]] = cs
        for rest, members in groups.items():
            aggs = [lab for lab in members if canon(lab) in LEX["aggregate"]]
            if not aggs or len(members) < 2:
                continue
            agg_cells = {c.metric: c for lab in aggs for c in members[lab]}
            for lab, cs in members.items():
                if lab in aggs:
                    continue
                for c in cs:
                    g = agg_cells.get(c.metric)
                    if c.verdict == "REGRESSED" and g is not None and g.verdict in ("IMPROVED", "NOISE", "UNCHANGED"):
                        out.append({"code": "HIDDEN_REGRESSION", "key": list(c.key), "aggregate": [canon(g.metric)],
                                    "regressed": [canon(c.metric)],
                                    "detail": f"{'/'.join(g.key)} {g.metric} {g.verdict.lower()} while "
                                              f"{'/'.join(c.key)} regresses"})
    return out
