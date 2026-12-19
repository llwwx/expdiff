"""Generate publication-grade figures (800 dpi PNG + vector EPS) and README terminal demo SVG.

Visual design draws on public top-venue layout principles (modular rounded panels, direct
failure-mode contrast, clean check/callout badges, restrained Okabe-Ito colorblind-safe palette).
All colours are opaque RGB tints (legend.framealpha=1.0) so PostScript EPS export is 100% vector
with zero transparency warnings.
"""

from __future__ import annotations

import json
from html import escape
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np

from expdiff import diff_tables, read_path
from expdiff.render import PALETTE, fmt_delta, render_terminal

ROOT = Path(__file__).resolve().parents[1]
FIG_DIR = ROOT / "figures"
ASSET_DIR = ROOT / "assets"
RES_DIR = ROOT / "benchmarks/results"

# Okabe-Ito palette + pre-blended opaque tints (EPS-safe: no alpha channel needed)
C_UP = PALETTE["IMPROVED"]  # #009E73
C_DOWN = PALETTE["REGRESSED"]  # #D55E00
C_NOISE = PALETTE["NOISE"]  # #8C8C8C
C_CHG = PALETTE["CHANGED"]  # #0072B2
C_SAME = PALETTE["UNCHANGED"]  # #BDBDBD
C_ANOM = PALETTE["ANOMALY"]  # #CC79A7
C_INK = "#1F2937"
C_MUTED = "#52606D"
C_GRID = "#E5E7EB"
C_BG_LIGHT = "#F8FAFC"


def mix(hex_c: str, t: float) -> str:
    """Blend hex_c toward white (t=0 -> white, t=1 -> hex_c) as an opaque hex string."""
    t = max(0.0, min(1.0, t))
    rgb = [round(255 + (int(hex_c[i : i + 2], 16) - 255) * t) for i in (1, 3, 5)]
    return "#{:02X}{:02X}{:02X}".format(*rgb)


plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
        "axes.edgecolor": "#CBD5E1",
        "axes.linewidth": 0.8,
        "xtick.color": C_INK,
        "ytick.color": C_INK,
        "text.color": C_INK,
        "savefig.facecolor": "#FFFFFF",
        "legend.framealpha": 1.0,
        "ps.fonttype": 42,
        "pdf.fonttype": 42,
    }
)


def save_both(fig: plt.Figure, stem: str) -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    png_path = FIG_DIR / f"{stem}.png"
    eps_path = FIG_DIR / f"{stem}.eps"
    fig.savefig(png_path, dpi=800, bbox_inches="tight", pad_inches=0.10, facecolor="#FFFFFF")
    fig.savefig(eps_path, format="eps", bbox_inches="tight", pad_inches=0.10, facecolor="#FFFFFF")
    plt.close(fig)
    png_kb = png_path.stat().st_size / 1024
    eps_kb = eps_path.stat().st_size / 1024
    print(f"Saved {png_path.name} ({png_kb:.0f} KB) + {eps_path.name} ({eps_kb:.0f} KB)")


def panel_label(
    ax: plt.Axes, letter: str, title: str, x: float = 0.0, y: float = 1.06, gap: float = 0.055
) -> None:
    ax.text(
        x,
        y,
        letter,
        transform=ax.transAxes,
        fontsize=12.0,
        fontweight="bold",
        va="bottom",
        ha="left",
        color="#111827",
    )
    ax.text(
        x + gap,
        y,
        title,
        transform=ax.transAxes,
        fontsize=10.0,
        fontweight="bold",
        va="bottom",
        ha="left",
        color=C_INK,
    )


def rbox(ax, x, y, w, h, fc, ec, lw=1.0, r=0.014, ls="-", zorder=2):
    p = mpatches.FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle=f"round,pad=0.003,rounding_size={r}",
        facecolor=fc,
        edgecolor=ec,
        linewidth=lw,
        linestyle=ls,
        zorder=zorder,
    )
    ax.add_patch(p)
    return p


