"""Deterministic benchmark generator with injected ground truth.

Four families of experiment tables, each a pair (A = old, B = new):

* ``rs``     remote-sensing tables (dataset x method; OA/AA %, Kappa/SSIM [0,1], RMSE/SAM/ERGAS)
* ``seg``    segmentation ablations (mean ± std, All/Small/Large subsets, Params/FLOPs/Latency + GPU)
* ``seed``   raw multi-seed fine-tuning logs (one row per seed, re-sampled per version, JSONL/CSV)
* ``paper``  LaTeX / Markdown paper-draft tables with bold, ±, (std), %, * decorations

Truth labels per paired cell:
GAIN, DROP, NOISE (true difference is zero or far inside the seed band), SAME (identical value),
SCALE (one version stores a [0,1] ratio, the other a percentage), HW (runtime measured on different hardware),
MISSING (value deleted in one version).  Row-level truth: hidden subgroup regressions.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from benchmarks.serialize import WRITERS
from expdiff.core import canon, clean_header, split_header

LABEL_TO_VERDICT = {
    "CHG": "CHANGED",
    "GAIN": "IMPROVED",
    "DROP": "REGRESSED",
    "NOISE": "NOISE",
    "SAME": "UNCHANGED",
    "SCALE": "ANOMALY",
    "HW": "ANOMALY",
    "MISSING": "ANOMALY",
}


@dataclass
class Case:
    family: str
    fmt: str
    a: str
    b: str
    truth: Dict[str, str]
    values: List[Tuple[str, float, Optional[float]]]
    hidden: List[str] = field(default_factory=list)
    a_order: List[str] = field(default_factory=list)
    b_order: List[str] = field(default_factory=list)


def mkey(row_key: Tuple[str, ...], header_name: str) -> str:
    return (
        "|".join(" ".join(clean_header(x).split()) for x in row_key)
        + "::"
        + canon(split_header(header_name)[0])
    )


def rkey(row_key: Tuple[str, ...]) -> str:
    return "|".join(" ".join(clean_header(x).split()) for x in row_key)


def _f(x: float, d: int) -> str:
    return f"{x:.{d}f}"


# --------------------------------------------------------------------------- shared mutation helpers
def _shuffle_cols(rng: random.Random, header: List[str], rows: List[List[str]], nkey: int):
    order = list(range(len(header)))
    rng.shuffle(order)
    return [header[j] for j in order], [[r[j] for j in order] for r in rows]


def _emit(rng, family, fmt, ha, ra, hb, rb, truth, values, hidden, nkey, shuffle_cols=True):
    keys_a = [rkey(tuple(r[:nkey])) for r in ra]
    keys_b = [rkey(tuple(r[:nkey])) for r in rb]
    rng.shuffle(rb_idx := list(range(len(rb))))
    rb = [rb[i] for i in rb_idx]
    keys_b = [keys_b[i] for i in rb_idx]
    if shuffle_cols and rng.random() < 0.6:
        hb, rb = _shuffle_cols(rng, hb, rb, nkey)
    w = WRITERS[fmt]
    return Case(family, fmt, w(ha, ra), w(hb, rb), truth, values, hidden, keys_a, keys_b)


def _arrow(rng, pol: int, p: float = 0.5) -> str:
    if rng.random() > p:
        return ""
    return " \u2191" if pol > 0 else " \u2193"


# --------------------------------------------------------------------------- family: remote sensing
RS_DATA = ["Indian Pines", "Pavia U", "Houston2013", "Salinas", "KSC", "Botswana", "Chikusei", "WHU-Hi"]
RS_METHODS = ["SVM", "3D-CNN", "HybridSN", "SpectralFormer", "SSFTT", "MorphFormer", "GraphGST", "Ours"]
RS_METRICS = [
    ("OA", 1, "pct"),
    ("AA", 1, "pct"),
    ("Kappa", 1, "unit"),
    ("PSNR", 1, "db"),
    ("SSIM", 1, "unit"),
    ("RMSE", -1, "err"),
    ("SAM", -1, "deg"),
    ("ERGAS", -1, "err"),
    ("UA", 1, "pct"),
    ("PA", 1, "pct"),
]


def _rs_value(rng, kind) -> Tuple[float, int]:
    return {
        "pct": (rng.uniform(70, 98), 2),
        "unit": (rng.uniform(0.65, 0.98), 4),
        "db": (rng.uniform(26, 42), 2),
        "err": (rng.uniform(0.8, 6.0), 3),
        "deg": (rng.uniform(1.5, 7.0), 2),
    }[kind]


def gen_rs(rng: random.Random) -> Case:
    datasets = rng.sample(RS_DATA, rng.randint(2, 3))
    methods = rng.sample(RS_METHODS, rng.randint(4, 6))
    metrics = rng.sample(RS_METRICS, rng.randint(4, 6))
    use_arrow = rng.random() < 0.5
    ha = ["Dataset", "Method"] + [m + (_arrow(rng, p, 1.0) if use_arrow else "") for m, p, _ in metrics]
    hb = list(ha)
    scale_col = None
    pct_cols = [j for j, (_, _, k) in enumerate(metrics) if k == "pct"]
    if pct_cols and rng.random() < 0.4:
        scale_col = rng.choice(pct_cols)
        scale_side = rng.choice("ab")
    ra, rb, truth, values = [], [], {}, []
    # a single pasted cell stored as a fraction (partial mixing inside one column)
    one_cell = None
    if scale_col is None and pct_cols and rng.random() < 0.35:
        one_cell = (rng.choice(datasets), rng.choice(methods), rng.choice(pct_cols))
    for d in datasets:
        for m in methods:
            row_a, row_b = [d, m], [d, m]
            for j, (name, pol, kind) in enumerate(metrics):
                v, dec = _rs_value(rng, kind)
                u = rng.random()
                if u < 0.17:
                    lab, sign = "GAIN", pol
                elif u < 0.34:
                    lab, sign = "DROP", -pol
                else:
                    lab, sign = "SAME", 0
                w = v + sign * abs(v) * rng.uniform(0.01, 0.05)
                if kind in ("pct",):
                    w = min(w, 99.99)
                if kind == "unit":
                    w = min(w, 0.9999)
                sa, sb = _f(v, dec), _f(w, dec)
                if float(sa) == float(sb):
                    lab = "SAME"
                if name in ("UA", "PA") and not use_arrow and lab in ("GAIN", "DROP"):
                    lab = "CHG"  # polarity unknown to expdiff without a header mark
                if one_cell == (d, m, j):
                    lab, sb = "SCALE", _f(float(sb) / 100.0, dec + 2)
                if j == scale_col:
                    lab = "SCALE"
                    if scale_side == "a":
                        sa = _f(float(sa) / 100.0, dec + 2)
                    else:
                        sb = _f(float(sb) / 100.0, dec + 2)
                row_a.append(sa)
                row_b.append(sb)
                truth[mkey((d, m), ha[2 + j])] = lab
                values += [(sa, float(sa), None), (sb, float(sb), None)]
            ra.append(row_a)
            rb.append(row_b)
    ra, rb, truth = _add_remove(rng, ra, rb, truth, 2)
    rng.shuffle(ra)
    return _emit(
        rng, "rs", rng.choice(["csv", "tsv", "jsonl", "markdown"]), ha, ra, hb, rb, truth, values, [], 2
    )


def _add_remove(rng, ra, rb, truth, nkey):
    if rng.random() < 0.3 and len(rb) > 2:
        gone = rb.pop(rng.randrange(len(rb)))
        k = rkey(tuple(gone[:nkey]))
        truth = {t: v for t, v in truth.items() if not t.startswith(k + "::")}
    if rng.random() < 0.3:
        extra = list(rb[0])
        extra[nkey - 1] = extra[nkey - 1] + " (new)"
        rb.append(extra)
    return ra, rb, truth


# --------------------------------------------------------------------------- family: segmentation ablation
SEG_VARIANTS = [
    "Baseline",
    "+ ASPP",
    "+ Edge head",
    "+ ASPP + Edge head",
    "+ Deep supervision",
    "+ CRF",
    "Ours (full)",
    "Ours w/o Edge",
    "Ours w/o ASPP",
]


def _pm(rng, mean, std, dec=2) -> str:
    style = rng.choice(["{m} ± {s}", "{m}±{s}", "{m} +- {s}", "{m} ({s})"])
    return style.format(m=_f(mean, dec), s=_f(std, dec))


def gen_seg(rng: random.Random) -> Case:
    variants = rng.sample(SEG_VARIANTS, rng.randint(4, 7))
    subsets = [("All", 1), ("Small", 1), ("Large", 1)]
    gpu_col = rng.random() < 0.7
    ha = (
        ["Variant"]
        + [f"{s} \u2191" for s, _ in subsets]
        + ["Params (M)", "FLOPs (G)", "Latency (ms)"]
        + (["GPU"] if gpu_col else [])
    )
    hb = list(ha)
    ra, rb, truth, values, hidden = [], [], {}, [], []
    hw_row = rng.randrange(len(variants)) if gpu_col and rng.random() < 0.35 else None
    miss_row = rng.randrange(len(variants)) if rng.random() < 0.3 else None
    hid_row = rng.randrange(len(variants)) if rng.random() < 0.4 else None
    for i, v in enumerate(variants):
        row_a, row_b = [v], [v]
        labs = []
        for j, (s, _pol) in enumerate(subsets):
            mean = rng.uniform(55, 85) - (10 if s == "Small" else 0)
            sa_, sb_ = rng.uniform(0.15, 0.6), rng.uniform(0.15, 0.6)
            band = math.sqrt((sa_**2 + sb_**2) / 2)
            u = rng.random()
            if i == hid_row:
                lab = "GAIN" if s == "All" else ("DROP" if s == "Small" else rng.choice(["GAIN", "NOISE"]))
            elif u < 0.2:
                lab = "GAIN"
            elif u < 0.35:
                lab = "DROP"
            elif u < 0.65:
                lab = "NOISE"
            else:
                lab = "SAME"
            if lab == "GAIN":
                d = band * rng.uniform(2.5, 6)
            elif lab == "DROP":
                d = -band * rng.uniform(2.5, 6) * (2 if i == hid_row else 1)
            elif lab == "NOISE":
                d = band * rng.uniform(-0.45, 0.45)
            else:
                d, sb_ = 0.0, sa_
            ca, cb = _pm(rng, mean, sa_), _pm(rng, mean + d, sb_)
            if lab == "NOISE" and float(_f(mean, 2)) == float(_f(mean + d, 2)):
                lab = "SAME"  # identical means: the verdict concerns the mean, not the spread
            if lab == "SAME":
                cb, sb_ = ca, sa_
            row_a.append(ca)
            row_b.append(cb)
            labs.append(lab)
            truth[mkey((v,), ha[1 + j])] = lab
            values += [
                (ca, float(_f(mean, 2)), float(_f(sa_, 2))),
                (cb, float(_f(mean + d, 2)), float(_f(sb_, 2))),
            ]
        if labs[0] != "DROP" and "DROP" in labs[1:]:
            hidden.append(rkey((v,)))
        params = rng.uniform(20, 90)
        flops = rng.uniform(40, 400)
        lat = rng.uniform(20, 120)
        pa, fa, la = _f(params, 1), _f(flops, 1), _f(lat, 1)
        pb, fb, lb = pa, fa, la
        tp = tf = tl = "SAME"
        if rng.random() < 0.15:
            pb = _f(params * rng.uniform(1.03, 1.2), 1)
            tp = "DROP"
        gpu_a = gpu_b = "V100"
        if i == hw_row:
            gpu_b = "A100"
            lb = _f(lat * rng.uniform(0.5, 0.8), 1)
            tl = "HW"
        elif rng.random() < 0.15:
            lb = _f(lat * rng.uniform(1.05, 1.3), 1)
            tl = "DROP"
        if i == miss_row:
            lb, tl = "", "MISSING"
        row_a += [pa, fa, la] + ([gpu_a] if gpu_col else [])
        row_b += [pb, fb, lb] + ([gpu_b] if gpu_col else [])
        for name, lab in zip(["Params (M)", "FLOPs (G)", "Latency (ms)"], [tp, tf, tl]):
            truth[mkey((v,), name)] = lab
        ra.append(row_a)
        rb.append(row_b)
    if rng.random() < 0.4:
        return _seg_long(rng, ha, ra, rb, truth, values)
    rng.shuffle(ra)
    return _emit(rng, "seg", rng.choice(["csv", "markdown", "tsv"]), ha, ra, hb, rb, truth, values, hidden, 1)


def _seg_long(rng, ha, ra, rb, truth, values) -> Case:
    """Same ablation, subsets as rows: key (subset, variant), one mIoU column."""
    names = {"All": "Overall", "Small": "Small", "Large": "Large"}
    h = ["Subset", "Variant", "mIoU \u2191"]
    la, lb, t2, hidden = [], [], {}, []
    for row_a, row_b in zip(ra, rb):
        v = row_a[0]
        labs = {}
        for j, s_ in enumerate(("All", "Small", "Large")):
            la.append([names[s_], v, row_a[1 + j]])
            lb.append([names[s_], v, row_b[1 + j]])
            lab = truth[mkey((v,), ha[1 + j])]
            labs[s_] = lab
            t2[mkey((names[s_], v), h[2])] = lab
        if labs["All"] != "DROP":
            hidden += [rkey((names[s_], v)) for s_ in ("Small", "Large") if labs[s_] == "DROP"]
    rng.shuffle(la)
    return _emit(
        rng, "seg", rng.choice(["csv", "markdown", "jsonl"]), h, la, list(h), lb, t2, values, hidden, 2
    )


# --------------------------------------------------------------------------- family: multi-seed fine-tuning
TASKS = ["SST-2", "MRPC", "RTE", "CoLA", "QNLI", "STS-B"]
FT_METHODS = ["Full FT", "LoRA", "Adapter", "Prefix", "BitFit", "IA3"]


def gen_seed(rng: random.Random) -> Case:
    tasks = rng.sample(TASKS, rng.randint(2, 3))
    methods = rng.sample(FT_METHODS, rng.randint(2, 4))
    nseed = rng.choice([3, 5])
    metrics = [("acc", 1, 2), ("f1", 1, 2), ("loss", -1, 4)]
    truth, raw_a, raw_b = {}, [], []
    for t in tasks:
        for m in methods:
            shifts = {}
            for name, pol, _ in metrics:
                sigma = rng.uniform(0.25, 0.6) if name != "loss" else rng.uniform(0.002, 0.006)
                u = rng.random()
                if u < 0.6:
                    lab, sh = "NOISE", 0.0
                elif u < 0.8:
                    lab, sh = "GAIN", pol * sigma * rng.uniform(3, 6)
                else:
                    lab, sh = "DROP", -pol * sigma * rng.uniform(3, 6)
                shifts[name] = (sigma, sh)
                truth[mkey((t, m), name)] = lab
            base = {"acc": rng.uniform(80, 94), "f1": rng.uniform(75, 92), "loss": rng.uniform(0.15, 0.4)}
            for raw, ver in ((raw_a, 0), (raw_b, 1)):
                for s in range(nseed):
                    rec = [t, m, str(s)]
                    for name, _, dec in metrics:
                        sigma, sh = shifts[name]
                        rec.append(_f(base[name] + ver * sh + rng.gauss(0, sigma), dec))
                    raw.append(rec)
    header = ["task", "method", "seed", "acc", "f1", "loss"]
    rng.shuffle(raw_a)
    rng.shuffle(raw_b)
    case = _emit(
        rng,
        "seed",
        rng.choice(["jsonl", "csv"]),
        header,
        raw_a,
        header,
        raw_b,
        truth,
        [(r[3], float(r[3]), None) for r in raw_a],
        [],
        2,
        shuffle_cols=False,
    )

    def order(raw):
        seen = []
        for r in raw:
            k = rkey((r[0], r[1]))
            if k not in seen:
                seen.append(k)
        return seen

    case.a_order = order(raw_a)
    # B rows were shuffled again inside _emit; recover their aggregated order from the text
    from expdiff.core import read_text

    tb = read_text(case.b, case.fmt)
    case.b_order = order([r for r in tb.rows])
    return case


# --------------------------------------------------------------------------- family: paper drafts
GEN_METHODS = ["DnCNN", "SwinIR", "Restormer", "NAFNet", "DiffIR", "MambaIR", "Ours"]
GEN_METRICS = [
    ("PSNR", 1, 2, (28, 36), (0.05, 0.3)),
    ("SSIM", 1, 4, (0.80, 0.97), (0.001, 0.006)),
    ("LPIPS", -1, 3, (0.05, 0.3), (0.002, 0.01)),
    ("FID", -1, 2, (8, 40), (0.2, 1.2)),
]


def _decorate(rng, fmt, mean_s, std_s, bold) -> str:
    if fmt == "latex":
        core = f"{mean_s}_{{\\pm {std_s}}}" if std_s else mean_s
        core = f"\\mathbf{{{core}}}" if bold else core
        return f"${core}$" + (rng.choice(["", "", "$^\\dagger$"]))
    body = f"{mean_s} ± {std_s}" if std_s else mean_s
    if rng.random() < 0.2 and std_s:
        body = f"{mean_s} ({std_s})"
    if bold:
        body = f"**{body}**"
    return body + rng.choice(["", "", "*"])


def gen_paper(rng: random.Random) -> Case:
    fmt = rng.choice(["latex", "markdown"])
    methods = rng.sample(GEN_METHODS, rng.randint(4, 6))
    data = rng.sample(["Set5", "Urban100", "SIDD", "GoPro", "Rain100L"], rng.randint(1, 2))
    metrics = rng.sample(GEN_METRICS, rng.randint(3, 4))
    with_std = rng.random() < 0.7
    ha = ["Dataset", "Method"] + [
        n + (" \u2191" if p > 0 else " \u2193") if rng.random() < 0.6 else n for n, p, *_ in metrics
    ]
    if fmt == "latex":
        ha = [h.replace(" \u2191", " $\\uparrow$").replace(" \u2193", " $\\downarrow$") for h in ha]
    hb = list(ha)
    ra, rb, truth, values = [], [], {}, []
    for d in data:
        for m in methods:
            row_a, row_b = [d, m], [d, m]
            for j, (_name, pol, dec, rngv, rngs) in enumerate(metrics):
                mean = rng.uniform(*rngv)
                sa_ = rng.uniform(*rngs) if with_std else 0.0
                sb_ = rng.uniform(*rngs) if with_std else 0.0
                band = math.sqrt((sa_**2 + sb_**2) / 2) if with_std else 0.0
                unit = abs(mean) * 0.01
                u = rng.random()
                if u < 0.2:
                    lab, d_ = "GAIN", pol * max(band * rng.uniform(2.5, 5), unit * rng.uniform(1, 3))
                elif u < 0.35:
                    lab, d_ = "DROP", -pol * max(band * rng.uniform(2.5, 5), unit * rng.uniform(1, 3))
                elif u < 0.6 and with_std:
                    lab, d_ = "NOISE", band * rng.uniform(-0.45, 0.45)
                else:
                    lab, d_ = "SAME", 0.0
                if lab == "SAME":
                    sb_ = sa_
                ma, mb = _f(mean, dec), _f(mean + d_, dec)
                ssa = _f(sa_, dec) if with_std else ""
                ssb = _f(sb_, dec) if with_std else ""
                if ma == mb:
                    lab = "SAME"  # identical means: the verdict concerns the mean, not the spread
                ca = _decorate(rng, fmt, ma, ssa, rng.random() < 0.15)
                cb = _decorate(rng, fmt, mb, ssb, rng.random() < 0.15)
                row_a.append(ca)
                row_b.append(cb)
                truth[mkey((d, m), ha[2 + j])] = lab
                values += [
                    (ca, float(ma), float(ssa) if ssa else None),
                    (cb, float(mb), float(ssb) if ssb else None),
                ]
            ra.append(row_a)
            rb.append(row_b)
    rng.shuffle(ra)
    return _emit(rng, "paper", fmt, ha, ra, hb, rb, truth, values, [], 2)


FAMILIES = {"rs": gen_rs, "seg": gen_seg, "seed": gen_seed, "paper": gen_paper}


def generate(n_per_family: int = 60, seed: int = 2026) -> List[Case]:
    cases = []
    for fam, fn in FAMILIES.items():
        rng = random.Random(f"{seed}-{fam}")
        cases += [fn(rng) for _ in range(n_per_family)]
    return cases


def big_table(n_rows: int, seed: int = 0, shift: float = 0.0) -> Tuple[str, str]:
    """Two large CSV versions (n_rows each) for throughput measurement."""
    rng = random.Random(seed)
    header = [
        "dataset",
        "method",
        "variant",
        "OA",
        "AA",
        "Kappa",
        "mIoU",
        "F1",
        "RMSE",
        "Latency (ms)",
        "Params (M)",
    ]
    la, lb = [",".join(header)], [",".join(header)]
    for i in range(n_rows):
        key = f"D{i % 37},M{i // 37 % 101},v{i}"
        va, vb = [], []
        for _j in range(8):
            m, s = rng.uniform(50, 99), rng.uniform(0.1, 0.8)
            d = rng.choice([0.0, 0.0, rng.uniform(-2, 2)])
            va.append(f"{m:.2f} ± {s:.2f}")
            vb.append(f"{m + d:.2f} ± {s:.2f}")
        la.append(key + "," + ",".join(va))
        lb.append(key + "," + ",".join(vb))
    body_b = lb[1:]
    rng.shuffle(body_b)
    return "\n".join(la) + "\n", "\n".join([lb[0]] + body_b) + "\n"
