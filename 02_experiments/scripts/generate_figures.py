# -*- coding: utf-8 -*-
"""F41 DV4 figures, redrawn 100 % from <out_dir>/runs.csv and <out_dir>/tables/*.csv (compute_metrics.py outputs).

usage: python -I generate_figures.py <out_dir>      -> <out_dir>/figures/*.pdf + *.png (150 dpi)
fig_01_km_primary            KM curves (primary dataset), 3 x 3 units, one line per oracle (2-column width)
fig_02_rmst_diff_primary     RMST difference per pair and unit with 95 % bootstrap CI (2-column width)
fig_03_p_disagree_k          P_disagree(k), k = 1..10: pre-specified primary (text scope, DV5 item 2) vs the script-filter
                             and flagged-original sensitivities (1-column width)
fig_E1_EXPLORATORY_flags     throughput-flag patterns of the original runs per cell (2-column width)
Positions are drawn from the unrounded <column>_raw values of the csv files (v1.1). The PDF files carry no creation
date, so that a re-run gives byte-identical files.
"""
import csv
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

TAU = 1800.0
ORACLES = ["NoREC", "TLP-WHERE", "TLP-AGGREGATE"]
COL = {"NoREC": "#0072B2", "TLP-WHERE": "#D55E00", "TLP-AGGREGATE": "#009E73"}
LS = {"NoREC": "-", "TLP-WHERE": "--", "TLP-AGGREGATE": "-."}
plt.rcParams.update({"font.size": 8, "axes.titlesize": 8, "axes.labelsize": 8, "legend.fontsize": 7,
                     "xtick.labelsize": 7, "ytick.labelsize": 7, "pdf.fonttype": 42, "axes.spines.top": False,
                     "axes.spines.right": False})


def read(p):
    return list(csv.DictReader(open(p, encoding="utf-8")))


