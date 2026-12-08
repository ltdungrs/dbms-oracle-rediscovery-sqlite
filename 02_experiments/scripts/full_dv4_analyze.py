# -*- coding: utf-8 -*-
"""F41 DV4 full-study analysis (prereg s3/s6 as amended by DV1 1/3/4, DV3 1.3/2/3/5, DV4 1-3 and 6).

Inputs: cell raw dirs (raw/FULL_DV4_<unit>_<oracle>/), or the mini-pilot cells for a DRY-RUN, or --synthetic.
Per run (DV3 1.3 / DV1 4): event = earliest bug log with matcher verdict MATCHED; time = its "-- Time:" minus run start
(SQLancer wall clock of the measuring host read at the fixed offset UTC+07:00, event_time.py; 1 s, clamped at 0);
censored at tau = 1,800 s. DV4 item 3: if seed_<s>_rerun1 exists it is the primary
run for that seed (the flagged / host-sleep original enters the sensitivity set only).
Per cell: n, events, RMST (KM, tau) +- SE, applicability (dv4/applicability_matrix_dv4.csv).
H-R1 (DV4 1(a),(d)): comparable unit for pair (o1,o2) = both cells APPLICABLE and >= 1 event each; evaluable pair =
  >= 2 comparable units; significant order = 95 % paired bootstrap CI of the RMST difference excludes 0 (10,000, seed 41);
  M5 = share of evaluable pairs with significant orders in both directions; decision iff >= 2 of 3 pairs evaluable.
H-R2 / k*_0.9 (prereg s3): per (pair, unit) with a significant reference order, k = 1..10, 2,000 draws of k of the 20
  runs per oracle without replacement (numpy default_rng(41), independent per oracle); order = sign of the k-run RMST
  difference (k = 1: the two censored times); ties excluded (primary) or counted as disagreement (sensitivity).
  H-R2 statistic = mean over units of the unit's mean P_disagree(1); k*_0.9 on the same mean. Primary = applicable
  cells only (DV4 1(e)); all cells = sensitivity.
M6: NOT IMPLEMENTED here - the Madadi et al. FSE 2026 agreement formula that prereg s3 says was "transcribed and fixed
  in the analysis script committed before lock" is not present in any script in the repo (scan in the dry-run stdout).
usage: python -I full_dv4_analyze.py <out_dir> [--label DRY-RUN] [--no-judge] [--n-boot N] (--synthetic | <cell_dir>...)
"""
import argparse
import csv
import glob
import itertools
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import survival  # noqa: E402

TAU = 1800.0
ORACLES = ["NoREC", "TLP-WHERE", "TLP-AGGREGATE"]


def rmst_np(t, e, tau=TAU):
    t = np.minimum(np.asarray(t, float), tau)
    e = np.asarray(e, int) * (np.asarray(t) < tau + 1e-9)
    order = np.argsort(t, kind="stable")
    t, e = t[order], e[order]
    s, area, prev, n = 1.0, 0.0, 0.0, len(t)
    for u in np.unique(t):
        at = t == u
        d = int(e[at].sum())
        area += s * (u - prev)
        prev = u
        if d:
            s *= 1 - d / n
        n -= int(at.sum())
    return area + s * (tau - prev)


