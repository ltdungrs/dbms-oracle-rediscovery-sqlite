# -*- coding: utf-8 -*-
"""Tests of event_time.py and of the zone independence of the analysis scripts (release v1.1).
usage: python -I test_event_time.py          (prints one line per test; exit code 0 iff all pass)

T1  recorded_epoch on a stamp of the study against the UTC epoch stored by the harness for the same run.
T2  recorded_epoch == an explicitly zone-aware datetime computation, for the default and for other offsets.
T3  pilot_analyze.local_epoch and throughput_proxy.local_epoch (names kept from v1.0) return recorded_epoch.
T4  child processes under TZ = UTC0, ICT-7, EST5, NZT-12, HST10 (three-letter zone names: the Windows C runtime
    accepts no other form): each child reports the offset Python sees (must
    differ between the children, i.e. TZ took effect) and recorded_epoch of the same stamp (must be identical), and
    the v1.0 expression datetime.strptime(...).astimezone().timestamp() (must differ: the defect is visible).
T5  static scan (ast) of the analysis scripts: no call that reads the local zone or interprets a naive datetime:
    time.localtime / mktime / ctime / asctime / tzset, datetime.today, .now() without a tz argument,
    .fromtimestamp() without a tz argument, .astimezone() without an argument, .timestamp(), datetime.strptime.
"""
import ast
import datetime as dt
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import event_time  # noqa: E402

STAMP = "2026/12/06 05:13:03"   # first progress line of FULL_DV4_sqlb-0309_TLP-AGGREGATE seed_1025870353
START_WALL = "2026-12-05T22:12:57.106808+00:00"   # cmd.json start_wall of the same run (UTC)
ANALYSIS = ["event_time.py", "pilot_analyze.py", "throughput_proxy.py", "full_dv4_analyze.py", "compute_metrics.py",
            "build_tables.py", "generate_figures.py", "dv3_minipilot_analyze.py", "survival.py", "sqlancer_matcher.py",
            "run_campaign.py", "full_dv4_diff_metrics.py", "full_dv4_diff_metrics_r3.py",
            "event_time_reference_check.py", os.path.join("..", "..", "05_build", "derive_ids.py")]
FORBIDDEN_ALWAYS = {"localtime", "mktime", "ctime", "asctime", "tzset", "today", "timestamp", "utcnow",
                    "utcfromtimestamp"}
ALLOWED = {("event_time_reference_check.py", "timestamp")}   # on datetime.fromisoformat() of a "+00:00" stamp, asserted
CHILD = ("import sys, time, datetime as dt; sys.path.insert(0, sys.argv[1]); import event_time; s = sys.argv[2]; "
         "print(-time.timezone / 3600, repr(event_time.recorded_epoch(s)), "
         "repr(dt.datetime.strptime(s, '%Y/%m/%d %H:%M:%S').astimezone().timestamp()))")
results = []


def check(name, ok, detail):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + " | " + detail)


def scan(path):
    hits = []
    tree = ast.parse(open(path, encoding="utf-8").read())
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        a, nargs = node.func.attr, len(node.args) + len(node.keywords)
        owner = ast.unparse(node.func.value)
        bad = (a in FORBIDDEN_ALWAYS or (a == "now" and nargs == 0) or (a == "astimezone" and nargs == 0)
               or (a == "fromtimestamp" and nargs < 2) or (a == "strptime" and "datetime" in owner))
        if bad and (os.path.basename(path), a) not in ALLOWED:
            hits.append(f"{os.path.basename(path)}:{node.lineno} {ast.unparse(node)[:80]}")
    return hits


def main():
    e = event_time.recorded_epoch(STAMP)
    st = dt.datetime.fromisoformat(START_WALL)
    assert st.utcoffset() == dt.timedelta(0)
    check("T1 stamp of the study vs harness UTC epoch", e == 1796508783.0 and 0 < e - st.timestamp() < 10,
          f"recorded_epoch({STAMP!r}) = {e!r}; minus cmd.json start_wall = {e - st.timestamp():.6f} s")
    ok, det = True, []
    for h in (7, 0, -5, 5.5, 14, -12):
        aware = dt.datetime(2026, 12, 6, 5, 13, 3, tzinfo=dt.timezone(dt.timedelta(hours=h))).timestamp()
        got = event_time.recorded_epoch(STAMP, h) if h != 7 else event_time.recorded_epoch(STAMP)
        ok = ok and got == aware
        det.append(f"{h:+}: {got!r}")
    check("T2 equals zone-aware datetime arithmetic", ok, "; ".join(det))
    import pilot_analyze
    import throughput_proxy
    check("T3 v1.0 helper names delegate to recorded_epoch",
          pilot_analyze.local_epoch(STAMP) == e and throughput_proxy.local_epoch(STAMP) == e,
          f"pilot_analyze.local_epoch = {pilot_analyze.local_epoch(STAMP)!r}; throughput_proxy.local_epoch = "
          f"{throughput_proxy.local_epoch(STAMP)!r}")
    rows = {}
    for tz in ("UTC0", "ICT-7", "EST5", "NZT-12", "HST10"):
        r = subprocess.run([sys.executable, "-I", "-c", CHILD, HERE, STAMP], env=dict(os.environ, TZ=tz),
                           capture_output=True, text=True)
        rows[tz] = r.stdout.split()
    offs = {v[0] for v in rows.values()}
    new = {v[1] for v in rows.values()}
    v10 = {v[2] for v in rows.values()}
    check("T4 children under 5 TZ values", len(offs) == 5 and new == {repr(e)} and len(v10) == 5,
          "; ".join(f"TZ={k}: offset seen {v[0]} h, recorded_epoch {v[1]}, v1.0 expression {v[2]}"
                    for k, v in rows.items()))
    hits, n = [], 0
    for f in ANALYSIS:
        p = os.path.join(HERE, f)
        if os.path.exists(p):
            n += 1
            hits += scan(p)
    check("T5 static scan for local-zone calls", not hits and n >= len(ANALYSIS) - 1,
          f"{n} scripts scanned; hits {hits}")
    print("TEST_EVENT_TIME", "PASS" if all(results) else "FAIL", f"({sum(results)}/{len(results)})")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