# ------------------------------------------------------------------ Fig 1: Overview & Failure Taxonomy
def make_fig1() -> None:
    fig = plt.figure(figsize=(12.2, 6.6))
    gs = fig.add_gridspec(2, 1, height_ratios=[1.12, 1.28], hspace=0.24)

    ax = fig.add_subplot(gs[0])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    ax.text(0.0, 0.98, "a", fontsize=12.5, fontweight="bold", va="top", ha="left", color="#111827")
    ax.text(
        0.022,
        0.98,
        "expdiff zero-dependency architecture (5 Python stdlib modules + parity-tested JS engine)",
        fontsize=10.5,
        fontweight="bold",
        va="top",
        ha="left",
        color=C_INK,
    )

    stages = [
        (
            0.004,
            0.19,
            0.168,
            0.68,
            mix(C_CHG, 0.07),
            C_CHG,
            "Inputs (auto-sniff)",
            [
                "CSV / TSV tables",
                "JSONL raw seed logs",
                "Markdown pipe tables",
                "LaTeX booktabs",
                "(\\multirow, ±, **bold**)",
            ],
        ),
        (
            0.194,
            0.19,
            0.178,
            0.68,
            mix(C_CHG, 0.11),
            C_CHG,
            "M1  Parse & Align",
            [
                "Single-pass fast parser",
                "Sorted seed averaging",
                "Key column inference",
                "\\multirow fill-down",
                "Duplicate-key isolation",
            ],
        ),
        (
            0.394,
            0.19,
            0.184,
            0.68,
            mix(C_ANOM, 0.09),
            C_ANOM,
            "M2  Polarity & Scale",
            [
                "CLI > ↑↓ > Lexicon",
                "Conflicting marks → 0",
                "Per-cell [0,1] vs [0,100]",
                "50×–200× ratio guard",
                "Actionable ×100 hint",
            ],
        ),
        (
            0.600,
            0.19,
            0.178,
            0.68,
            mix(C_UP, 0.09),
            C_UP,
            "M3  Noise & Audits",
            [
                "Pooled-σ band (k = 2.0)",
                "±1σ overlap → NOISE",
                "Hidden subgroup check",
                "Hardware & cost audits",
                "Order-invariant JSON",
            ],
        ),
        (
            0.800,
            0.19,
            0.196,
            0.68,
            mix(C_DOWN, 0.07),
            C_INK,
            "Outputs & CI Gate",
            [
                "ANSI / ASCII terminal",
                "Markdown PR summary",
                "LaTeX booktabs (bold/ul)",
                "SVG heatmap & JSON",
                "Offline static web demo",
            ],
        ),
    ]
    for idx, (x, y, w, h, fc, ec, head, bullets) in enumerate(stages):
        rbox(ax, x, y, w, h, fc, ec, lw=1.05, r=0.013)
        rbox(ax, x + 0.005, y + h - 0.145, w - 0.010, 0.130, mix(ec, 0.22), "none", lw=0, r=0.009, zorder=3)
        ax.text(
            x + w / 2,
            y + h - 0.080,
            head,
            ha="center",
            va="center",
            fontsize=8.3,
            fontweight="bold",
            color=C_INK,
            zorder=4,
        )
        for bi, btxt in enumerate(bullets):
            ax.text(
                x + 0.010,
                y + h - 0.225 - bi * 0.100,
                f"• {btxt}",
                ha="left",
                va="center",
                fontsize=7.2,
                color=C_INK,
                zorder=4,
            )
        if idx < len(stages) - 1:
            ax.annotate(
                "",
                xy=(stages[idx + 1][0] - 0.004, y + h / 2),
                xytext=(x + w + 0.004, y + h / 2),
                arrowprops=dict(arrowstyle="-|>,head_width=0.22,head_length=0.30", color=C_MUTED, lw=1.25),
                zorder=5,
            )

    rbox(ax, 0.004, 0.015, 0.992, 0.130, C_BG_LIGHT, "#CBD5E1", lw=0.85, r=0.010)
    ax.text(
        0.5,
        0.102,
        "Verified Formal Invariants:   (1) Reflexivity: diff(T, T) = 100% UNCHANGED    |    "
        "(2) Bit-exact Row & Column Permutation Invariance (incl. seeds)",
        ha="center",
        va="center",
        fontsize=7.4,
        fontweight="bold",
        color=C_INK,
        zorder=4,
    )
    ax.text(
        0.5,
        0.052,
        "(3) Version-Swap Antisymmetry: A↔B flips IMPROVED↔REGRESSED & negates Δ    |    "
        "(4) Python ↔ JS 100% Exact Parity (256 benchmark & edge cases)",
        ha="center",
        va="center",
        fontsize=7.4,
        color=C_MUTED,
        zorder=4,
    )

    ax2 = fig.add_subplot(gs[1])
    ax2.set_xlim(0, 1)
    ax2.set_ylim(0, 1)
    ax2.axis("off")
    ax2.text(0.0, 0.98, "b", fontsize=12.5, fontweight="bold", va="top", ha="left", color="#111827")
    ax2.text(
        0.022,
        0.98,
        "Six silent table-diff traps caught by expdiff (drawn directly from examples/broken/)",
        fontsize=10.5,
        fontweight="bold",
        va="top",
        ha="left",
        color=C_INK,
    )

    cols = [
        (0.004, "Failure Mode"),
        (0.156, "Raw Table Snippet (A → B)"),
        (0.432, "Naive Diff (git / v2 − v1)"),
        (0.652, "expdiff Semantic Verdict & Audit"),
    ]
    rbox(ax2, 0.004, 0.79, 0.992, 0.11, "#EFF3F8", "#CBD5E1", lw=0.8, r=0.008)
    for cx, cname in cols:
        ax2.text(cx + 0.008, 0.845, cname, ha="left", va="center", fontsize=8.3, fontweight="bold", zorder=4)

    rows = [
        (
            "01 Scale mismatch",
            "OA: 0.8942  →  89.10",
            "False gain: +88.21  [X]",
            "ANOMALY  SCALE_MISMATCH (hint: −0.32)",
            C_ANOM,
        ),
        (
            "02 Polarity trap",
            "RMSE: 2.104  →  2.391",
            "False gain: +0.287  [X]",
            "REGRESSED  (RMSE ↓ polarity inferred)",
            C_DOWN,
        ),
        (
            "03 Reorder & ±",
            "Rows reversed, cols swapped, ±→+-",
            "100% lines changed  [X]",
            "IMPROVED (+0.92 mIoU), 0 false diffs",
            C_UP,
        ),
        (
            "04 Seed noise",
            "Acc: 94.12±0.65  →  94.16±0.65",
            "False gain: +0.04  [X]",
            "NOISE  (|+0.04| ≤ 2.0 × pooled σ = 1.30)",
            C_NOISE,
        ),
        (
            "05 Hidden subgroup",
            "Overall +0.80,  Hard −8.50",
            "Looks improved overall  [X]",
            "HIDDEN_REGRESSION  (CI gate: FAIL)",
            C_DOWN,
        ),
        (
            "06 Unfair overhead",
            "Latency: 18.4 (V100) → 11.2 (A100)",
            "False −39% speedup  [X]",
            "ANOMALY  HW_CHANGED + OVERHEAD_MISSING",
            C_ANOM,
        ),
    ]
    row_h = 0.118
    for i, (mode, snip, naive, sem, col) in enumerate(rows):
        y = 0.775 - (i + 1) * (row_h + 0.008)
        bg = "#FFFFFF" if i % 2 == 0 else "#FAFBFD"
        rbox(ax2, 0.004, y, 0.992, row_h, bg, "#E2E8F0", lw=0.6, r=0.006)
        ax2.text(
            0.012, y + row_h / 2, mode, ha="left", va="center", fontsize=7.9, fontweight="bold", zorder=4
        )
        ax2.text(
            0.164, y + row_h / 2, snip, ha="left", va="center", fontsize=7.5, family="monospace", zorder=4
        )
        rbox(
            ax2,
            0.435,
            y + 0.018,
            0.208,
            row_h - 0.036,
            mix(C_DOWN, 0.10),
            mix(C_DOWN, 0.45),
            lw=0.7,
            r=0.006,
            zorder=3,
        )
        ax2.text(
            0.443,
            y + row_h / 2,
            naive,
            ha="left",
            va="center",
            fontsize=7.4,
            color="#8C3D00",
            fontweight="bold",
            zorder=4,
        )
        rbox(ax2, 0.655, y + 0.018, 0.336, row_h - 0.036, mix(col, 0.12), col, lw=0.85, r=0.006, zorder=3)
        ax2.text(
            0.663,
            y + row_h / 2,
            sem,
            ha="left",
            va="center",
            fontsize=7.4,
            color=C_INK,
            fontweight="bold",
            zorder=4,
        )

    save_both(fig, "fig1_overview")


