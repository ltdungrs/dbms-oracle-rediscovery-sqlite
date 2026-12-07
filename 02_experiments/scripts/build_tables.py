# -*- coding: utf-8 -*-
"""F41 DV4 LaTeX tables from <out_dir>/tables/*.csv (compute_metrics.py). No number is typed by hand.

usage: python -I build_tables.py <out_dir>   -> <out_dir>/tables/tab_NN_*.tex (caption and notes inside the float)
"""
import csv
import os
import sys

ORACLES = ["NoREC", "TLP-WHERE", "TLP-AGGREGATE"]
SHORT = {"NoREC": "NoREC", "TLP-WHERE": "TLP-W", "TLP-AGGREGATE": "TLP-A"}


def read(out, name):
    return list(csv.DictReader(open(os.path.join(out, "tables", name), encoding="utf-8")))


def esc(s):
    return str(s).replace("_", r"\_").replace("%", r"\%").replace(">", "$>$").replace("<", "$<$")


def write(out, name, body):
    with open(os.path.join(out, "tables", name), "w", encoding="utf-8", newline="\n") as f:
        f.write(body)
    print("table", name)


def float_env(label, caption, colspec, header, lines, note):
    return ("\\begin{table*}[t]\n\\centering\\small\n\\caption{" + caption + "}\n\\label{" + label + "}\n"
            "\\begin{tabular}{" + colspec + "}\n\\toprule\n" + header + " \\\\\n\\midrule\n" + " \\\\\n".join(lines) +
            " \\\\\n\\bottomrule\n\\end{tabular}\n\\par\\smallskip\\footnotesize " + note + "\n\\end{table*}\n")


def tab_cells(out):
    rows = read(out, "tab_01_cells_applicability.csv")
    for ds, suffix, cap in (("primary", "", "primary analysis (flagged runs replaced by their re-run)"),
                            ("sens_orig", "_sens_orig", "pre-registered sensitivity (flagged original runs kept)")):
        by = {(r["unit"], r["oracle"]): r for r in rows if r["dataset"] == ds}
        lines = []
        for u in sorted({k[0] for k in by}):
            cellsx = []
            for o in ORACLES:
                r = by[(u, o)]
                na = r["status"] != "APPLICABLE"
                dag = "$^{\\dagger}$" if na else ""
                cellsx.append(f"{r['events']}/20{dag} & {float(r['rmst_s']):.0f} "
                              f"({float(r['se_s']):.0f})")
            lines.append(f"\\texttt{{{u[:9]}}} & " + " & ".join(cellsx))
        hdr = "Unit & " + " & ".join(f"\\multicolumn{{2}}{{c}}{{{o}}}" for o in ORACLES)
        hdr += " \\\\\n & " + " & ".join("events & RMST (SE)" for _ in ORACLES)
        write(out, f"tab_01_cells_applicability{suffix}.tex", float_env(
            f"tab:cells{suffix.replace('_', '-')}", f"Bug-level rediscovery per cell, {cap}: events in 20 runs and "
            "restricted mean survival time at $\\tau$ = 1,800 s (seconds).", "l" + "rr" * 3, hdr, lines,
            "$^{\\dagger}$ NOT-APPLICABLE cell (NoREC on DISTINCT/aggregate/compound units): reported, never used as "
            "an order. An applicable cell with 0/20 is ``applicable, not rediscovered at $\\tau$''."))


def tab_orders(out):
    rows = [r for r in read(out, "tab_02_pair_unit_orders.csv") if r["dataset"] == "primary"
            and r["both_applicable"] == "True"]
    lines = []
    for r in sorted(rows, key=lambda r: (r["pair"], r["unit"])):
        o1, o2 = r["pair"].split(" vs ")
        sig = {"0": "n.s.", "1": SHORT[o2], "-1": SHORT[o1]}[r["significant_sign"]]
        lines.append(f"{SHORT[o1]} vs {SHORT[o2]} & \\texttt{{{r['unit'][:9]}}} & "
                     f"{'yes' if r['comparable'] == 'True' else 'no'} & {float(r['rmst_diff_s']):.0f} & "
                     f"[{float(r['lo95']):.0f}, {float(r['hi95']):.0f}] & {sig} & {r['logrank_p'] or '--'} & "
                     f"{r['logrank_p_holm'] or '--'} & {r['p_disagree_1'] or '--'}")
    write(out, "tab_02_pair_unit_orders.tex", float_env(
        "tab:orders", "Oracle order per pair and unit (primary analysis, applicable pairs): RMST difference "
        "(first minus second, s) with 95\\,\\% paired bootstrap CI (10,000 resamples), significantly faster oracle, "
        "log-rank $p$ (raw and Holm across units), and $P_{\\mathrm{disagree}}(1)$.", "llcrrlrrr",
        "Pair & Unit & Comparable & $\\Delta$RMST & 95\\,\\% CI & Faster & $p$ & $p_{\\mathrm{Holm}}$ & "
        "$P_{\\mathrm{dis}}(1)$", lines,
        "Comparable: both cells applicable and $\\geq$ 1 event each (only comparable units carry an order for H-R1). "
        "n.s.: CI includes 0. $P_{\\mathrm{dis}}(1)$ only where the reference order is significant; ties excluded."))


