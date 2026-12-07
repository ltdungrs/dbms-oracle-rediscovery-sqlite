# -*- coding: utf-8 -*-
"""F41 DV4 ETA ESTIMATE (not a measurement): scans every raw/FULL_DV4_* cell's DONE files (base + rerun1), takes the
observed base-run flag rate (Wilson 95%) and run wall times, counts remaining base runs and pending rerun1s (flagged
base runs without a DONE rerun1), 1 s between runs, start = now (UTC). Prints the estimate for 4, 3 and 2 effective
parallel slots (2026-12-04: RAM admission control may run fewer than 4 JVMs when the desktop uses a lot of RAM).
2026-12-04 fix: RAW is resolved from this file (the old relative path found 0 DONE files when run from another cwd
and crashed with ZeroDivisionError at p = k / n); n = 0 now prints "no DONE yet" instead of crashing.
usage: tools/venv/Scripts/python.exe -I 02_experiments/scripts/full_study_eta.py"""
import datetime as dt
import glob
import json
import math
import os
import statistics as S
import sys

RAW = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "raw")


def main():
    dn = {}
    for p in glob.glob(os.path.join(RAW, "FULL_DV4_*", "*", "*", "seed_*", "DONE")):
        with open(p, encoding="utf-8") as fh:
            dn[p] = json.load(fh)
    base = {p: d for p, d in dn.items() if not d["run_suffix"]}
    rer_done = {os.path.dirname(p)[:-len("_rerun1")] for p, d in dn.items() if d["run_suffix"]}
    k, n = sum(d["flag"] is True for d in base.values()), len(base)
    start = dt.datetime.now(dt.timezone.utc).replace(second=0, microsecond=0)
    if n == 0:
        print(f"now_utc={start.isoformat(timespec='minutes')} no DONE base run found under {RAW}; no estimate")
        return 1
    w = [d["run_wall_s"] for d in dn.values()]
    p = k / n
    z = 1.959964
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    lo, hi = c - h, c + h
    pend_base = 540 - n
    pend_rerun = sum(1 for q, d in base.items() if d["rerun_reason"] and os.path.dirname(q) not in rer_done)
    gap = 1.0
    print(f"now_utc={start.isoformat(timespec='minutes')} base_done={n} rerun1_done={len(dn) - n} "
          f"pending_base={pend_base} pending_rerun1={pend_rerun}")
    print(f"base flag k={k}/{n} rate={p:.3f} Wilson95=[{lo:.3f},{hi:.3f}]")
    print(f"run_wall_s (all DONE) mean={S.mean(w):.1f} min={min(w):.1f} max={max(w):.1f} "
          f"stop_reasons={sorted(set(d['stop_reason'] for d in dn.values()))}")
    for par in (4, 3, 2):
        for name, r, ww in [("optimistic", lo, min(w)), ("central", p, S.mean(w)), ("pessimistic", hi, max(w))]:
            slots = pend_base + pend_rerun + pend_base * r
            hrs = slots * (ww + gap) / par / 3600
            print(f"parallel={par} {name:11s} rate={r:.3f} wall={ww:.1f}s slots={slots:.1f} hours={hrs:.1f} "
                  f"finish_utc={(start + dt.timedelta(hours=hrs)).isoformat(timespec='minutes')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