# ------------------------------------------------------------------ Fig 2: Ablation & Noise Sweep
def make_fig2() -> None:
    ab = json.loads((RES_DIR / "ablation.json").read_text(encoding="utf-8"))
    v0, cur = ab["v0"], ab["current"]

    fig = plt.figure(figsize=(12.6, 7.6))
    gs = fig.add_gridspec(2, 2, height_ratios=[1.18, 1.0], width_ratios=[1.18, 1.0], hspace=0.36, wspace=0.40)

    ax1 = fig.add_subplot(gs[0, :])
    mod_specs = [
        ("full model", "Full model (upgraded)"),
        ("M4 overhead audit off", "− M4 Overhead audit"),
        ("M4 subgroup audit off", "− M4 Subgroup audit"),
        ("M2 scale guard off", "− M2 Scale guard"),
        ("M2 polarity off (naive v2-v1 sign)", "− M2 Polarity lexicon"),
        ("M3 noise band off", "− M3 Noise band"),
        ("M1 seed aggregation off", "− M1 Seed aggregation"),
        ("M1 composite cells off (float() only)", "− M1 Composite parser"),
        ("M1 semantic alignment off (row position)", "− M1 Key alignment"),
        ("M1 all off", "− M1 All (naive baseline)"),
    ]
    labels = [s[1] for s in mod_specs][::-1]
    accs = [cur["modules"][s[0]]["verdict_accuracy"] for s in mod_specs][::-1]
    gates = [cur["modules"][s[0]]["gate"]["f1"] for s in mod_specs][::-1]
    y = np.arange(len(labels))
    h = 0.36
    b1 = ax1.barh(y + h / 2, accs, height=h, color=C_CHG, label="Verdict Accuracy", edgecolor="none")
    b2 = ax1.barh(y - h / 2, gates, height=h, color=C_UP, label="CI Gate F1", edgecolor="none")
    ax1.axvline(cur["modules"]["full model"]["verdict_accuracy"], color=C_CHG, ls="--", lw=0.8)
    for bar, val in zip(b1, accs):
        ax1.text(
            val + 0.008,
            bar.get_y() + bar.get_height() / 2,
            f"{val:.3f}",
            va="center",
            ha="left",
            fontsize=7.6,
            color=C_INK,
            fontweight="bold" if val > 0.99 else "normal",
        )
    for bar, val in zip(b2, gates):
        ax1.text(
            val + 0.008,
            bar.get_y() + bar.get_height() / 2,
            f"{val:.3f}",
            va="center",
            ha="left",
            fontsize=7.6,
            color=C_MUTED,
        )

    for txt, xy, xytext, col, tc in (
        ("Hidden-sub F1: 1.00 → 0.00", (0.994, 7 - h / 2), (0.48, 7.0), C_DOWN, "#8C3D00"),
        ("Meas-error F1: 1.00 → 0.11", (0.953, 6 + h / 2), (0.48, 6.0), C_ANOM, "#7A2E62"),
        ("Noise FA: 2.45% → 99.9%", (0.836, 4 + h / 2), (0.48, 4.0), C_DOWN, "#8C3D00"),
    ):
        ax1.annotate(
            txt,
            xy=xy,
            xytext=xytext,
            fontsize=7.6,
            color=tc,
            fontweight="bold",
            va="center",
            bbox=dict(boxstyle="round,pad=0.22", facecolor="#FFFFFF", edgecolor=col, lw=0.9),
            arrowprops=dict(arrowstyle="-|>", color=col, lw=1.0),
        )
    ax1.set_yticks(y)
    ax1.set_yticklabels(labels, fontsize=8.4)
    ax1.set_xlim(0.0, 1.08)
    ax1.set_xlabel("Score on 240-case injected-truth benchmark (8,210 cells)", fontsize=8.8)
    ax1.grid(axis="x", color=C_GRID, ls="--", lw=0.6)
    ax1.set_axisbelow(True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="lower right", frameon=True, facecolor="#FFFFFF", edgecolor="#CBD5E1", fontsize=8.3)
    panel_label(
        ax1, "a", "Module-level ablation: every mechanism contributes measurably", x=0.0, y=1.05, gap=0.025
    )

    ax2 = fig.add_subplot(gs[1, 0])
    ks = [0.5, 1.0, 1.5, 2.0, 2.5, 3.0]
    acc_k = [cur["noise"][f"std k={k}"]["verdict_accuracy"] for k in ks]
    gate_k = [cur["noise"][f"std k={k}"]["gate"]["f1"] for k in ks]
    fa_k = [cur["noise"][f"std k={k}"]["noise_false_alarm_rate"] for k in ks]
    welch_acc = v0["noise"]["welch k=1.0"]["verdict_accuracy"]
    welch_fa = v0["noise"]["welch k=1.0"]["noise_false_alarm_rate"]

    ax2.plot(ks, acc_k, "o-", color=C_CHG, lw=2.0, ms=5.5, label="Verdict Accuracy")
    ax2.plot(ks, gate_k, "s--", color=C_UP, lw=1.8, ms=5.0, label="CI Gate F1")
    ax2.scatter(
        [2.0],
        [cur["noise"]["std k=2.0"]["verdict_accuracy"]],
        s=135,
        facecolors="none",
        edgecolors=C_DOWN,
        lw=1.8,
        zorder=6,
    )
    ax2.scatter(
        [2.0],
        [welch_acc],
        marker="D",
        s=45,
        color=C_ANOM,
        zorder=6,
        label=f"Welch t-test (v0: {welch_acc:.4f})",
    )
    ax2.axvline(2.0, color=C_DOWN, ls=":", lw=1.0)
    ax2.annotate(
        "Selected k = 2.0\n(±1σ bars overlap)\nAcc = 0.9942\nNoise FA = 2.45%",
        xy=(2.0, 0.9942),
        xytext=(2.18, 0.946),
        fontsize=7.5,
        fontweight="bold",
        color=C_INK,
        bbox=dict(boxstyle="round,pad=0.3", facecolor=mix(C_UP, 0.12), edgecolor=C_UP, lw=0.85),
        arrowprops=dict(arrowstyle="-|>", color=C_INK, lw=0.9),
    )
    ax2.set_ylim(0.922, 1.006)
    ax2.set_xlim(0.35, 3.15)
    ax2.set_xticks(ks)
    ax2.set_xlabel("Noise band multiplier  k  (|Δ| ≤ k · pooled σ)", fontsize=8.6)
    ax2.set_ylabel("Accuracy / Gate F1", fontsize=8.6, color=C_CHG)
    ax2.grid(color=C_GRID, ls="--", lw=0.6)
    ax2.spines["top"].set_visible(False)

    ax2r = ax2.twinx()
    ax2r.plot(
        ks, [x * 100 for x in fa_k], "^:", color=C_DOWN, lw=1.6, ms=5.0, label="Noise False-Alarm % (right)"
    )
    ax2r.scatter([2.0], [welch_fa * 100], marker="D", s=30, color=C_ANOM, zorder=5)
    ax2r.set_ylabel("Noise False-Alarm Rate (%)", fontsize=8.6, color=C_DOWN)
    ax2r.set_ylim(-2, 37)
    ax2r.spines["top"].set_visible(False)
    ax2r.tick_params(axis="y", colors=C_DOWN)
    h1, l1 = ax2.get_legend_handles_labels()
    h2, l2 = ax2r.get_legend_handles_labels()
    ax2.legend(
        h1 + h2,
        l1 + l2,
        loc="lower left",
        bbox_to_anchor=(0.01, 0.01),
        fontsize=7.1,
        frameon=True,
        facecolor="#FFFFFF",
        edgecolor="#CBD5E1",
    )
    panel_label(ax2, "b", "Noise threshold sweep: k = 2.0 beats Welch t-test", x=0.0, y=1.06, gap=0.048)

    ax3 = fig.add_subplot(gs[1, 1])
    metrics_lbl = ["Verdict\nAccuracy", "Meas-Error\nF1", "Hidden-Sub\nF1", "1 − Noise FA\n(Specificity)"]
    before = [
        v0["modules"]["full model"]["verdict_accuracy"],
        v0["modules"]["full model"]["measurement_error"]["f1"],
        v0["modules"]["full model"]["hidden_subgroup"]["f1"],
        1.0 - v0["modules"]["full model"]["noise_false_alarm_rate"],
    ]
    after = [
        cur["modules"]["full model"]["verdict_accuracy"],
        cur["modules"]["full model"]["measurement_error"]["f1"],
        cur["modules"]["full model"]["hidden_subgroup"]["f1"],
        1.0 - cur["modules"]["full model"]["noise_false_alarm_rate"],
    ]
    x = np.arange(len(metrics_lbl))
    w = 0.35
    r1 = ax3.bar(x - w / 2, before, width=w, color=C_SAME, label="v0 (before upgrades)")
    r2 = ax3.bar(x + w / 2, after, width=w, color=C_UP, label="v1 / v2 (after upgrades)")
    for b, v in zip(r1, before):
        ax3.text(
            b.get_x() + b.get_width() / 2,
            v + 0.008,
            f"{v:.3f}",
            ha="center",
            va="bottom",
            fontsize=7.5,
            color=C_MUTED,
        )
    for b, v in zip(r2, after):
        ax3.text(
            b.get_x() + b.get_width() / 2,
            v + 0.008,
            f"{v:.3f}",
            ha="center",
            va="bottom",
            fontsize=7.7,
            fontweight="bold",
            color=C_INK,
        )
    ax3.set_xticks(x)
    ax3.set_xticklabels(metrics_lbl, fontsize=8.2)
    ax3.set_ylim(0.74, 1.09)
    ax3.set_ylabel("Score", fontsize=8.6)
    ax3.grid(axis="y", color=C_GRID, ls="--", lw=0.6)
    ax3.set_axisbelow(True)
    ax3.spines["top"].set_visible(False)
    ax3.spines["right"].set_visible(False)
    ax3.legend(
        loc="upper center", ncol=2, fontsize=7.4, frameon=True, facecolor="#FFFFFF", edgecolor="#CBD5E1"
    )
    panel_label(ax3, "c", "Before vs. after evidence-driven upgrades", x=0.0, y=1.06, gap=0.055)

    save_both(fig, "fig2_ablation")


