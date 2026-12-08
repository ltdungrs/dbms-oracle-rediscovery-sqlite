# -*- coding: utf-8 -*-
"""F41 DV4 item 3 (M10) throughput proxy.

Source of the progress line (SQLancer a513c87781ed879e5aae6bc78f8b6c6056bd7a99, src/sqlancer/Main.java
startProgressMonitor, lines 848-878): scheduleAtFixedRate(initial delay 5 s, period 5 s) prints
  "[yyyy/MM/dd HH:mm:ss] Executed <cumulative nrQueries> queries (<int> queries/s; <x.xx>/s dbs, successful statements:
   <nn>%). Threads shut down: <n>."
The timestamp is JVM local time (SimpleDateFormat default zone), 1 s resolution; the counter is cumulative.
It is converted by event_time.recorded_epoch (fixed recording offset UTC+07:00 of the measuring host; a live run on a
host in another zone must set event_time.RECORDING_UTC_OFFSET_HOURS first).

throughput_windows(stdout_path, run_start_epoch) -> list of queries/s per complete 60 s window from run start.
  The cumulative counter is linearly interpolated at each window boundary from the (time, count) points, with (0, 0)
  at run start; a window is complete iff its end <= the last progress line time.
flag(windows) -> True / False / "too_short" (< 10 complete windows). Flagged iff >= 5 consecutive windows have
  throughput < 0.5 x median(windows 1-5).
"""
import os
import re
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from event_time import recorded_epoch  # noqa: E402

LINE = re.compile(r"^\[(\d{4}/\d\d/\d\d \d\d:\d\d:\d\d)\] Executed (\d+) queries")
WINDOW_S = 60.0
MIN_WINDOWS = 10
RUN_LEN = 5
FRACTION = 0.5


def local_epoch(ts):
    """Name kept from v1.0. Since v1.1: event_time.recorded_epoch = the SQLancer wall-clock stamp read at the fixed
    recording offset UTC+07:00, independent of the zone of the machine that runs the analysis."""
    return recorded_epoch(ts)


def progress_points(stdout_path, run_start_epoch):
    pts = []
    with open(stdout_path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            m = LINE.match(line.strip())
            if m:
                pts.append((local_epoch(m.group(1)) - run_start_epoch, int(m.group(2))))
    pts.sort()
    return pts


def _count_at(pts, t):
    prev = (0.0, 0)
    for p in pts:
        if p[0] >= t:
            if p[0] == prev[0]:
                return p[1]
            return prev[1] + (p[1] - prev[1]) * (t - prev[0]) / (p[0] - prev[0])
        prev = p
    return prev[1]


def throughput_windows(stdout_path, run_start_epoch):
    pts = [p for p in progress_points(stdout_path, run_start_epoch) if p[0] > 0]
    if not pts:
        return []
    n = int(pts[-1][0] // WINDOW_S)
    out = []
    for w in range(n):
        a, b = w * WINDOW_S, (w + 1) * WINDOW_S
        out.append((_count_at(pts, b) - _count_at(pts, a)) / WINDOW_S)
    return out


def flag(windows):
    if len(windows) < MIN_WINDOWS:
        return "too_short"
    thr = FRACTION * statistics.median(windows[:5])
    run = 0
    for v in windows:
        run = run + 1 if v < thr else 0
        if run >= RUN_LEN:
            return True
    return False


def summary(stdout_path, run_start_epoch):
    pts = progress_points(stdout_path, run_start_epoch)
    w = throughput_windows(stdout_path, run_start_epoch)
    f = flag(w)
    return dict(window_s=WINDOW_S, n_progress_lines=len(pts),
                first_line_offset_s=round(pts[0][0], 1) if pts else None,
                last_line_offset_s=round(pts[-1][0], 1) if pts else None,
                n_windows=len(w), windows_qps=[round(x, 2) for x in w],
                median_windows_1_5=round(statistics.median(w[:5]), 2) if len(w) >= 5 else None,
                flag=f, rule="flag iff >= 5 consecutive windows < 0.5 x median(windows 1-5); < 10 windows -> too_short",
                source="SQLancer a513c877 src/sqlancer/Main.java:848-878 (5 s period, cumulative counter)")
