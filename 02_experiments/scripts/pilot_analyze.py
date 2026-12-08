# -*- coding: utf-8 -*-
"""F41 pilot step-2 analysis (DEVIATIONS.md DV1 items 4-5).

Sub-commands
  judge <raw_run_dir>   run the matcher on every bug log of the cell that the harness did not judge (no .match.json);
                        writes <log>.match_posthoc.json + verdict (same matcher, same jars, from plan.json).
  analyze <out_dir> <raw_run_dir>...
                        per run: event time = earliest MATCHED bug log "-- Time:" minus cmd.json start (SQLancer wall
                        clock of the measuring host, read at the fixed offset UTC+07:00 by event_time.py;
                        1 s resolution, clamped at 0); censored at tau if none or > tau. Writes pilot_events.csv,
                        metrics.json (value/formula/numerator/denominator/source_file/ddof), stdout to the caller.
"""
import csv
import glob
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import survival  # noqa: E402
from event_time import recorded_epoch  # noqa: E402
from run_campaign import bug_files  # noqa: E402
from sqlancer_matcher import parse_log  # noqa: E402

TAU = 1800.0


def runs_of(raw_run):
    return sorted(os.path.dirname(p) for p in glob.glob(os.path.join(raw_run, "*", "*", "seed_*", "cmd.json")))


def verdict_of(log):
    for suf in (".match.json", ".match_posthoc.json"):
        if os.path.exists(log + suf):
            d = json.load(open(log + suf, encoding="utf-8"))
            return d.get("verdict"), suf
    return None, None


def judge(raw_run):
    plan = json.load(open(os.path.join(raw_run, "plan.json"), encoding="utf-8"))
    cmd = plan["config"]["matcher_cmd"]
    n = 0
    for rd in runs_of(raw_run):
        for f in bug_files(os.path.join(rd, "logs")):
            v, _ = verdict_of(f)
            if v is not None:
                continue
            r = subprocess.run(cmd + [f, "sqlite3", "posthoc"], capture_output=True, text=True, timeout=600)
            os.replace(f + ".match.json", f + ".match_posthoc.json")
            n += 1
            print(f"posthoc {os.path.relpath(f, raw_run)} -> {r.stdout.strip()}")
    print(f"judged post hoc: {n}")


def local_epoch(ts):
    """Name kept from v1.0. Since v1.1: event_time.recorded_epoch = the SQLancer wall-clock stamp read at the fixed
    recording offset UTC+07:00, independent of the zone of the machine that runs the analysis."""
    return recorded_epoch(ts)


def analyze(out_dir, raws):
    os.makedirs(out_dir, exist_ok=True)
    rows, metrics, cells = [], {}, []
    wall_lo, wall_hi = None, None
    for raw in raws:
        plan = json.load(open(os.path.join(raw, "plan.json"), encoding="utf-8"))
        pc = plan["pilot_cell"]
        cell = f"c{pc['k']}_{pc['bug_id']}_{pc['oracle']}"
        times, events = [], []
        for rd in runs_of(raw):
            c = json.load(open(os.path.join(rd, "cmd.json"), encoding="utf-8"))
            start = c["start_wall_epoch"]
            wall_lo = start if wall_lo is None else min(wall_lo, start)
            wall_hi = c["end_wall_epoch"] if wall_hi is None else max(wall_hi, c["end_wall_epoch"])
            counts, matched_t = {}, []
            for f in bug_files(os.path.join(rd, "logs")):
                v, _ = verdict_of(f)
                counts[v or "UNJUDGED"] = counts.get(v or "UNJUDGED", 0) + 1
                if v == "MATCHED":
                    _, info = parse_log(f)
                    matched_t.append(max(0.0, local_epoch(info["time"]) - start))
            t_ev = min(matched_t) if matched_t else None
            ev = int(t_ev is not None and t_ev <= TAU)
            t = t_ev if ev else TAU
            times.append(t)
            events.append(ev)
            rows.append(dict(cell=cell, seed=c["cell"]["seed"], time_s=round(t, 1), event=ev,
                             stop_reason=c["stop_reason"], exit_code=c["exit_code"],
                             run_wall_s=round(c["end_wall_epoch"] - start, 1),
                             suspend_suspected=c["suspend_suspected"], n_bug_logs=sum(counts.values()),
                             verdicts=json.dumps(counts, sort_keys=True),
                             source=os.path.relpath(rd, os.path.join(HERE, "..")).replace(os.sep, "/")))
        n_ev = sum(events)
        rm = survival.rmst(times, events, TAU)
        src = os.path.relpath(raw, os.path.join(HERE, "..")).replace(os.sep, "/")
        metrics[f"pilot_{cell}_runs_with_event"] = dict(value=n_ev, formula="count(event=1)", numerator=n_ev,
                                                        denominator=len(events), source_file=src, ddof=None)
        metrics[f"pilot_{cell}_rmst_s"] = dict(value=round(rm["rmst"], 1), formula="RMST(KM, tau=1800 s)",
                                               numerator=None, denominator=None, source_file=src, ddof=None,
                                               se=round(rm["se"], 1))
        cells.append(dict(cell=cell, n=len(events), events=n_ev, has_rediscovery=n_ev >= 1))
    n_hit = sum(c["has_rediscovery"] for c in cells)
    share = n_hit / len(cells)
    metrics["pilot_cells_with_rediscovery_share"] = dict(
        value=round(share, 4), formula="cells with >=1 run event<=1800 s / cells", numerator=n_hit,
        denominator=len(cells), source_file="03_derived/pilot/pilot_events.csv", ddof=None)
    metrics["pilot_step1_sqlite_bug_versions"] = dict(
        value=19, formula="distinct CONFIRMED non-PQS SQLite tests (DV1 item 2)", numerator=19, denominator=None,
        source_file="02_experiments/pilot/pilot_select_cells_stdout_2026-12-02.txt", ddof=None)
    go1, go2 = 19 >= 6, share >= 0.5
    metrics["pilot_go"] = dict(value="GO" if (go1 and go2) else "NO-GO",
                               formula="(step1 SQLite bug-versions >= 6) AND (share >= 0.50)", numerator=None,
                               denominator=None, source_file="03_derived/pilot/metrics.json", ddof=None,
                               clause1=go1, clause2=go2)
    metrics["pilot_wall_clock_h"] = dict(value=round((wall_hi - wall_lo) / 3600, 3),
                                         formula="(last run end - first run start) / 3600 s", numerator=None,
                                         denominator=3600, source_file="raw/*/seed_*/cmd.json", ddof=None)
    with open(os.path.join(out_dir, "pilot_events.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    json.dump(metrics, open(os.path.join(out_dir, "metrics.json"), "w", encoding="utf-8"), indent=1)
    for c in cells:
        print(c)
    for k, v in metrics.items():
        print(k, v["value"])


if __name__ == "__main__":
    if sys.argv[1] == "judge":
        judge(sys.argv[2])
    else:
        analyze(sys.argv[2], sys.argv[3:])