# ------------------------------------------------------------------ Fig 3: Honest Performance & Code Size
def make_fig3() -> None:
    perf = json.loads((RES_DIR / "perf_compare.json").read_text(encoding="utf-8"))
    vers = perf["versions"]

    fig = plt.figure(figsize=(13.6, 4.7))
    gs = fig.add_gridspec(1, 3, width_ratios=[1.08, 1.15, 1.10], wspace=0.46)

    # Panel a: Apples-to-apples 10k-row runtime (v0 vs v1 vs v2, core vs full)
    ax1 = fig.add_subplot(gs[0])
    vtags = ["v0\n(pre-upgrade)", "v1\n(reference)", "v2\n(refactored)"]
    full_t = [
        next(x["seconds"] for x in vers[k]["throughput"] if x["rows"] == 10000) for k in ("v0", "v1", "v2")
    ]
    core_t = [vers[k]["core_only_10k"]["seconds"] for k in ("v0", "v1", "v2")]
    x = np.arange(len(vtags))
    w = 0.36
    b_full = ax1.bar(x - w / 2, full_t, width=w, color=C_CHG, label="Full pipeline (+to_dict)")
    b_core = ax1.bar(x + w / 2, core_t, width=w, color=C_UP, label="Core diff only")
    for b, t in zip(b_full, full_t):
        ax1.text(
            b.get_x() + b.get_width() * 0.45,
            t + 0.12,
            f"{t:.2f}s",
            ha="center",
            va="bottom",
            fontsize=7.3,
            color=C_INK,
        )
    for b, t in zip(b_core, core_t):
        ax1.text(
            b.get_x() + b.get_width() * 0.56,
            t + 0.12,
            f"{t:.2f}s",
            ha="center",
            va="bottom",
            fontsize=7.4,
            fontweight="bold",
            color="#005C43",
        )
    core_spd = core_t[1] / core_t[2]
    full_spd = full_t[1] / full_t[2]
    ax1.annotate(
        f"vs. v1 reference:\n{core_spd:.1f}× faster core\n{full_spd:.1f}× faster full",
        xy=(2 + w / 2, core_t[2] + 0.55),
        xytext=(1.05, max(full_t) * 0.72),
        fontsize=7.6,
        fontweight="bold",
        color="#005C43",
        bbox=dict(boxstyle="round,pad=0.30", facecolor=mix(C_UP, 0.13), edgecolor=C_UP, lw=0.85),
        arrowprops=dict(arrowstyle="-|>", color=C_UP, lw=1.2, connectionstyle="arc3,rad=0.16"),
    )
    ax1.set_xticks(x)
    ax1.set_xticklabels(vtags, fontsize=8.0)
    ax1.set_ylim(0, max(full_t) * 1.24)
    ax1.set_ylabel("Wall time on 10,000 rows / 80k cells (s)", fontsize=8.4)
    ax1.grid(axis="y", color=C_GRID, ls="--", lw=0.6)
    ax1.set_axisbelow(True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="upper right", fontsize=7.3, frameon=True, facecolor="#FFFFFF", edgecolor="#CBD5E1")
    panel_label(ax1, "a", "10k-row runtime (v0 vs. v1 vs. v2)", x=-0.02, y=1.06, gap=0.072)

    # Panel b: Linear scaling of v2 (2k -> 100k rows) + peak memory
    ax2 = fig.add_subplot(gs[1])
    tp_v2 = vers["v2"]["throughput"]
    rows_k = [p["rows"] / 1000.0 for p in tp_v2]
    secs = [p["seconds"] for p in tp_v2]
    mems = [p["peak_mib"] for p in tp_v2]
    v1_mem10 = next(x["peak_mib"] for x in vers["v1"]["throughput"] if x["rows"] == 10000)
    ax2.plot(rows_k, secs, "o-", color=C_CHG, lw=2.0, ms=5.5, label="v2 Full runtime (s)")
    slope = secs[1] / rows_k[1]
    ax2.plot([0, 100], [0, slope * 100], ":", color=C_NOISE, lw=1.1, label="Linear O(N) trend")
    offsets = [(3.5, -0.05, "left"), (6.0, -0.05, "left"), (4.5, -0.50, "left"), (-3.0, 0.45, "right")]
    for rk, s, (dx, dy, ha) in zip(rows_k, secs, offsets):
        ax2.text(
            rk + dx, s + dy, f"{s:.2f}s", ha=ha, va="center", fontsize=7.5, color=C_CHG, fontweight="bold"
        )
    ax2.set_xlabel("Table size (thousands of rows × 8 metrics)", fontsize=8.4)
    ax2.set_ylabel("Wall time (s)", fontsize=8.4, color=C_CHG)
    ax2.set_xlim(-4, 108)
    ax2.set_ylim(-0.3, max(secs) * 1.18)
    ax2.grid(color=C_GRID, ls="--", lw=0.6)
    ax2.spines["top"].set_visible(False)

    ax2r = ax2.twinx()
    ax2r.plot(rows_k, mems, "s--", color=C_ANOM, lw=1.6, ms=4.8, label="v2 Peak RAM (MiB, right)")
    ax2r.scatter(
        [10],
        [v1_mem10],
        marker="x",
        s=55,
        color=C_DOWN,
        lw=1.8,
        zorder=6,
        label=f"v1 Peak RAM @10k ({v1_mem10:.1f} MiB)",
    )
    ax2r.set_ylabel("Peak traced memory (MiB)", fontsize=8.4, color=C_ANOM)
    ax2r.set_ylim(-20, max(mems) * 1.16)
    ax2r.spines["top"].set_visible(False)
    ax2r.tick_params(axis="y", colors=C_ANOM)
    h1, l1 = ax2.get_legend_handles_labels()
    h2, l2 = ax2r.get_legend_handles_labels()
    ax2.legend(
        h1 + h2,
        l1 + l2,
        loc="upper left",
        fontsize=7.0,
        frameon=True,
        facecolor="#FFFFFF",
        edgecolor="#CBD5E1",
    )
    panel_label(ax2, "b", "O(N) scaling (2k–100k rows)", x=-0.02, y=1.06, gap=0.072)

    # Panel c: Honest code-size comparison by lexical tokens (invariant to line wrapping, E501 <= 110)
    ax3 = fig.add_subplot(gs[2])
    v_labels = ["v0\n(6 mods)", "v1\n(6 mods)", "v2\n(5 mods)"]
    eng_tok = [
        vers["v0"]["loc"]["files"]["parse.py"]["tokens"] + vers["v0"]["loc"]["files"]["audit.py"]["tokens"],
        vers["v1"]["loc"]["files"]["parse.py"]["tokens"] + vers["v1"]["loc"]["files"]["audit.py"]["tokens"],
        vers["v2"]["loc"]["files"]["core.py"]["tokens"],
    ]
    ren_tok = [vers[k]["loc"]["files"]["render.py"]["tokens"] for k in ("v0", "v1", "v2")]
    cli_tok = [vers[k]["loc"]["tokens"] - eng_tok[i] - ren_tok[i] for i, k in enumerate(("v0", "v1", "v2"))]
    y3 = np.arange(len(v_labels))
    ax3.barh(y3, eng_tok, height=0.46, color=C_CHG, label="Core engine")
    ax3.barh(y3, ren_tok, left=eng_tok, height=0.46, color=C_UP, label="Renderers")
    ax3.barh(
        y3, cli_tok, left=np.array(eng_tok) + np.array(ren_tok), height=0.46, color=C_ANOM, label="CLI & init"
    )
    t_v0, t_v1, t_v2 = (vers[k]["loc"]["tokens"] for k in ("v0", "v1", "v2"))
    pct_tok = (1.0 - t_v2 / t_v1) * 100.0
    pct_chr = (1.0 - vers["v2"]["loc"]["chars"] / vers["v1"]["loc"]["chars"]) * 100.0
    notes = [
        f"{t_v0:,}  ({vers['v0']['loc']['lines_over_110']} >110ch)",
        f"{t_v1:,}  ({vers['v1']['loc']['lines_over_110']} >110ch)",
        f"{t_v2:,}  (−{pct_tok:.1f}% tok,\n−{pct_chr:.1f}% ch, 0 >110ch)",
    ]
    for i, (tot, note) in enumerate(zip((t_v0, t_v1, t_v2), notes)):
        ax3.text(
            tot + 180,
            i,
            note,
            va="center",
            ha="left",
            fontsize=7.4,
            fontweight="bold" if i == 2 else "normal",
            color=C_INK,
        )
    ax3.axvline(t_v1, color=C_NOISE, ls="--", lw=0.9)
    ax3.set_yticks(y3)
    ax3.set_yticklabels(v_labels, fontsize=8.2)
    ax3.set_xlim(0, 19500)
    ax3.set_ylim(-0.55, 2.95)
    ax3.set_xlabel("Lexical code tokens (wrapping-invariant)", fontsize=8.4)
    ax3.grid(axis="x", color=C_GRID, ls="--", lw=0.6)
    ax3.set_axisbelow(True)
    ax3.spines["top"].set_visible(False)
    ax3.spines["right"].set_visible(False)
    ax3.legend(
        loc="upper center",
        ncol=3,
        fontsize=7.0,
        columnspacing=0.8,
        handletextpad=0.4,
        frameon=True,
        facecolor="#FFFFFF",
        edgecolor="#CBD5E1",
    )
    panel_label(ax3, "c", "Honest code size (E501 ≤ 110)", x=-0.02, y=1.06, gap=0.072)

    save_both(fig, "fig3_perf_sloc")


