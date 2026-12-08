# -*- coding: utf-8 -*-
"""F41 DV4 full-study analysis, P06 entry point (prereg s3/s6 as amended by DV1, DV3, DV4; no manuscript prose).

  python -I compute_metrics.py extract <out_dir>   raw/FULL_DV4_* -> <out_dir>/runs.csv, throughput_windows.csv
  python -I compute_metrics.py analyze <out_dir>   runs.csv -> metrics.json, tables/*.csv
  python -I compute_metrics.py all <out_dir>
then build_tables.py <out_dir> and generate_figures.py <out_dir>.   One process, no JVM (matcher sidecars are read).

extract refuses to run unless <out_dir>/checksum_verification.json (full_dv4_verify_checksums.py) is PASS for 27/27.
Event/time per run = full_dv4_analyze.read_cell (the pre-data, dry-run-validated reader), called with do_judge=False.
Time reference (v1.1): SQLancer stamps are read at the fixed recording offset UTC+07:00 (event_time.py); the zone of the
analysing machine is never read. Rounding (v1.1): every rounded field/column <f> has an unrounded companion <f>_raw;
build_tables.py and generate_figures.py format from the _raw values (one rounding). metrics.json holds no timing.
raw/_quarantine*/ and raw/_aborted*/ are never opened.

Datasets (DEVIATIONS DV4 item 3, "Action")
  primary      FROZEN PRIMARY: seed_<s>_rerun1 replaces its original when it exists.
  sens_orig    FROZEN SENSITIVITY: the original run of every seed (flagged originals kept); an original excluded by
               the host-sleep rule (prereg s7) is still replaced by its re-run.
  expl_nohang  EXPLORATORY (not pre-registered; input for the producer's ruling on the flag rule): the re-run replaces
               the original unless the original's flag is a terminal zero-throughput streak (>= 5 trailing 60 s
               windows with 0 queries/s, i.e. the SUT/JVM stopped executing queries until the run end).
Scopes for H-R2 / k*
Scopes ruled by DEVIATIONS DV5 item 2 (the frozen TEXT governs)
  applicable_text  PRE-SPECIFIED PRIMARY: pair-units with a significant reference order, both cells APPLICABLE.
  all_text         LOCKED all-cells sensitivity: every pair-unit with a significant reference order.
  applicable / all SENSITIVITY: the same with the ">= 1 event each" filter that exists only in the pre-data script
                   full_dv4_analyze.py (not in the text of prereg s3 / DV4 1(e)).
M6 (secondary, no hypothesis): transcribed AFTER data collection (prereg s3 said "before lock"; recorded as a breach)
  from Madadi, Lee, Aschermann, Boehme, FSE 2026, 10.1145/3797112 (author copy mboehme.github.io/paper/
  FSE26-concordance.pdf, sha256 in metrics.json): Eq. 6 per-benchmark Rank of the mean performance (here: N = 20 RMST,
  lower = better), ties broken at random; Eq. 7 outcome = Rank(-mean rank over the benchmarks of the half); Eq. 2
  agreement = Spearman rho = 1 - 6 sum d^2 / (n_T (n_T^2 - 1)); Eq. 3-4 gamma = mean agreement over disjoint halves
  with |B1| = |B2| = floor(|B| / 2). Splits: 2,000 random, numpy default_rng(41) (prereg s3); an exhaustive
  enumeration of the unique splits is added as a cross-check.
"""
import csv
import glob
import itertools
import json
import os
import sys
import time
import warnings

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.dirname(HERE)
RAW = os.path.join(EXP, "raw")
sys.path.insert(0, HERE)
import survival  # noqa: E402
import full_dv4_analyze as fda  # noqa: E402

TAU = 1800.0
ORACLES = fda.ORACLES
PAIRS = list(itertools.combinations(ORACLES, 2))
DATASETS = {"primary": "CONFIRMATORY (frozen primary, DV4 item 3)",
            "sens_orig": "SENSITIVITY (pre-registered, DV4 item 3: flagged originals)",
            "expl_nohang": "EXPLORATORY (not pre-registered)"}
SCRIPT = "02_experiments/scripts/compute_metrics.py"
PAPER_SHA256 = None


def rel(p):
    return os.path.relpath(p, EXP).replace(os.sep, "/")


def raw(x):
    """csv form of an unrounded value: shortest repr that round-trips; '' for a missing / NaN value."""
    return "" if x is None or (isinstance(x, float) and np.isnan(x)) else repr(float(x))


# ----------------------------------------------------------------------------------------------------------- extract
def flag_pattern(w, med):
    if not w or med is None:
        return ""
    trail = 0
    for x in reversed(w):
        if x == 0:
            trail += 1
        else:
            break
    if trail >= 5:
        return "terminal_zero"
    run = best = 0
    for x in w:
        run = run + 1 if x == 0 else 0
        best = max(best, run)
    return "zero_streak_recovered" if best >= 5 else "slowdown_nonzero"


def flag_onset(w, med):
    run = 0
    for i, x in enumerate(w):
        run = run + 1 if x < 0.5 * med else 0
        if run >= 5:
            return i - 4 + 1
    return ""


