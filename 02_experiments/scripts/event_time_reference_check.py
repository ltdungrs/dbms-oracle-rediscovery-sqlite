# -*- coding: utf-8 -*-
"""F41 check of the time reference used by event_time.recorded_epoch (release v1.1). Reads raw run folders only.

For every run folder raw/<campaign>/<dbms-version>/<oracle>/seed_*/ of the campaigns FULL_DV4_*, PILOT_* and
MINIPILOT_* (folders set aside under _quarantine* / _aborted* are not opened):
  A. cmd.json start_wall / end_wall carry an explicit UTC offset of 0 and equal start_wall_epoch / end_wall_epoch
     within 0.1 s (the harness reads the clock twice, once for each field; the stamps compared in B have 1 s resolution).
  B. every SQLancer stamp of the run (progress lines of stdout.log, "-- Time:" header of every bug log) is read as
     wall clock at UTC+h for h = -12 .. +14; the run is CONSISTENT with h iff every stamp falls inside
     [start_wall_epoch - 1 s, end_wall_epoch + 1 s] (stamps have 1 s resolution).
  C. delay of the first progress line after the run start at the recording offset (SQLancer prints it 5 s after
     its monitor starts).
Exit code 0 iff A holds for every run and RECORDING_UTC_OFFSET_HOURS is the only h consistent with every run that
has at least one stamp.
usage: python -I event_time_reference_check.py
"""
import calendar
import datetime as dt
import glob
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(os.path.dirname(HERE), "raw")
sys.path.insert(0, HERE)
import event_time  # noqa: E402
from run_campaign import bug_files  # noqa: E402
from sqlancer_matcher import parse_log  # noqa: E402
from throughput_proxy import LINE  # noqa: E402

OFFSETS = range(-12, 15)


def as_utc_fields(stamp):
    return calendar.timegm(time.strptime(stamp, event_time.STAMP_FORMAT))


def main():
    runs = []
    for pat in ("FULL_DV4_*", "PILOT_*", "MINIPILOT_*"):
        runs += sorted(glob.glob(os.path.join(RAW, pat, "*", "*", "seed_*", "cmd.json")))
    bad_a, per_h, delays, n_prog, n_bug, no_stamp, examples = [], {h: 0 for h in OFFSETS}, [], 0, 0, 0, []
    camp, n_iso, max_gap = {}, 0, 0.0
    for cj in runs:
        rd = os.path.dirname(cj)
        c = json.load(open(cj, encoding="utf-8"))
        st, en = c["start_wall_epoch"], c["end_wall_epoch"]
        for iso, ep in ((c["start_wall"], st), (c["end_wall"], en)):
            d = dt.datetime.fromisoformat(iso)
            n_iso += 1
            max_gap = max(max_gap, abs(d.timestamp() - ep))
            if d.utcoffset() != dt.timedelta(0) or abs(d.timestamp() - ep) > 0.1:
                bad_a.append((rd, iso, ep))
        prog = []
        sp = os.path.join(rd, "stdout.log")
        if os.path.exists(sp):
            with open(sp, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    m = LINE.match(line.strip())
                    if m:
                        prog.append(as_utc_fields(m.group(1)))
        bug = [as_utc_fields(t) for t in (parse_log(f)[1]["time"] for f in bug_files(os.path.join(rd, "logs"))) if t]
        n_prog += len(prog)
        n_bug += len(bug)
        stamps = prog + bug
        k = os.path.relpath(rd, RAW).split(os.sep)[0].split("_")[0]
        camp.setdefault(k, [0, 0])[0] += 1
        if not stamps:
            no_stamp += 1
            continue
        camp[k][1] += 1
        for h in OFFSETS:
            if all(st - 1 <= s - h * 3600 <= en + 1 for s in stamps):
                per_h[h] += 1
        if prog:
            delays.append(min(prog) - event_time.RECORDING_UTC_OFFSET_HOURS * 3600 - st)
            if len(examples) < 3:
                first = next(m.group(1) for m in map(LINE.match, map(str.strip, open(sp, encoding="utf-8",
                             errors="replace"))) if m)
                examples.append((os.path.relpath(rd, RAW).replace(os.sep, "/"), c["start_wall"], first))
    with_stamp = len(runs) - no_stamp
    print("run folders read:", len(runs), "| per campaign prefix (folders, with >= 1 stamp):",
          {k: tuple(v) for k, v in sorted(camp.items())})
    print("A. cmd.json start_wall / end_wall stamps:", n_iso, "| without the offset +00:00 or more than 0.1 s from the "
          "epoch field:", len(bad_a), "| largest difference ISO stamp vs epoch field (s): %.6f" % max_gap)
    print("SQLancer stamps read: progress lines", n_prog, "| bug-log Time headers", n_bug,
          "| run folders without any stamp:", no_stamp)
    print("B. run folders (of %d with >= 1 stamp) whose stamps all fall inside the run when read at UTC+h:" % with_stamp)
    for h in OFFSETS:
        if per_h[h]:
            print("     h = %+d : %d" % (h, per_h[h]))
    print("   offsets h with 0 consistent run folders:", [h for h in OFFSETS if per_h[h] == 0])
    if delays:
        delays.sort()
        print("C. first progress line minus run start at UTC+%d (s): n %d min %.1f median %.1f max %.1f" % (
            event_time.RECORDING_UTC_OFFSET_HOURS, len(delays), delays[0], delays[len(delays) // 2], delays[-1]))
    for e in examples:
        print("   example %s | cmd.json start_wall %s | first progress stamp [%s]" % e)
    only = [h for h in OFFSETS if per_h[h] == with_stamp]
    ok = not bad_a and only == [event_time.RECORDING_UTC_OFFSET_HOURS]
    print("offsets consistent with every run folder:", only, "| RECORDING_UTC_OFFSET_HOURS =",
          event_time.RECORDING_UTC_OFFSET_HOURS)
    print("EVENT_TIME_REFERENCE", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