# ------------------------------------------------------------------ Fig 4: Multi-panel Case Heatmaps
def _draw_case_matrix(ax: plt.Axes, case_dir: Path, letter: str, subtitle: str) -> None:
    v1_p, v2_p = next(case_dir.glob("v1.*")), next(case_dir.glob("v2.*"))
    rep = diff_tables(read_path(str(v1_p)), read_path(str(v2_p)))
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
    n_r, n_c = len(rows), len(metrics)

    ax.set_xlim(-0.05, n_c + 0.05)
    y_bot = max(n_r, 3.2) + 0.85
    ax.set_ylim(-0.48, y_bot)
    ax.invert_yaxis()
    ax.axis("off")

    for j, m in enumerate(metrics):
        pol = next((c.polarity for c in rep.cells if c.metric == m), 0)
        arrow = " ↑" if pol > 0 else (" ↓" if pol < 0 else "")
        ax.text(j + 0.5, -0.20, m + arrow, ha="center", va="center", fontsize=8.0, fontweight="bold")

    for i, k in enumerate(rows):
        ax.text(-0.08, i + 0.5, " / ".join(k), ha="right", va="center", fontsize=7.5, color=C_INK)
        for j, m in enumerate(metrics):
            c = by.get((k, m))
            fc, ec, hatch, txt, tc = "#FFFFFF", "#E2E8F0", None, "", C_INK
            if c is not None:
                if c.verdict in ("IMPROVED", "REGRESSED"):
                    t = 0.25 + 0.65 * min(1.0, abs(c.delta) / (scale[m] or 1.0))
                    fc, ec = mix(PALETTE[c.verdict], t), PALETTE[c.verdict]
                    tc = "#FFFFFF" if t > 0.62 else C_INK
                elif c.verdict == "NOISE":
                    fc, ec, hatch, tc = "#F3F4F6", "#CBD5E1", "///", "#4B5563"
                elif c.verdict == "UNCHANGED":
                    fc, ec, tc = "#F8FAFC", "#E2E8F0", "#6B7280"
                else:
                    fc, ec, tc = mix(C_ANOM, 0.12), C_ANOM, "#7A2E62"
                if c.code == "SCALE_MISMATCH":
                    txt = f"! x100?\n({c.hint:+.{c.dec}f})"
                elif c.code == "HARDWARE_CHANGED":
                    txt = "! HW\nchanged"
                elif c.code == "MISSING_VALUE":
                    txt = "! missing"
                else:
                    txt = fmt_delta(c)
            rect = mpatches.FancyBboxPatch(
                (j + 0.05, i + 0.08),
                0.90,
                0.84,
                boxstyle="round,pad=0.0,rounding_size=0.06",
                facecolor=fc,
                edgecolor=ec,
                linewidth=1.1 if c and c.verdict == "ANOMALY" else 0.7,
                hatch=hatch,
                zorder=2,
            )
            ax.add_patch(rect)
            ax.text(
                j + 0.5,
                i + 0.5,
                txt,
                ha="center",
                va="center",
                fontsize=7.2,
                fontweight="bold" if c and c.verdict in ("IMPROVED", "REGRESSED", "ANOMALY") else "normal",
                color=tc,
                zorder=3,
            )

    aud_codes = sorted({a["code"] for a in rep.audits})
    gate_txt = "GATE: FAIL" if rep.failing() else "GATE: PASS"
    gate_col = C_DOWN if rep.failing() else C_UP
    if len(aud_codes) > 1:
        foot = f"{gate_txt}  |  Audits: {aud_codes[0]},\n{', '.join(aud_codes[1:])}"
    elif aud_codes:
        foot = f"{gate_txt}  |  Audits: {aud_codes[0]}"
    else:
        foot = f"{gate_txt}  |  0 audit warnings"
    ax.text(0.0, n_r + 0.36, foot, ha="left", va="top", fontsize=7.4, fontweight="bold", color=gate_col)
    panel_label(ax, letter, subtitle, x=-0.26, y=1.06, gap=0.058)