def save(fig, out, name):
    os.makedirs(os.path.join(out, "figures"), exist_ok=True)
    fig.savefig(os.path.join(out, "figures", name + ".pdf"), bbox_inches="tight", metadata={"CreationDate": None})
    fig.savefig(os.path.join(out, "figures", name + ".png"), dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("figure", name)


def fig_km(out):
    km = read(os.path.join(out, "tables", "tab_08_km_curves_primary.csv"))
    cells = {(r["unit"], r["oracle"]): r for r in read(os.path.join(out, "tables", "tab_01_cells_applicability.csv"))
             if r["dataset"] == "primary"}
    units = sorted({r["unit"] for r in km})
    fig, axes = plt.subplots(3, 3, figsize=(7.0, 5.6), sharex=True, sharey=True)
    for ax, u in zip(axes.ravel(), units):
        for o in ORACLES:
            pts = [(float(r["time_s"]), float(r["surv"])) for r in km if r["unit"] == u and r["oracle"] == o]
            x, y = [0.0], [1.0]
            for t, s in pts:
                if t < TAU:
                    x += [t, t]
                    y += [y[-1], s]
            x.append(TAU)
            y.append(y[-1])
            c = cells[(u, o)]
            na = c["status"] != "APPLICABLE"
            ax.plot(x, y, color="0.6" if na else COL[o], ls=LS[o], lw=1.0 if na else 1.4,
                    label=f"{o}{' (n/a)' if na else ''} {c['events']}/20")
        ax.set_title(u[:9])
        ax.set_ylim(-0.03, 1.03)
        ax.set_xlim(0, TAU)
        ax.set_xticks([0, 600, 1200, 1800])
        ax.legend(loc="lower left", frameon=False, handlelength=2.6, title="oracle  events/20", title_fontsize=6.5)
    for ax in axes[-1]:
        ax.set_xlabel("time since run start (s)")
    for ax in axes[:, 0]:
        ax.set_ylabel("share of runs without\nbug-level event (KM)")
    fig.tight_layout()
    save(fig, out, "fig_01_km_primary")


def fig_diff(out):
    rows = [r for r in read(os.path.join(out, "tables", "tab_02_pair_unit_orders.csv")) if r["dataset"] == "primary"]
    pairs = list(dict.fromkeys(r["pair"] for r in rows))
    fig, axes = plt.subplots(1, 3, figsize=(7.0, 2.9), sharey=True)
    for ax, p in zip(axes, pairs):
        rs = sorted((r for r in rows if r["pair"] == p), key=lambda r: r["unit"], reverse=True)
        for i, r in enumerate(rs):
            d, lo, hi = float(r["rmst_diff_s_raw"]), float(r["lo95_raw"]), float(r["hi95_raw"])
            comp, app = r["comparable"] == "True", r["both_applicable"] == "True"
            col = "0.65" if not app else ("#000000" if r["significant_sign"] != "0" else "#666666")
            ax.plot([lo, hi], [i, i], color=col, lw=1.2)
            ax.plot([d], [i], marker="o" if app else "x", ms=4.5, color=col,
                    mfc=col if (comp and r["significant_sign"] != "0") else "white")
        ax.axvline(0, color="0.4", lw=0.6, ls=":")
        ax.set_yticks(range(len(rs)))
        ax.set_yticklabels([r["unit"][:9] for r in rs])
        o1, o2 = p.split(" vs ")
        ax.set_title(f"{o1} minus {o2}", fontsize=7.5)
        ax.set_xlim(-1900, 1900)
        ax.set_xticks([-1800, -900, 0, 900, 1800])
    axes[1].set_xlabel("RMST difference (s); > 0: the second oracle is faster")
    fig.text(0.5, -0.03, "filled: comparable unit with significant order; hollow: not significant or not comparable "
             "(an oracle with 0 events); grey x: pair with a NOT-APPLICABLE cell (descriptive only)", ha="center",
             fontsize=6.5)
    fig.tight_layout()
    save(fig, out, "fig_02_rmst_diff_primary")


def fig_pk(out):
    rows = read(os.path.join(out, "tables", "tab_03_p_disagree_k.csv"))
    fig, ax = plt.subplots(figsize=(3.4, 3.3))
    styles = [("primary", "applicable_text", "#0072B2", "-", "o", "pre-specified primary (text scope)"),
              ("primary", "applicable", "#D55E00", "--", "s", "sensitivity: pre-data script filter"),
              ("sens_orig", "applicable_text", "#009E73", "-.", "^", "sensitivity: flagged originals")]
    for ds, sc, col, ls, mk, lab in styles:
        rs = sorted((r for r in rows if r["dataset"] == ds and r["scope"] == sc), key=lambda r: int(r["k"]))
        if not rs:
            continue
        k = [int(r["k"]) for r in rs]
        y = [float(r["p_disagree_raw"] or "nan") for r in rs]
        n = int(rs[0]["n_units"])
        ax.plot(k, y, color=col, ls=ls, marker=mk, ms=3, lw=1.2, label=f"{lab} ({n} unit{'' if n == 1 else 's'})")
        if (ds, sc) == ("primary", "applicable_text"):
            ax.fill_between(k, [float(r["lo95_raw"] or "nan") for r in rs],
                            [float(r["hi95_raw"] or "nan") for r in rs], color=col, alpha=0.15,
                            lw=0)
    ax.axhline(0.10, color="0.3", lw=0.6, ls=":")
    ax.text(10, 0.105, r"$k^{*}_{0.9}$ threshold 0.10", ha="right", va="bottom", fontsize=6.5)
    ax.axhline(0.20, color="0.3", lw=0.6, ls=":")
    ax.text(10, 0.205, "H-R2 threshold 0.20 (k = 1)", ha="right", va="bottom", fontsize=6.5)
    ax.set_xticks(range(1, 11))
    ax.set_xlabel("runs per oracle, k")
    ax.set_ylabel(r"$P_{\mathrm{disagree}}(k)$, ties excluded")
    ax.set_ylim(0, 0.23)
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.45, -0.22), ncol=1)
    fig.tight_layout()
    save(fig, out, "fig_03_p_disagree_k")


def fig_flags(out):
    rows = read(os.path.join(out, "tables", "tab_07_flags_per_cell.csv"))
    rows.sort(key=lambda r: r["cell_id"])
    rows.reverse()
    x = np.arange(len(rows))
    fig, ax = plt.subplots(figsize=(7.0, 4.6))
    left = np.zeros(len(rows))
    for key, col, lab in (("terminal_zero", "#D55E00", "terminal zero-throughput streak (to run end)"),
                          ("zero_streak_recovered", "#E69F00", "zero-throughput streak, recovered"),
                          ("slowdown_nonzero", "#0072B2", "slowdown, non-zero throughput")):
        v = np.array([int(r[key]) for r in rows])
        ax.barh(x, v, left=left, color=col, height=0.75, label=lab, edgecolor="white", linewidth=0.4)
        left += v
    ax.set_yticks(x)
    ax.set_yticklabels([r["cell_id"].replace("FULL_DV4_", "").replace("_", "  ", 1) for r in rows], fontsize=6.5)
    ax.set_xlabel("flagged original runs (of 20)")
    ax.set_xlim(0, 20)
    ax.set_xticks(range(0, 21, 2))
    ax.set_title("EXPLORATORY - throughput-flag pattern of original runs per cell")
    ax.legend(frameon=False, loc="center right", fontsize=6.5)
    fig.tight_layout()
    save(fig, out, "fig_E1_EXPLORATORY_flags")


if __name__ == "__main__":
    out = os.path.abspath(sys.argv[1])
    fig_km(out)
    fig_diff(out)
    fig_pk(out)
    fig_flags(out)