def tab_pk(out):
    rows = [r for r in read(out, "tab_03_p_disagree_k.csv") if r["dataset"] == "primary"]
    scopes = list(dict.fromkeys(r["scope"] for r in rows))
    lines = []
    for sc in scopes:
        rs = sorted((r for r in rows if r["scope"] == sc), key=lambda r: int(r["k"]))
        lines.append(f"{esc(sc)} ({rs[0]['n_units']}/{rs[0]['n_pair_units']}) & " +
                     " & ".join(f"{float(r['p_disagree']):.3f}" for r in rs) + f" & {esc(rs[0]['kstar'])}")
        lines.append("\\quad 95\\,\\% CI & " + " & ".join(
            f"\\scriptsize[{float(r['lo95']):.2f},\\allowbreak{float(r['hi95']):.2f}]" for r in rs) + " & ")
        lines.append("\\quad ties as disagreement & " +
                     " & ".join(f"{float(r['p_disagree_ties_as_disagree']):.3f}" for r in rs) +
                     f" & {esc(rs[0]['kstar_ties'])}")
    write(out, "tab_03_p_disagree_k.tex", float_env(
        "tab:pdisagree", "$P_{\\mathrm{disagree}}(k)$: probability that a $k$-run comparison orders two oracles "
        "opposite to the $N$ = 20 reference (primary analysis), by scope (units / pair-units), and $k^{*}_{0.9}$.",
        "l" + "r" * 10 + "c", "Scope & " + " & ".join(f"$k$={k}" for k in range(1, 11)) + " & $k^{*}_{0.9}$", lines,
        "applicable\\_text = registered primary scope (frozen text); all\\_text = locked all-cells sensitivity; "
        "applicable / all = sensitivity with the $\\geq$ 1-event-each filter that exists only in the pre-data "
        "script, not in the frozen text (DV5 item 2). CI: percentile bootstrap over units (1--2 units: degenerate "
        "or near so)."))


def tab_sens(out):
    rows = read(out, "tab_04_flag_rule_sensitivity.csv")
    names = {"primary": "Primary (re-run replaces flagged original)", "sens_orig": "Sensitivity (flagged originals)",
             "expl_nohang": "EXPLORATORY (re-run only for non-hang flags)"}
    lines = [f"{names[r['dataset']]} & {r['total_events']} & {r['reruns_used']} & {r['hr1_evaluable_pairs']}/3 & "
             f"{esc(r['hr1_M5'])} & {r['hr2_P1_primary_text']} & {r['hr2_P1_ties_primary_text']} & "
             f"{esc(r['kstar_primary_text'])} & {r['hr2_P1_all_text']} & {r['hr2_P1_script_filter']} & "
             f"{esc(r['kstar_script_filter'])} & {r['m6_applicable_postdata']} & {r['m6_all_postdata']}" for r in rows]
    write(out, "tab_04_flag_rule_sensitivity.tex", float_env(
        "tab:flagsens", "Sensitivity of the outcomes to the throughput-flag re-run rule.", "lrrcrrrcrrcrr",
        "Dataset & Events & Re-runs & Eval. & M5 & $P_{\\mathrm{dis}}(1)$ & ties & $k^{*}_{0.9}$ & "
        "$P_{\\mathrm{dis}}(1)$ all & $P_{\\mathrm{dis}}(1)$ filt. & $k^{*}$ filt. & M6 & M6 all", lines,
        "Events: bug-level events over 540 runs. Eval.: evaluable oracle pairs. $P_{\\mathrm{dis}}(1)$, ties, "
        "$k^{*}_{0.9}$: registered primary scope (frozen text, DV5 item 2); all: locked all-cells sensitivity; "
        "filt.: sensitivity with the pre-data script filter ($\\geq$ 1 event each). M6: secondary, post-data "
        "implementation (DV5 item 1). The EXPLORATORY row is not pre-registered."))


def tab_m6(out):
    rows = read(out, "tab_05_m6_split_half.csv")
    assert not any("CONFIRMATORY" in r["label"] for r in rows)
    lines = [f"{esc(r['dataset'])} & {esc(r['scope'])} & {r['n_units']} & {r['half_size']} & {r['gamma']} & "
             f"{r['gamma_exhaustive']} ({r['n_unique_splits']}) & {r['units_with_tied_rmst']} & "
             f"{r['splits_with_tied_mean_rank']} & {r['interpretation']}" for r in rows]
    write(out, "tab_05_m6_split_half.tex", float_env(
        "tab:m6", "M6 (secondary, no hypothesis; implemented after data collection, DV5): mean split-half reliability "
        "$\\hat{\\gamma}$ of the oracle ranking (Madadi et al., Eq. 2--4, 6--7), 2,000 random splits.", "llrrrrrrl",
        "Dataset & Scope & Units & Half & $\\hat{\\gamma}$ & $\\gamma$ exhaustive (splits) & units with tied RMST & tied splits & "
        "Interpretation", lines,
        "Three oracles: Spearman's $\\rho$ per split takes values in $\\{-1, -0.5, 0.5, 1\\}$. Tied units: units "
        "where two oracles have equal RMST (ties broken at random). Formula transcribed and tie/scope choices made after data collection (DV5 item 1): not confirmatory."))


if __name__ == "__main__":
    out = os.path.abspath(sys.argv[1])
    tab_cells(out)
    tab_orders(out)
    tab_pk(out)
    tab_sens(out)
    tab_m6(out)