def make_fig4() -> None:
    fig = plt.figure(figsize=(13.2, 8.2))
    gs = fig.add_gridspec(2, 2, hspace=0.34, wspace=0.52)

    _draw_case_matrix(
        fig.add_subplot(gs[0, 0]),
        ROOT / "examples/broken/01_scale_mismatch",
        "a",
        "Scale mismatch: ratio vs. percent (0.8942 → 89.10)",
    )
    _draw_case_matrix(
        fig.add_subplot(gs[0, 1]),
        ROOT / "examples/broken/05_hidden_subgroup",
        "b",
        "Hidden subgroup: Overall +0.80 masks Hard −8.50",
    )
    _draw_case_matrix(
        fig.add_subplot(gs[1, 0]),
        ROOT / "examples/broken/06_unfair_overhead",
        "c",
        "Unfair overhead: V100→A100 & missing latency",
    )
    _draw_case_matrix(
        fig.add_subplot(gs[1, 1]),
        ROOT / "examples/healthy",
        "d",
        "Healthy LaTeX booktabs diff (clean iteration)",
    )

    handles = [
        mpatches.Patch(facecolor=mix(C_UP, 0.7), edgecolor=C_UP, label="IMPROVED"),
        mpatches.Patch(facecolor=mix(C_DOWN, 0.7), edgecolor=C_DOWN, label="REGRESSED"),
        mpatches.Patch(facecolor="#F3F4F6", edgecolor="#CBD5E1", hatch="///", label="NOISE (within ±kσ)"),
        mpatches.Patch(facecolor="#F8FAFC", edgecolor="#E2E8F0", label="UNCHANGED"),
        mpatches.Patch(
            facecolor=mix(C_ANOM, 0.14), edgecolor=C_ANOM, lw=1.2, label="ANOMALY (scale / HW / missing)"
        ),
    ]
    fig.legend(
        handles=handles,
        loc="lower center",
        ncol=5,
        bbox_to_anchor=(0.5, 0.01),
        frameon=True,
        facecolor="#FFFFFF",
        edgecolor="#CBD5E1",
        fontsize=8.3,
    )
    save_both(fig, "fig4_case_heatmaps")