def applicability():
    out = {}
    with open(os.path.join(EXP, "dv4", "applicability_matrix_dv4.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[(r["unit"], r["oracle"])] = r["status"]
    return out


def read_cell(raw, do_judge):
    from pilot_analyze import verdict_of, local_epoch, judge
    from run_campaign import bug_files
    from sqlancer_matcher import parse_log
    if do_judge:
        judge(raw)
    plan = json.load(open(os.path.join(raw, "plan.json"), encoding="utf-8"))
    pc = plan.get("full_cell") or plan.get("pilot_cell")
    runs = {}
    for cj in sorted(glob.glob(os.path.join(raw, "*", "*", "seed_*", "cmd.json"))):
        rd = os.path.dirname(cj)
        c = json.load(open(cj, encoding="utf-8"))
        st = c["start_wall_epoch"]
        mt = []
        for f in bug_files(os.path.join(rd, "logs")):
            if verdict_of(f)[0] == "MATCHED":
                mt.append(max(0.0, local_epoch(parse_log(f)[1]["time"]) - st))
        te = min(mt) if mt else None
        ev = int(te is not None and te <= TAU)
        th = os.path.join(rd, "throughput.json")
        runs.setdefault(int(c["cell"]["seed"]), {})["rerun" if rd.endswith("_rerun1") else "orig"] = dict(
            t=te if ev else TAU, e=ev, flag=json.load(open(th, encoding="utf-8"))["flag"] if os.path.exists(th) else
            None, suspend=c["suspend_suspected"], src=os.path.relpath(rd, EXP).replace(os.sep, "/"))
    seeds = sorted(runs)
    prim = [runs[s].get("rerun") or runs[s]["orig"] for s in seeds]
    sens = [runs[s]["orig"] for s in seeds]
    return dict(unit=pc["bug_id"], oracle=pc["oracle"], seeds=seeds, t=[r["t"] for r in prim],
                e=[r["e"] for r in prim], t_sens=[r["t"] for r in sens], e_sens=[r["e"] for r in sens],
                n_rerun=sum("rerun" in runs[s] for s in seeds),
                n_flag=sum(runs[s]["orig"]["flag"] is True for s in seeds),
                src=os.path.relpath(raw, EXP).replace(os.sep, "/"))


def synthetic_cells():
    rng = np.random.default_rng(20261202)
    units = ["sqlb-0127-7bdbdf0834", "sqlb-0135-e98ffcc629", "sqlb-0137-ffd1c34207", "sqlb-0158-96d889e356",
             "sqlb-0170-711e95e19a", "sqlb-0201-7431c82230", "sqlb-0308-9a57403507", "sqlb-0309-0963392c57",
             "sqlb-0451-2885acec01"]
    cells = []
    for u in units:
        for o in ORACLES:
            scale = float(rng.uniform(200, 4000))
            t = rng.exponential(scale, 20)
            e = (t <= TAU).astype(int)
            t = np.minimum(t, TAU)
            cells.append(dict(unit=u, oracle=o, seeds=list(range(20)), t=t.tolist(), e=e.tolist(), t_sens=t.tolist(),
                              e_sens=e.tolist(), n_rerun=0, n_flag=0, src="SYNTHETIC exponential(seed 20261202)"))
    return cells


def p_disagree(a, b, ref, k, n_draws=2000, seed=41):
    rng = np.random.default_rng(seed)
    ta, ea, tb, eb = map(np.asarray, (a[0], a[1], b[0], b[1]))
    dis = same = tie = 0
    for _ in range(n_draws):
        ia = rng.choice(len(ta), k, replace=False)
        ib = rng.choice(len(tb), k, replace=False)
        if k == 1:
            d = float(np.minimum(tb[ib][0], TAU) - np.minimum(ta[ia][0], TAU))
        else:
            d = rmst_np(tb[ib], eb[ib]) - rmst_np(ta[ia], ea[ia])
        s = int(np.sign(d))
        if s == 0:
            tie += 1
        elif s == ref:
            same += 1
        else:
            dis += 1
    prim = dis / (dis + same) if (dis + same) else float("nan")
    return prim, (dis + tie) / n_draws, tie / n_draws


def metric(value, formula, num=None, den=None, src="", **kw):
    return dict(value=value, formula=formula, numerator=num, denominator=den, source_file=src, ddof=None, **kw)


def analyze(cells, label, n_boot, out_dir):
    app = applicability()
    M = {}
    by = {(c["unit"], c["oracle"]): c for c in cells}
    for c in cells:
        r = survival.rmst(c["t"], c["e"], TAU)
        assert abs(r["rmst"] - rmst_np(c["t"], c["e"])) < 1e-6, "rmst_np cross-check failed"
        c["rmst"], c["se"], c["events"] = r["rmst"], r["se"], int(sum(c["e"]))
        c["status"] = app.get((c["unit"], c["oracle"]), "UNKNOWN")
        key = f"cell_{c['unit'][:9]}_{c['oracle']}"
        M[key + "_events"] = metric(c["events"], "runs with bug-level event <= 1800 s", c["events"], len(c["e"]), c["src"])
        M[key + "_rmst_s"] = metric(round(c["rmst"], 1), "RMST(KM, tau=1800 s)", src=c["src"], se=round(c["se"], 1),
                                    applicability=c["status"], reruns=c["n_rerun"], flagged=c["n_flag"])
    units = sorted({c["unit"] for c in cells})
    pairs = list(itertools.combinations(ORACLES, 2))
    hr1, evaluable, both_dir = [], 0, 0
    sig = {}
    for o1, o2 in pairs:
        comp = [u for u in units if (u, o1) in by and (u, o2) in by
                and by[(u, o1)]["status"] == "APPLICABLE" and by[(u, o2)]["status"] == "APPLICABLE"
                and by[(u, o1)]["events"] >= 1 and by[(u, o2)]["events"] >= 1]
        dirs = []
        for u in comp:
            a, b = by[(u, o1)], by[(u, o2)]
            bt = survival.bootstrap_rmst_diff((a["t"], a["e"]), (b["t"], b["e"]), TAU, n_boot=n_boot, seed=41,
                                              paired=len(a["t"]) == len(b["t"]))
            s = 0 if bt["lo"] <= 0 <= bt["hi"] else (1 if bt["diff"] > 0 else -1)
            sig[(o1, o2, u)] = s
            dirs.append(s)
            M[f"hr1_{o1}_vs_{o2}_{u[:9]}_rmst_diff_s"] = metric(round(bt["diff"], 1), "RMST(o1) - RMST(o2), paired "
                                                                "bootstrap 95 % CI", src="see cell entries",
                                                                lo=round(bt["lo"], 1), hi=round(bt["hi"], 1),
                                                                n_boot=n_boot, significant_sign=s)
        ev = len(comp) >= 2
        flip = ev and (1 in dirs) and (-1 in dirs)
        evaluable += ev
        both_dir += flip
        hr1.append(dict(pair=f"{o1}-{o2}", comparable_units=len(comp), evaluable=ev, both_directions=flip))
    M["hr1_evaluable_pairs"] = metric(evaluable, ">= 2 comparable units (DV4 1(a))", evaluable, len(pairs))
    if evaluable >= 2:
        m5 = both_dir / evaluable
        M["hr1_M5"] = metric(round(m5, 4), "evaluable pairs with significant orders in both directions / evaluable",
                             both_dir, evaluable, decision="SUPPORTED" if m5 >= 0.30 else "NOT SUPPORTED")
    else:
        M["hr1_M5"] = metric("not testable", "DV4 1(d): < 2 of 3 pairs evaluable", both_dir, evaluable)
    for scope in ("applicable", "all"):
        per_k = {k: [] for k in range(1, 11)}
        per_k_sens = {k: [] for k in range(1, 11)}
        for u in units:
            vals = {k: [] for k in range(1, 11)}
            vals_s = {k: [] for k in range(1, 11)}
            for o1, o2 in pairs:
                if (u, o1) not in by or (u, o2) not in by:
                    continue
                a, b = by[(u, o1)], by[(u, o2)]
                if scope == "applicable" and not (a["status"] == b["status"] == "APPLICABLE"):
                    continue
                ref = sig.get((o1, o2, u))
                if ref is None:
                    if scope == "applicable" or min(a["events"], b["events"]) == 0:
                        continue
                    bt = survival.bootstrap_rmst_diff((a["t"], a["e"]), (b["t"], b["e"]), TAU, n_boot=n_boot, seed=41,
                                                      paired=len(a["t"]) == len(b["t"]))
                    ref = 0 if bt["lo"] <= 0 <= bt["hi"] else (1 if bt["diff"] > 0 else -1)
                if ref == 0:
                    continue
                ref_ab = -ref  # p_disagree sign convention: RMST(b) - RMST(a); ref is sign of RMST(o1) - RMST(o2)
                for k in range(1, 11):
                    p, ps, _ = p_disagree((a["t"], a["e"]), (b["t"], b["e"]), ref_ab, k)
                    vals[k].append(p)
                    vals_s[k].append(ps)
            for k in range(1, 11):
                if vals[k]:
                    per_k[k].append(float(np.nanmean(vals[k])))
                    per_k_sens[k].append(float(np.mean(vals_s[k])))
        n_bv = len(per_k[1])
        if n_bv == 0:
            M[f"hr2_{scope}"] = metric("not computable", "no (pair, unit) with a significant reference order", 0, 0)
            continue
        pk = {k: float(np.nanmean(per_k[k])) for k in range(1, 11)}
        pks = {k: float(np.mean(per_k_sens[k])) for k in range(1, 11)}
        kstar = next((k for k in range(1, 11) if 1 - pk[k] >= 0.90), "> 10")
        M[f"hr2_{scope}_P_disagree_1"] = metric(round(pk[1], 4), "mean over units of mean P_disagree(1), ties excluded",
                                                den=n_bv, decision="SUPPORTED" if pk[1] >= 0.20 else "NOT SUPPORTED",
                                                sensitivity_ties_as_disagree=round(pks[1], 4))
        M[f"hr2_{scope}_P_disagree_k"] = metric({k: round(v, 4) for k, v in pk.items()}, "P_disagree(k), k=1..10",
                                                den=n_bv)
        M[f"hr2_{scope}_kstar_0.9"] = metric(kstar, "smallest k with 1 - P_disagree(k) >= 0.90", den=n_bv)
    M["m6"] = metric("NOT IMPLEMENTED", "Madadi et al. FSE 2026 agreement formula not found in repo scripts")
    for v in M.values():
        v["label"] = label
    os.makedirs(out_dir, exist_ok=True)
    json.dump(dict(label=label, note="DRY-RUN outputs are NOT citable" if "DRY" in label else "", metrics=M),
              open(os.path.join(out_dir, "metrics.json"), "w", encoding="utf-8", newline="\n"), indent=1)
    with open(os.path.join(out_dir, "applicability_table.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["unit", "oracle", "status", "n", "events", "rmst_s", "se_s", "reruns", "flagged", "label"])
        for c in sorted(cells, key=lambda c: (c["unit"], c["oracle"])):
            w.writerow([c["unit"], c["oracle"], c["status"], len(c["e"]), c["events"], round(c["rmst"], 1),
                        round(c["se"], 1), c["n_rerun"], c["n_flag"], label])
    print("label", label, "cells", len(cells))
    for h in hr1:
        print("H-R1", h)
    for k, v in M.items():
        if not k.startswith(("cell_", "hr1_N", "hr1_T")):
            print(k, v["value"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out_dir")
    ap.add_argument("cells", nargs="*")
    ap.add_argument("--label", default="FULL")
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--n-boot", type=int, default=10000)
    a = ap.parse_args()
    cells = synthetic_cells() if a.synthetic else [read_cell(c, not a.no_judge) for c in a.cells]
    analyze(cells, a.label, a.n_boot, a.out_dir)


if __name__ == "__main__":
    main()
