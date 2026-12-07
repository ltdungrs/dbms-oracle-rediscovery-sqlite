# -*- coding: utf-8 -*-
"""F41 DV3 item 4 mini-pilot analysis. Event per run (DV3 item 1.3 / DV1 item 4 timing): earliest bug log whose
logged oracle check shows the violation on B(P_u) and not on B(F_u) (matcher verdict MATCHED with --buggy-lib/--fixed-lib),
event time = its "-- Time:" minus the run start (local clock, 1 s resolution, clamped at 0); censored at tau = 1,800 s.
Per cell: events, RMST (KM, tau) with SE (scripts/survival.py). GO iff G1 >= 6 admitted SQLite units after V1/V2
merges AND G2 V2 off-diagonal false-match rate <= 0.05 AND G3 >= 2 of 3 cells with >= 1 event <= 1,800 s.
Unjudged bug logs (none expected) are judged first with pilot_analyze.judge (same matcher command as the run).
usage: python -I dv3_minipilot_analyze.py <out_dir> <raw_run_dir> x3
"""
import csv, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import survival  # noqa: E402
from pilot_analyze import runs_of, verdict_of, local_epoch, judge  # noqa: E402
from run_campaign import bug_files  # noqa: E402
from sqlancer_matcher import parse_log  # noqa: E402

TAU = 1800.0
EXP = os.path.dirname(HERE)


def main(out_dir, raws):
    os.makedirs(out_dir, exist_ok=True)
    gates = json.load(open(os.path.join(EXP, "builds", "validation_gates.json"), encoding="utf-8"))
    rows, metrics, cells = [], {}, []
    lo = hi = None
    for raw in raws:
        judge(raw)
        plan = json.load(open(os.path.join(raw, "plan.json"), encoding="utf-8"))
        pc = plan["pilot_cell"]
        cell = f"c{pc['k']}_{pc['bug_id']}_{pc['oracle']}"
        times, events = [], []
        for rd in runs_of(raw):
            c = json.load(open(os.path.join(rd, "cmd.json"), encoding="utf-8"))
            st = c["start_wall_epoch"]
            lo = st if lo is None else min(lo, st)
            hi = c["end_wall_epoch"] if hi is None else max(hi, c["end_wall_epoch"])
            counts, mt = {}, []
            for f in bug_files(os.path.join(rd, "logs")):
                v, _ = verdict_of(f)
                counts[v or "UNJUDGED"] = counts.get(v or "UNJUDGED", 0) + 1
                if v == "MATCHED":
                    _, info = parse_log(f)
                    mt.append(max(0.0, local_epoch(info["time"]) - st))
            te = min(mt) if mt else None
            ev = int(te is not None and te <= TAU)
            t = te if ev else TAU
            times.append(t)
            events.append(ev)
            rows.append(dict(cell=cell, seed=c["cell"]["seed"], time_s=round(t, 1), event=ev, stop_reason=c["stop_reason"],
                             exit_code=c["exit_code"], run_wall_s=round(c["end_wall_epoch"] - st, 1),
                             suspend_suspected=c["suspend_suspected"], n_bug_logs=sum(counts.values()),
                             verdicts=json.dumps(counts, sort_keys=True),
                             source=os.path.relpath(rd, EXP).replace(os.sep, "/")))
        rm = survival.rmst(times, events, TAU)
        src = os.path.relpath(raw, EXP).replace(os.sep, "/")
        n_ev = sum(events)
        metrics[f"minipilot_{cell}_runs_with_event"] = dict(value=n_ev, formula="count(bug-level event <= 1800 s)",
                                                            numerator=n_ev, denominator=len(events), source_file=src, ddof=None)
        metrics[f"minipilot_{cell}_rmst_s"] = dict(value=round(rm["rmst"], 1), formula="RMST(KM, tau=1800 s)",
                                                   numerator=None, denominator=None, source_file=src, ddof=None,
                                                   se=round(rm["se"], 1))
        cells.append(dict(cell=cell, n=len(events), events=n_ev, rmst_s=round(rm["rmst"], 1), se=round(rm["se"], 1)))
    g1n = len(gates["admitted_after_merge"])
    g2 = gates["V2"]["rate"]
    g3n = sum(1 for c in cells if c["events"] >= 1)
    G1, G2, G3 = g1n >= 6, g2 <= 0.05, g3n >= 2
    metrics["dv3_G1_admitted_units"] = dict(value=g1n, formula="admitted SQLite units after V1 and V2 merges >= 6",
                                            numerator=g1n, denominator=19, source_file="02_experiments/builds/validation_gates.json",
                                            ddof=None, pass_=G1)
    metrics["dv3_G2_v2_false_match_rate"] = dict(value=g2, formula="off-diagonal CONFIRMED / (n(n-1)) <= 0.05",
                                                 numerator=gates["V2"]["false_matches"], denominator=gates["V2"]["off_diagonal"],
                                                 source_file="02_experiments/builds/validation_gates.json", ddof=None,
                                                 wilson95=gates["V2"]["wilson95"], pass_=G2)
    metrics["dv3_G3_cells_with_event"] = dict(value=g3n, formula="cells with >= 1 bug-level event <= 1800 s, >= 2 of 3",
                                              numerator=g3n, denominator=len(cells),
                                              source_file="03_derived/pilot_r6/minipilot_events.csv", ddof=None, pass_=G3)
    metrics["dv3_minipilot_go"] = dict(value="GO" if (G1 and G2 and G3) else "NO-GO", formula="G1 AND G2 AND G3",
                                       numerator=None, denominator=None, source_file="03_derived/pilot_r6/metrics.json",
                                       ddof=None, G1=G1, G2=G2, G3=G3)
    metrics["dv3_minipilot_wall_clock_h"] = dict(value=round((hi - lo) / 3600, 3),
                                                 formula="(last run end - first run start) / 3600 s (cells run one after another)",
                                                 numerator=None, denominator=3600, source_file="raw/MINIPILOT_R6_*/**/cmd.json", ddof=None)
    with open(os.path.join(out_dir, "minipilot_events.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    json.dump(metrics, open(os.path.join(out_dir, "metrics.json"), "w", encoding="utf-8", newline="\n"), indent=1)
    for c in cells:
        print(c)
    for k, v in metrics.items():
        print(k, v["value"])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