def extract(out):
    ver = json.load(open(os.path.join(out, "checksum_verification.json"), encoding="utf-8"))
    bad = [c for c, r in ver["cells"].items() if r["verdict"] != "PASS"]
    if bad or ver["cells_total"] != 27:
        sys.exit(f"REFUSED: checksum verification not PASS for {bad} (total {ver['cells_total']})")
    plan = json.load(open(os.path.join(RAW, "FULL_DV4_plan.json"), encoding="utf-8"))
    seed_idx = {s: i + 1 for i, s in enumerate(plan["seeds"])}
    rows, wrows = [], []
    for order, pc in enumerate(plan["cells"], 1):
        raw = os.path.join(RAW, pc["cell_id"])
        cell = fda.read_cell(raw, False)
        assert cell["unit"] == pc["bug_id"] and cell["oracle"] == pc["oracle"]
        assert sorted(cell["seeds"]) == sorted(plan["seeds"]), f"{pc['cell_id']}: seed set differs from the plan"
        tp = dict(zip(cell["seeds"], zip(cell["t"], cell["e"])))
        ts = dict(zip(cell["seeds"], zip(cell["t_sens"], cell["e_sens"])))
        folders = {}
        for cj in sorted(glob.glob(os.path.join(raw, "*", "*", "seed_*", "cmd.json"))):
            rd = os.path.dirname(cj)
            c = json.load(open(cj, encoding="utf-8"))
            folders.setdefault(int(c["cell"]["seed"]), {})["rerun1" if rd.endswith("_rerun1") else "orig"] = (rd, c)
        for seed in cell["seeds"]:
            for kind, (rd, c) in sorted(folders[seed].items()):
                if kind == "rerun1" or "rerun1" not in folders[seed]:
                    t, e = tp[seed]
                else:
                    t, e = ts[seed]
                done = json.load(open(os.path.join(rd, "DONE"), encoding="utf-8"))
                thp = os.path.join(rd, "throughput.json")
                th = json.load(open(thp, encoding="utf-8")) if os.path.exists(thp) else {}
                w = th.get("windows_qps") or []
                med = th.get("median_windows_1_5")
                verd = {}
                evp = os.path.join(rd, "events.jsonl")
                if os.path.exists(evp):
                    for ln in open(evp, encoding="utf-8"):
                        if ln.strip():
                            v = json.loads(ln).get("matcher")
                            verd[str(v)] = verd.get(str(v), 0) + 1
                ops = done.get("ops") or {}
                flagged = th.get("flag") is True
                rows.append(dict(
                    cell_order=order, cell_id=pc["cell_id"], unit=cell["unit"], oracle=cell["oracle"], seed=seed,
                    seed_index=seed_idx[seed], run=kind, t_s=repr(float(t)), event=int(e),
                    flag=th.get("flag", ""), n_windows=th.get("n_windows", ""),
                    flag_pattern=flag_pattern(w, med) if flagged else "",
                    flag_onset_window=flag_onset(w, med) if flagged else "",
                    mean_qps=round(float(np.mean(w)), 2) if w else "", median_w1_5=med if med is not None else "",
                    suspend_suspected=int(bool(c.get("suspend_suspected"))),
                    rerun_reason=done.get("rerun_reason") or "", stop_reason=done.get("stop_reason", ""),
                    run_wall_s=done.get("run_wall_s", ""), inflight_at_admission=ops.get("inflight_at_admission", ""),
                    max_private_gb=ops.get("max_private_gb", ""), solo=ops.get("solo", ""),
                    env_aborts_before=ops.get("env_aborts_before", ""),
                    buglog_verdicts=json.dumps(verd, sort_keys=True), src=rel(rd)))
                for i, x in enumerate(w, 1):
                    wrows.append((pc["cell_id"], seed, kind, i, x))
        print(f"extract {order:2d}/27 {pc['cell_id']}: seeds {len(cell['seeds'])} folders "
              f"{sum(len(v) for v in folders.values())} events(primary) {sum(cell['e'])}", flush=True)
    with open(os.path.join(out, "runs.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    with open(os.path.join(out, "throughput_windows.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["cell_id", "seed", "run", "window", "qps"])
        w.writerows(wrows)
    print(f"runs.csv rows {len(rows)} (orig {sum(r['run'] == 'orig' for r in rows)}, rerun1 "
          f"{sum(r['run'] == 'rerun1' for r in rows)}); throughput_windows.csv rows {len(wrows)}")


# ----------------------------------------------------------------------------------------------------------- analyze
def load_runs(out):
    rows = list(csv.DictReader(open(os.path.join(out, "runs.csv"), encoding="utf-8")))
    for r in rows:
        r["seed"], r["seed_index"], r["event"] = int(r["seed"]), int(r["seed_index"]), int(r["event"])
        r["t_s"] = float(r["t_s"])
        r["suspend_suspected"] = int(r["suspend_suspected"])
    return rows


def build_cells(rows, ds):
    by = {}
    for r in rows:
        by.setdefault((r["unit"], r["oracle"]), {}).setdefault(r["seed_index"], {})[r["run"]] = r
    cells = {}
    for key, seeds in sorted(by.items()):
        chosen = []
        for i in sorted(seeds):
            o, rr = seeds[i]["orig"], seeds[i].get("rerun1")
            if rr is None:
                pick = o
            elif ds == "primary":
                pick = rr
            elif ds == "sens_orig":
                pick = rr if (o["suspend_suspected"] or o["rerun_reason"] not in ("throughput_flag", "")) else o
            else:
                keep_orig = o["rerun_reason"] == "throughput_flag" and o["flag_pattern"] == "terminal_zero"
                pick = o if keep_orig else rr
            chosen.append(pick)
        t = np.array([c["t_s"] for c in chosen])
        e = np.array([c["event"] for c in chosen])
        assert len(t) == 20 and np.all(t[e == 0] == TAU) and np.all(t[e == 1] <= TAU)
        cells[key] = dict(unit=key[0], oracle=key[1], t=t, e=e, n_rerun_used=sum(c["run"] == "rerun1" for c in chosen),
                          cell_id=chosen[0]["cell_id"], src="02_experiments/raw/" + chosen[0]["cell_id"])
    return cells


def fast_boot(a, b, n_boot=10000, seed=41):
    """= survival.bootstrap_rmst_diff(paired=True): same generator calls; RMST(KM) = mean(min(T, tau)) because every
    censored time equals tau (asserted in build_cells), so no KM table is needed per resample."""
    xa, xb = np.minimum(a["t"], TAU), np.minimum(b["t"], TAU)
    rng = np.random.default_rng(seed)
    n = len(xa)
    out = np.empty(n_boot)
    for i in range(n_boot):
        ia = rng.integers(0, n, n)
        out[i] = xa[ia].mean() - xb[ia].mean()
    lo, hi = np.quantile(out, [0.025, 0.975])
    return dict(diff=float(xa.mean() - xb.mean()), lo=float(lo), hi=float(hi))


def fast_p_disagree(a, b, ref, k, n_draws=2000, seed=41):
    """= full_dv4_analyze.p_disagree (same generator calls); k-run RMST = mean(min(T, tau)) as in fast_boot."""
    rng = np.random.default_rng(seed)
    xa, xb = np.minimum(a["t"], TAU), np.minimum(b["t"], TAU)
    dis = same = tie = 0
    for _ in range(n_draws):
        ia = rng.choice(len(xa), k, replace=False)
        ib = rng.choice(len(xb), k, replace=False)
        d = xb[ib].mean() - xa[ia].mean()
        if abs(d) < 1e-9:
            tie += 1
        elif (d > 0) == (ref > 0):
            same += 1
        else:
            dis += 1
    prim = dis / (dis + same) if (dis + same) else float("nan")
    return prim, (dis + tie) / n_draws, tie / n_draws


def holm(ps):
    idx = [i for i, p in enumerate(ps) if p is not None and not np.isnan(p)]
    out = [None] * len(ps)
    m, run = len(idx), 0.0
    for rank, i in enumerate(sorted(idx, key=lambda i: ps[i])):
        run = max(run, min(1.0, (m - rank) * ps[i]))
        out[i] = run
    return out


def safe_logrank(cells_list):
    t = np.concatenate([c["t"] for c in cells_list])
    e = np.concatenate([c["e"] for c in cells_list])
    g = np.concatenate([[c["oracle"]] * len(c["t"]) for c in cells_list])
    if e.sum() == 0:
        return None
    try:
        r = survival.logrank(t, e, g)
        return None if np.isnan(r["p"]) else (r["chi2"], r["df"], r["p"])
    except np.linalg.LinAlgError:
        return None


def rank_desc(vals, rng):
    """Paper Eq. 6 Rank: larger value = better = rank 1; ties broken by random assignment."""
    vals = np.asarray(vals, float)
    order = np.lexsort((rng.random(len(vals)), -vals))
    r = np.empty(len(vals))
    r[order] = np.arange(1, len(vals) + 1)
    return r


def spearman(r1, r2):
    n = len(r1)
    return 1 - 6 * float(np.sum((r1 - r2) ** 2)) / (n * (n * n - 1))


def half_outcome(perf, units, rng):
    ranks = np.array([rank_desc(perf[u], rng) for u in units])  # Eq. 6 per unit, perf = -RMST
    return rank_desc(-ranks.mean(axis=0), rng), ranks.mean(axis=0)  # Eq. 7


def interp(g):
    a = abs(g)
    lab = ("negligible" if a < 0.10 else "weak" if a < 0.40 else "moderate" if a < 0.70 else "strong" if a < 0.90
           else "very strong")
    return lab + (" agreement" if g >= 0 else " disagreement")


def m6(cells, units, tools, n_splits=2000, seed=41):
    perf = {u: np.array([-float(np.minimum(cells[(u, o)]["t"], TAU).mean()) for o in tools]) for u in units}
    h = len(units) // 2
    tied_units = sum(len(set(np.round(perf[u], 9))) < len(tools) for u in units)
    rng = np.random.default_rng(seed)
    vals, tied_outcome = [], 0
    for _ in range(n_splits):
        p = rng.permutation(len(units))
        b1, b2 = [units[i] for i in p[:h]], [units[i] for i in p[h:2 * h]]
        (o1, m1), (o2, m2) = half_outcome(perf, b1, rng), half_outcome(perf, b2, rng)
        tied_outcome += (len(set(np.round(m1, 9))) < len(tools)) or (len(set(np.round(m2, 9))) < len(tools))
        vals.append(spearman(o1, o2))
    vals = np.array(vals)
    # exhaustive cross-check: every unique unordered pair of disjoint halves, 200 tie-break redraws each
    rng2 = np.random.default_rng(seed)
    ex, n_unique = [], 0
    for b1 in itertools.combinations(range(len(units)), h):
        rest = [i for i in range(len(units)) if i not in b1]
        for b2 in itertools.combinations(rest, h):
            if b1 < b2:
                n_unique += 1
                u1, u2 = [units[i] for i in b1], [units[i] for i in b2]
                ex.append(np.mean([spearman(half_outcome(perf, u1, rng2)[0], half_outcome(perf, u2, rng2)[0])
                                   for _ in range(200)]))
    dist = {str(v): int(c) for v, c in zip(*np.unique(np.round(vals, 6), return_counts=True))}
    return dict(gamma=float(vals.mean()), n_splits=n_splits, half_size=h, n_units=len(units), n_tools=len(tools),
                distribution=dist, units_with_tied_rmst=int(tied_units), splits_with_tied_mean_rank=int(tied_outcome),
                gamma_exhaustive=float(np.mean(ex)), n_unique_splits=n_unique, interpretation=interp(vals.mean()))


def analyze(out):
    t0 = time.process_time()
    rows = load_runs(out)
    app = fda.applicability()
    units = sorted({r["unit"] for r in rows})
    assert len(units) == 9 and len(rows) >= 540
    M = {}

    def put(mid, value, formula, label, num=None, den=None, src="03_derived/full_dv4/runs.csv", ddof=None, **kw):
        assert mid not in M, mid
        M[mid] = dict(value=value, formula=formula, numerator=num, denominator=den, source_file=src, ddof=ddof,
                      label=label, script=SCRIPT, **kw)

    tabs = {k: [] for k in ("cells", "pairs", "hr2", "m6", "logrank", "flags", "km", "summary")}
    # ---- design / exclusions / flags (dataset independent)
    orig = [r for r in rows if r["run"] == "orig"]
    rer = [r for r in rows if r["run"] == "rerun1"]
    ver = json.load(open(os.path.join(out, "checksum_verification.json"), encoding="utf-8"))
    put("design.cells", len({r["cell_id"] for r in rows}), "distinct cell folders analysed", "DESCRIPTIVE")
    put("design.runs_original", len(orig), "original runs (one per cell x seed)", "DESCRIPTIVE", len(orig), 540)
    put("design.runs_rerun1", len(rer), "seed_<s>_rerun1 folders", "DESCRIPTIVE")
    put("design.excluded_not_data_folders", ver["excluded_not_data"]["n_folders"],
        "raw/_quarantine*/ + raw/_aborted*/ folders, never read", "DESCRIPTIVE",
        src="03_derived/full_dv4/checksum_verification.json",
        seed_folders_direct=ver["excluded_not_data"]["seed_folders_direct"],
        quarantine_log_lines=ver["excluded_not_data"]["quarantine_log_lines"])
    put("design.checksum_cells_pass", ver["cells_pass"], "cells whose SHA256SUMS.txt re-hash is 100 % ok",
        "DESCRIPTIVE", ver["cells_pass"], ver["cells_total"], src="03_derived/full_dv4/checksum_verification.json")
    n_flag = sum(r["flag"] == "True" for r in orig)
    put("flags.original_flagged", n_flag, "original runs with throughput flag True", "DESCRIPTIVE", n_flag, len(orig),
        share=round(n_flag / len(orig), 4))
    put("flags.original_too_short", sum(r["flag"] == "too_short" for r in orig),
        "original runs with < 10 complete windows (cannot be flagged)", "DESCRIPTIVE")
    put("flags.host_sleep_originals", sum(r["suspend_suspected"] for r in orig),
        "original runs with suspend_suspected (prereg s7 exclusion)", "DESCRIPTIVE")
    reasons = {}
    for r in orig:
        if r["rerun_reason"]:
            reasons[r["rerun_reason"]] = reasons.get(r["rerun_reason"], 0) + 1
    put("flags.rerun_reasons", reasons, "DONE.rerun_reason of original runs", "DESCRIPTIVE")
    rr_flag = sum(r["flag"] == "True" for r in rer)
    put("flags.rerun_flagged_again", rr_flag, "rerun1 runs flagged again (kept, DV4 item 3)", "DESCRIPTIVE", rr_flag,
        len(rer), share=round(rr_flag / len(rer), 4) if rer else None)
    pat = {}
    for r in orig:
        if r["flag"] == "True":
            pat[r["flag_pattern"]] = pat.get(r["flag_pattern"], 0) + 1
    put("flags.original_flag_patterns", pat, "EXPLORATORY classification of flagged originals: terminal_zero = >= 5 "
        "trailing windows with 0 queries/s; zero_streak_recovered = >= 5 consecutive zero windows, not trailing; "
        "slowdown_nonzero = otherwise", "EXPLORATORY")
    by_seed = {}
    for r in orig:
        if r["flag"] == "True":
            by_seed[str(r["seed_index"])] = by_seed.get(str(r["seed_index"]), 0) + 1
    put("flags.original_flagged_by_seed_index", dict(sorted(by_seed.items(), key=lambda kv: int(kv[0]))),
        "flagged original runs per seed index (each seed runs in 27 cells)", "EXPLORATORY", n_flag, len(orig),
        seed_indices_never_flagged=20 - len(by_seed))
    rmap = {(r["cell_id"], r["seed"]): r for r in rer}
    xt = {}
    same_onset = n_both = 0
    for r in orig:
        q = rmap.get((r["cell_id"], r["seed"]))
        if q is None or r["rerun_reason"] != "throughput_flag":
            continue
        k = f"orig event={r['event']} / rerun event={q['event']}"
        xt[k] = xt.get(k, 0) + 1
        if q["flag"] == "True":
            n_both += 1
            same_onset += r["flag_onset_window"] == q["flag_onset_window"]
    put("flags.orig_vs_rerun_event_crosstab", xt, "flagged originals vs their re-run: event (1) / censored (0)",
        "EXPLORATORY")
    put("flags.orig_and_rerun_same_onset_window", same_onset, "pairs flagged in both runs whose first flagged window "
        "index is identical", "EXPLORATORY", same_onset, n_both)
    verd = {}
    for r in rows:
        for k, v in json.loads(r["buglog_verdicts"]).items():
            verd[k] = verd.get(k, 0) + v
    put("matcher.buglog_verdicts_all_runs", verd, "events.jsonl matcher verdicts over original + rerun1 folders "
        "(MATCHED = bug-level event; all others are 'other', never counted)", "DESCRIPTIVE")
    for cid in sorted({r["cell_id"] for r in rows}):
        o = [r for r in orig if r["cell_id"] == cid]
        q = [r for r in rer if r["cell_id"] == cid]
        tabs["flags"].append(dict(
            cell_id=cid, n_original=len(o), flagged_original=sum(r["flag"] == "True" for r in o),
            terminal_zero=sum(r["flag_pattern"] == "terminal_zero" for r in o),
            zero_streak_recovered=sum(r["flag_pattern"] == "zero_streak_recovered" for r in o),
            slowdown_nonzero=sum(r["flag_pattern"] == "slowdown_nonzero" for r in o),
            host_sleep_original=sum(r["suspend_suspected"] for r in o), n_rerun1=len(q),
            rerun_flagged_again=sum(r["flag"] == "True" for r in q),
            events_original=sum(r["event"] for r in o), events_rerun1=sum(r["event"] for r in q),
            events_flagged_originals=sum(r["event"] for r in o if r["flag"] == "True"),
            median_run_mean_qps_original=round(float(np.median([float(r["mean_qps"]) for r in o if r["mean_qps"]])), 1)
            if any(r["mean_qps"] for r in o) else "",
            label="DESCRIPTIVE flag counts; pattern columns and qps EXPLORATORY"))
    # ---- EXPLORATORY: detection vs in-flight JVM count at admission (DV4-OPS-1 item 4)
    infl = {}
    for r in rows:
        if r["inflight_at_admission"] != "":
            k = str(r["inflight_at_admission"])
            d = infl.setdefault(k, [0, 0])
            d[0] += r["event"]
            d[1] += 1
    put("expl.events_by_inflight_at_admission", {k: dict(events=v[0], runs=v[1]) for k, v in sorted(infl.items())},
        "runs with DONE.ops (driver after DV4-OPS-1), all folders; NOT adjusted for cell (confounded)", "EXPLORATORY")
    put("expl.db_state_size_per_window", "NOT AVAILABLE", "prereg s6 exploratory item 'DB-state size per 60 s window' "
        "was not recorded by the driver (databases are local-only end states); only statements/s windows exist",
        "EXPLORATORY", src="03_derived/full_dv4/throughput_windows.csv")

    checked = False
    for ds, dlabel in DATASETS.items():
        cells = build_cells(rows, ds)
        assert len(cells) == 27
        for c in cells.values():
            r = survival.rmst(c["t"], c["e"], TAU)
            assert abs(r["rmst"] - float(np.minimum(c["t"], TAU).mean())) < 1e-6
            assert abs(r["rmst"] - fda.rmst_np(c["t"], c["e"])) < 1e-6
            c["rmst"], c["se"], c["events"] = r["rmst"], r["se"], int(c["e"].sum())
            c["status"] = app[(c["unit"], c["oracle"])]
            km = survival.kaplan_meier(c["t"], c["e"])
            c["median"] = survival.km_quantile(km, 0.5)
            cid = f"{ds}.cell.{c['unit'][:9]}.{c['oracle']}"
            put(cid + ".events", c["events"], "runs with a bug-level event <= 1800 s", dlabel, c["events"], 20,
                src=c["src"], applicability=c["status"])
            put(cid + ".rmst_s", round(c["rmst"], 1), "RMST(KM, tau = 1800 s) of the 20 runs", dlabel, src=c["src"],
                se=round(c["se"], 1), se_formula="Klein-Moeschberger (survival.rmst)", applicability=c["status"],
                reruns_used=c["n_rerun_used"], value_raw=float(c["rmst"]), se_raw=float(c["se"]))
            tabs["cells"].append(dict(dataset=ds, unit=c["unit"], oracle=c["oracle"], status=c["status"], n=20,
                                      events=c["events"], rmst_s=round(c["rmst"], 1), se_s=round(c["se"], 1),
                                      km_median_s="" if np.isnan(c["median"]) else c["median"],
                                      reruns_used=c["n_rerun_used"],
                                      note="applicable, not rediscovered at tau" if c["status"] == "APPLICABLE" and
                                      c["events"] == 0 else ("NOT-APPLICABLE: never an order/flip/reference (DV4 1c)"
                                                             if c["status"] != "APPLICABLE" else ""), label=dlabel,
                                      rmst_s_raw=raw(c["rmst"]), se_s_raw=raw(c["se"])))
            if ds == "primary":
                for row in km.itertuples():
                    tabs["km"].append(dict(unit=c["unit"], oracle=c["oracle"], time_s=row.time, n_risk=row.n_risk,
                                           n_event=row.n_event, n_censor=row.n_censor, surv=round(row.surv, 4),
                                           lo95=round(row.lo, 4), hi95=round(row.hi, 4), ci="log-log Greenwood"))
        # ---- pair x unit orders
        P = {}
        for (o1, o2), u in itertools.product(PAIRS, units):
            a, b = cells[(u, o1)], cells[(u, o2)]
            bt = fast_boot(a, b)
            if not checked and a["events"] and b["events"]:
                ref = survival.bootstrap_rmst_diff((a["t"], a["e"]), (b["t"], b["e"]), TAU, n_boot=10000, seed=41,
                                                   paired=True)
                assert max(abs(ref[k] - bt[k]) for k in ("diff", "lo", "hi")) < 1e-6, (ref, bt)
                print(f"fast_boot == survival.bootstrap_rmst_diff on {u} {o1} vs {o2}: {ref['diff']:.3f} "
                      f"[{ref['lo']:.3f}, {ref['hi']:.3f}]")
            s = 0 if bt["lo"] <= 0 <= bt["hi"] else (1 if bt["diff"] > 0 else -1)
            both_app = a["status"] == b["status"] == "APPLICABLE"
            both_ev = a["events"] >= 1 and b["events"] >= 1
            lr = safe_logrank([a, b])
            P[(o1, o2, u)] = dict(o1=o1, o2=o2, unit=u, diff=bt["diff"], lo=bt["lo"], hi=bt["hi"], sig=s,
                                  both_applicable=both_app, both_events=both_ev, comparable=both_app and both_ev,
                                  lr=lr)
            if s != 0:
                pk = [fast_p_disagree(a, b, -s, k) for k in range(1, 11)]
                if not checked and a["events"] and b["events"]:
                    for k in (1, 2, 10):
                        refp = fda.p_disagree((a["t"], a["e"]), (b["t"], b["e"]), -s, k)
                        assert all((np.isnan(x) and np.isnan(y)) or abs(x - y) < 1e-12
                                   for x, y in zip(refp, pk[k - 1])), (k, refp, pk[k - 1])
                    print(f"fast_p_disagree == full_dv4_analyze.p_disagree on {u} {o1} vs {o2} (k = 1, 2, 10)")
                    checked = True
                P[(o1, o2, u)]["pk"] = pk
        # Holm across units within each pair (log-rank, descriptive RQ3 support), applicable pairs only
        for o1, o2 in PAIRS:
            keys = [(o1, o2, u) for u in units if P[(o1, o2, u)]["both_applicable"]]
            adj = holm([P[k]["lr"][2] if P[k]["lr"] else None for k in keys])
            for k, a_ in zip(keys, adj):
                P[k]["holm"] = a_
        for k, p in P.items():
            pid = f"{ds}.pair.{p['o1']}_vs_{p['o2']}.{p['unit'][:9]}"
            lbl = dlabel if p["both_applicable"] else dlabel + " - NOT-APPLICABLE pair: descriptive only (DV4 1c)"
            put(pid + ".rmst_diff_s", round(p["diff"], 1), "RMST(o1) - RMST(o2); 95 % paired percentile bootstrap, "
                "10,000 resamples of seed index, default_rng(41)", lbl, lo=round(p["lo"], 1), hi=round(p["hi"], 1),
                significant_sign=p["sig"], comparable_DV4_1a=p["comparable"], value_raw=p["diff"], lo_raw=p["lo"],
                hi_raw=p["hi"])
            tabs["pairs"].append(dict(
                dataset=ds, pair=f"{p['o1']} vs {p['o2']}", unit=p["unit"], both_applicable=p["both_applicable"],
                both_events=p["both_events"], comparable=p["comparable"], rmst_diff_s=round(p["diff"], 1),
                lo95=round(p["lo"], 1), hi95=round(p["hi"], 1), significant_sign=p["sig"],
                faster_oracle=("" if p["sig"] == 0 else (p["o2"] if p["sig"] > 0 else p["o1"])),
                logrank_chi2="" if not p["lr"] else round(p["lr"][0], 3),
                logrank_p="" if not p["lr"] else f"{p['lr'][2]:.4g}",
                logrank_p_holm="" if p.get("holm") is None else f"{p['holm']:.4g}",
                p_disagree_1="" if "pk" not in p or np.isnan(p["pk"][0][0]) else round(p["pk"][0][0], 4),
                p_disagree_1_ties_as_disagree="" if "pk" not in p else round(p["pk"][0][1], 4),
                tie_share_k1="" if "pk" not in p else round(p["pk"][0][2], 4), label=dlabel,
                rmst_diff_s_raw=raw(p["diff"]), lo95_raw=raw(p["lo"]), hi95_raw=raw(p["hi"]),
                logrank_p_raw="" if not p["lr"] else raw(p["lr"][2]), logrank_p_holm_raw=raw(p.get("holm")),
                p_disagree_1_raw="" if "pk" not in p else raw(p["pk"][0][0]),
                p_disagree_1_ties_as_disagree_raw="" if "pk" not in p else raw(p["pk"][0][1])))
        # ---- H-R1 (DV4 1(a), 1(d))
        n_eval = n_flip = 0
        for o1, o2 in PAIRS:
            comp = [P[(o1, o2, u)] for u in units if P[(o1, o2, u)]["comparable"]]
            dirs = [p["sig"] for p in comp]
            ev = len(comp) >= 2
            flip = ev and (1 in dirs) and (-1 in dirs)
            n_eval += ev
            n_flip += flip
            put(f"{ds}.hr1.pair.{o1}_vs_{o2}", dict(comparable_units=len(comp), evaluable=bool(ev),
                                                    sig_o2_faster=dirs.count(1), sig_o1_faster=dirs.count(-1),
                                                    not_significant=dirs.count(0), both_directions=bool(flip)),
                "DV4 1(a): comparable = both APPLICABLE and >= 1 event each; evaluable = >= 2 comparable units", dlabel,
                num=len(comp), den=sum(P[(o1, o2, u)]["both_applicable"] for u in units))
        put(f"{ds}.hr1.evaluable_pairs", n_eval, "pairs with >= 2 comparable units", dlabel, n_eval, len(PAIRS))
        if n_eval >= 2:
            m5 = n_flip / n_eval
            put(f"{ds}.hr1.M5", round(m5, 4), "evaluable pairs with a significant order in both directions / "
                "evaluable pairs; H-R1 supported iff M5 >= 0.30", dlabel, n_flip, n_eval,
                decision="H-R1 SUPPORTED" if m5 >= 0.30 else "H-R1 NOT SUPPORTED", threshold=0.30, value_raw=m5)
        else:
            put(f"{ds}.hr1.M5", "not testable", "DV4 1(d): fewer than 2 of 3 pairs evaluable", dlabel, n_flip, n_eval,
                decision="H-R1 NOT TESTABLE")
        # ---- H-R2 / P_disagree(k) / k*
        scopes = {
            "applicable_text": (lambda p: p["both_applicable"], "PRE-SPECIFIED PRIMARY scope (text of prereg s3 + DV4 "
                                "1(e); DV5 item 2)"),
            "all_text": (lambda p: True, "LOCKED all-cells sensitivity (text; DV5 item 2)"),
            "applicable": (lambda p: p["comparable"], "SENSITIVITY: pre-data script filter >= 1 event each (not in "
                           "the frozen text; DV5 item 2)"),
            "all": (lambda p: p["both_events"], "SENSITIVITY: pre-data script filter >= 1 event each (not in the "
                    "frozen text; DV5 item 2)")}
        for sc, (sel, slabel) in scopes.items():
            per_unit, per_unit_s, n_pu = {}, {}, 0
            for u in units:
                pus = [P[(o1, o2, u)] for o1, o2 in PAIRS if sel(P[(o1, o2, u)]) and "pk" in P[(o1, o2, u)]]
                if not pus:
                    continue
                n_pu += len(pus)
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    per_unit[u] = [float(np.nanmean([p["pk"][k][0] for p in pus])) for k in range(10)]
                per_unit_s[u] = [float(np.mean([p["pk"][k][1] for p in pus])) for k in range(10)]
            lab = f"{dlabel} / {slabel}"
            base = f"{ds}.hr2.{sc}"
            if not per_unit:
                put(base + ".P_disagree_1", "not computable", "no (pair, unit) with a significant reference order",
                    lab, 0, 0, decision="H-R2 NOT TESTABLE")
                continue
            us = sorted(per_unit)
            A = np.array([per_unit[u] for u in us])
            S = np.array([per_unit_s[u] for u in us])
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                pk = np.nanmean(A, axis=0)
            pks = S.mean(axis=0)
            rng = np.random.default_rng(41)
            bs = np.empty((10000, 10))
            bss = np.empty((10000, 10))
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                for i in range(10000):
                    ix = rng.integers(0, len(us), len(us))
                    bs[i] = np.nanmean(A[ix], axis=0)
                    bss[i] = S[ix].mean(axis=0)
            lo, hi = np.nanquantile(bs, 0.025, axis=0), np.nanquantile(bs, 0.975, axis=0)
            los, his = np.quantile(bss, 0.025, axis=0), np.quantile(bss, 0.975, axis=0)
            kstar = next((k + 1 for k in range(10) if 1 - pk[k] >= 0.90), "> 10")
            kstar_s = next((k + 1 for k in range(10) if 1 - pks[k] >= 0.90), "> 10")
            put(base + ".P_disagree_1", round(float(pk[0]), 4), "mean over units of the unit's mean P_disagree(1) over "
                "its pairs with a significant reference order; 2,000 draws, default_rng(41); both-censored ties "
                "excluded; H-R2 supported iff >= 0.20", lab, den=len(us), n_pair_units=n_pu, units=[u[:9] for u in us],
                ci95=[round(float(lo[0]), 4), round(float(hi[0]), 4)],
                ci_formula="percentile bootstrap over units, 10,000 resamples, default_rng(41)",
                decision="H-R2 SUPPORTED" if pk[0] >= 0.20 else "H-R2 NOT SUPPORTED", threshold=0.20,
                caveat=None if len(us) > 2 else f"statistic rests on {len(us)} unit(s): the bootstrap over units is "
                "degenerate or near so; k*_0.9 must not be read as evaluation guidance (review_round1 B.3)",
                value_raw=float(pk[0]), ci95_raw=[float(lo[0]), float(hi[0])])
            put(base + ".P_disagree_1_ties_as_disagree", round(float(pks[0]), 4), "same, ties counted as disagreement "
                "(pre-registered sensitivity)", lab, den=len(us),
                ci95=[round(float(los[0]), 4), round(float(his[0]), 4)],
                decision="H-R2 SUPPORTED" if pks[0] >= 0.20 else "H-R2 NOT SUPPORTED", threshold=0.20,
                value_raw=float(pks[0]), ci95_raw=[float(los[0]), float(his[0])])
            put(base + ".P_disagree_k", {str(k + 1): round(float(pk[k]), 4) for k in range(10)},
                "P_disagree(k), k = 1..10, ties excluded", lab, den=len(us),
                ci95={str(k + 1): [round(float(lo[k]), 4), round(float(hi[k]), 4)] for k in range(10)},
                value_raw={str(k + 1): float(pk[k]) for k in range(10)},
                ci95_raw={str(k + 1): [float(lo[k]), float(hi[k])] for k in range(10)})
            put(base + ".kstar_0.9", kstar, "smallest k in 1..10 with 1 - P_disagree(k) >= 0.90 ('> 10' if none)", lab,
                den=len(us), kstar_ties_as_disagree=kstar_s)
            for k in range(10):
                tabs["hr2"].append(dict(dataset=ds, scope=sc, k=k + 1, n_units=len(us), n_pair_units=n_pu,
                                        p_disagree=round(float(pk[k]), 4), lo95=round(float(lo[k]), 4),
                                        hi95=round(float(hi[k]), 4), p_disagree_ties_as_disagree=round(float(pks[k]), 4),
                                        lo95_ties=round(float(los[k]), 4), hi95_ties=round(float(his[k]), 4),
                                        kstar=kstar, kstar_ties=kstar_s, label=lab, p_disagree_raw=raw(pk[k]),
                                        lo95_raw=raw(lo[k]), hi95_raw=raw(hi[k]),
                                        p_disagree_ties_as_disagree_raw=raw(pks[k]), lo95_ties_raw=raw(los[k]),
                                        hi95_ties_raw=raw(his[k])))
        # ---- log-rank omnibus within unit, Holm across units (prereg s6, descriptive)
        for sc in ("applicable", "all"):
            res = []
            for u in units:
                cl = [cells[(u, o)] for o in ORACLES if sc == "all" or cells[(u, o)]["status"] == "APPLICABLE"]
                res.append((u, len(cl), safe_logrank(cl)))
            adj = holm([r[2][2] if r[2] else None for r in res])
            for (u, ng, lr), a_ in zip(res, adj):
                lab = dlabel + (" - descriptive (prereg s6)" if sc == "applicable" else
                                " - descriptive, includes NOT-APPLICABLE cells")
                put(f"{ds}.logrank.{sc}.{u[:9]}", "not computable (0 events)" if not lr else float(f"{lr[2]:.4g}"),
                    "k-sample log-rank p across the oracles of the unit; Holm across units", lab,
                    chi2=None if not lr else round(lr[0], 3), df=None if not lr else lr[1], groups=ng,
                    p_holm=None if a_ is None else float(f"{a_:.4g}"),
                    value_raw="not computable (0 events)" if not lr else float(lr[2]),
                    p_holm_raw=None if a_ is None else float(a_))
                tabs["logrank"].append(dict(dataset=ds, scope=sc, unit=u, groups=ng,
                                            chi2="" if not lr else round(lr[0], 3), df="" if not lr else lr[1],
                                            p="" if not lr else f"{lr[2]:.4g}",
                                            p_holm="" if a_ is None else f"{a_:.4g}", label=lab,
                                            p_raw="" if not lr else raw(lr[2]), p_holm_raw=raw(a_)))
        # ---- M6
        full_units = [u for u in units if all(cells[(u, o)]["status"] == "APPLICABLE" for o in ORACLES)]
        for sc, us, slabel in (("applicable", full_units, "scope: units where all 3 oracles are APPLICABLE (reading "
                                "of DV4 1(e) chosen post-data)"),
                               ("all", units, "scope: all cells (locked computation, sensitivity)")):
            r = m6(cells, us, ORACLES)
            lab = f"SECONDARY, no hypothesis - POST-DATA IMPLEMENTATION (DV5 item 1) / dataset {ds} / {slabel}"
            put(f"{ds}.m6.{sc}.gamma", round(r["gamma"], 4), "mean split-half reliability: mean Spearman rho (paper "
                "Eq. 2) between the oracle rankings (Eq. 6-7, by N = 20 RMST, random tie-break) of two disjoint halves "
                "of size floor(|B|/2) (Eq. 3-4); 2,000 random splits, default_rng(41)", lab, den=r["n_splits"],
                half_size=r["half_size"], n_units=r["n_units"], n_tools=r["n_tools"],
                rho_distribution=r["distribution"], units_with_tied_rmst=r["units_with_tied_rmst"],
                splits_with_tied_mean_rank=r["splits_with_tied_mean_rank"],
                gamma_exhaustive_crosscheck=round(r["gamma_exhaustive"], 4), n_unique_splits=r["n_unique_splits"],
                interpretation_paper_table1=r["interpretation"], paper_pdf_sha256=PAPER_SHA256,
                paper="Madadi et al., Proc. ACM Softw. Eng. 3 (FSE), FSE084, 2026, 10.1145/3797112, Eq. 2-4, 6-7",
                value_raw=float(r["gamma"]), gamma_exhaustive_crosscheck_raw=float(r["gamma_exhaustive"]))
            tabs["m6"].append(dict(dataset=ds, scope=sc, n_units=r["n_units"], half_size=r["half_size"],
                                   n_tools=r["n_tools"], gamma=round(r["gamma"], 4),
                                   gamma_exhaustive=round(r["gamma_exhaustive"], 4),
                                   n_unique_splits=r["n_unique_splits"], rho_distribution=json.dumps(r["distribution"]),
                                   units_with_tied_rmst=r["units_with_tied_rmst"],
                                   splits_with_tied_mean_rank=r["splits_with_tied_mean_rank"],
                                   interpretation=r["interpretation"], label=lab, gamma_raw=raw(r["gamma"]),
                                   gamma_exhaustive_raw=raw(r["gamma_exhaustive"])))
        # ---- summary row for the flag-rule sensitivity table
        g = lambda k, f="value": M.get(f"{ds}.{k}", {}).get(f, "")  # noqa: E731
        tabs["summary"].append(dict(
            dataset=ds, label=dlabel, total_events=sum(c["events"] for c in cells.values()),
            cells_with_events=sum(c["events"] > 0 for c in cells.values()),
            reruns_used=sum(c["n_rerun_used"] for c in cells.values()),
            hr1_evaluable_pairs=g("hr1.evaluable_pairs"), hr1_M5=g("hr1.M5"), hr1_decision=g("hr1.M5", "decision"),
            hr2_P1_primary_text=g("hr2.applicable_text.P_disagree_1"),
            hr2_decision_primary_text=g("hr2.applicable_text.P_disagree_1", "decision"),
            hr2_P1_ties_primary_text=g("hr2.applicable_text.P_disagree_1_ties_as_disagree"),
            kstar_primary_text=g("hr2.applicable_text.kstar_0.9"),
            hr2_P1_all_text=g("hr2.all_text.P_disagree_1"), kstar_all_text=g("hr2.all_text.kstar_0.9"),
            hr2_P1_script_filter=g("hr2.applicable.P_disagree_1"),
            hr2_decision_script_filter=g("hr2.applicable.P_disagree_1", "decision"),
            hr2_P1_ties_script_filter=g("hr2.applicable.P_disagree_1_ties_as_disagree"),
            kstar_script_filter=g("hr2.applicable.kstar_0.9"), hr2_P1_all_script_filter=g("hr2.all.P_disagree_1"),
            m6_applicable_postdata=g("m6.applicable.gamma"), m6_all_postdata=g("m6.all.gamma"),
            **{c + "_raw": (lambda v: raw(v) if isinstance(v, float) else "")(g(k, "value_raw")) for c, k in (
                ("hr1_M5", "hr1.M5"), ("hr2_P1_primary_text", "hr2.applicable_text.P_disagree_1"),
                ("hr2_P1_ties_primary_text", "hr2.applicable_text.P_disagree_1_ties_as_disagree"),
                ("hr2_P1_all_text", "hr2.all_text.P_disagree_1"),
                ("hr2_P1_script_filter", "hr2.applicable.P_disagree_1"),
                ("hr2_P1_ties_script_filter", "hr2.applicable.P_disagree_1_ties_as_disagree"),
                ("hr2_P1_all_script_filter", "hr2.all.P_disagree_1"),
                ("m6_applicable_postdata", "m6.applicable.gamma"), ("m6_all_postdata", "m6.all.gamma"))}))
        print(f"[{ds}] events {tabs['summary'][-1]['total_events']} H-R1 {g('hr1.M5')} ({g('hr1.M5', 'decision')}) "
              f"evaluable {g('hr1.evaluable_pairs')}/3 | H-R2 primary (text) P1 "
              f"{g('hr2.applicable_text.P_disagree_1')} ({g('hr2.applicable_text.P_disagree_1', 'decision')}) k* "
              f"{g('hr2.applicable_text.kstar_0.9')} | script-filter P1 {g('hr2.applicable.P_disagree_1')} k* "
              f"{g('hr2.applicable.kstar_0.9')} | "
              f"M6 {g('m6.applicable.gamma')} / all {g('m6.all.gamma')}", flush=True)

    os.makedirs(os.path.join(out, "tables"), exist_ok=True)
    names = dict(cells="tab_01_cells_applicability.csv", pairs="tab_02_pair_unit_orders.csv",
                 hr2="tab_03_p_disagree_k.csv", summary="tab_04_flag_rule_sensitivity.csv", m6="tab_05_m6_split_half.csv",
                 logrank="tab_06_logrank_omnibus.csv", flags="tab_07_flags_per_cell.csv", km="tab_08_km_curves_primary.csv")
    for k, name in names.items():
        with open(os.path.join(out, "tables", name), "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(tabs[k][0]), lineterminator="\n")
            w.writeheader()
            w.writerows(tabs[k])
    meta = dict(study="F41 DV4 full study (SQLite only): 9 units x 3 oracles x 20 runs, tau 1800 s",
                governing="02_experiments/preregistration_LOCKED.md + DEVIATIONS.md DV1/DV3/DV4/DV4-OPS-1/DV5",
                entry_point="python -I 02_experiments/scripts/compute_metrics.py all 03_derived/full_dv4",
                datasets=DATASETS, numpy=np.__version__,
                event_time_reference="SQLancer stamps read at the fixed recording offset UTC+07:00 "
                "(02_experiments/scripts/event_time.py); independent of the zone of the analysing machine",
                rounding="<f>_raw = unrounded companion of the rounded field <f>; tables are formatted from _raw",
                id_scheme="<dataset>.<family>.<...>; dataset-independent families: design, flags, matcher, expl")
    json.dump(dict(meta=meta, metrics=M), open(os.path.join(out, "metrics.json"), "w", encoding="utf-8", newline="\n"),
              indent=1)
    print(f"metrics {len(M)} -> metrics.json; tables {len(names)}; cpu_s {round(time.process_time() - t0, 1)}")
    for k in ("design.runs_original", "design.runs_rerun1", "design.excluded_not_data_folders",
              "flags.original_flagged", "flags.rerun_flagged_again", "flags.host_sleep_originals",
              "flags.rerun_reasons", "flags.original_flag_patterns", "flags.orig_vs_rerun_event_crosstab",
              "flags.orig_and_rerun_same_onset_window", "matcher.buglog_verdicts_all_runs",
              "expl.events_by_inflight_at_admission"):
        print(k, M[k]["value"], M[k]["numerator"], M[k]["denominator"])


if __name__ == "__main__":
    mode, out = sys.argv[1], os.path.abspath(sys.argv[2])
    pj = os.path.join(out, "m6_paper_provenance.json")
    if os.path.exists(pj):
        PAPER_SHA256 = json.load(open(pj, encoding="utf-8")).get("pdf_sha256")
    if mode in ("extract", "all"):
        extract(out)
    if mode in ("analyze", "all"):
        analyze(out)
    print(f"cpu_s_total {time.process_time():.1f}")