# ------------------------------------------------------------------ README Hero SVG
def make_terminal_demo_svg() -> None:
    """Create a crisp terminal-window SVG showing real expdiff output on Examples 01 & 05."""
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    r1 = diff_tables(
        read_path(str(ROOT / "examples/broken/01_scale_mismatch/v1.csv")),
        read_path(str(ROOT / "examples/broken/01_scale_mismatch/v2.csv")),
    )
    r5 = diff_tables(
        read_path(str(ROOT / "examples/broken/05_hidden_subgroup/v1.csv")),
        read_path(str(ROOT / "examples/broken/05_hidden_subgroup/v2.csv")),
    )

    t1 = render_terminal(r1, color=False, names=("v1.csv", "v2.csv")).splitlines()
    t5 = render_terminal(r5, color=False, names=("v1.csv", "v2.csv")).splitlines()

    lines = [
        ("$ expdiff examples/broken/01_scale_mismatch/v1.csv v2.csv --fail-on-regression", "#79C0FF"),
        *[(ln, _term_color(ln)) for ln in t1],
        ("# exit code: 1 (SCALE_MISMATCH blocked merge)", "#F778BA"),
        ("", "#C9D1D9"),
        ("$ expdiff examples/broken/05_hidden_subgroup/v1.csv v2.csv --fail-on-regression", "#79C0FF"),
        *[(ln, _term_color(ln)) for ln in t5],
        ("# exit code: 1 (HIDDEN_REGRESSION blocked merge)", "#F778BA"),
    ]
    lh, pad_x, pad_y = 18, 22, 46
    w = 980
    h = pad_y + len(lines) * lh + 20
    mono = "ui-monospace, Menlo, Consolas, monospace"
    dots = (
        '<circle cx="20" cy="16" r="5.5" fill="#FF5F56"/>'
        '<circle cx="38" cy="16" r="5.5" fill="#FFBD2E"/>'
        '<circle cx="56" cy="16" r="5.5" fill="#27C93F"/>'
    )
    hdr = (
        f'<text x="{w / 2}" y="20" font-family="{mono}" font-size="12" '
        'text-anchor="middle" fill="#8B949E">'
        "expdiff — semantic experiment table auditor (zero runtime deps)</text>"
    )
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        f'<rect width="{w}" height="{h}" rx="10" fill="#0D1117"/>',
        f'<rect width="{w}" height="32" rx="10" fill="#161B22"/>',
        f'<rect y="20" width="{w}" height="12" fill="#161B22"/>',
        dots,
        hdr,
    ]
    for idx, (txt, col) in enumerate(lines):
        if txt:
            svg.append(
                f'<text x="{pad_x}" y="{pad_y + idx * lh}" font-family="{mono}" '
                f'font-size="12" fill="{col}" xml:space="preserve">{escape(txt)}</text>'
            )
    svg.append("</svg>\n")
    out = ASSET_DIR / "terminal-demo.svg"
    out.write_text("\n".join(svg), encoding="utf-8")
    print(f"Saved {out.name} ({out.stat().st_size / 1024:.1f} KB)")


def _term_color(ln: str) -> str:
    if ln.startswith("! ") or "SCALE_MISMATCH" in ln or "HIDDEN_REGRESSION" in ln:
        return "#F778BA"
    if "▼" in ln and "▲" not in ln:
        return "#FF7B72"
    if "▲" in ln and "▼" not in ln and "!" not in ln:
        return "#3FB950"
    if ln.startswith("expdiff ") or ln.startswith("---"):
        return "#E6EDF3"
    if "paired," in ln:
        return "#8B949E"
    return "#C9D1D9"


if __name__ == "__main__":
    make_fig1()
    make_fig2()
    make_fig3()
    make_fig4()
    make_terminal_demo_svg()
