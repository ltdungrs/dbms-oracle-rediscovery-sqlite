# -*- coding: utf-8 -*-
"""F41 DV4 RAM-guard death root-cause evidence (read-only; 2026-12-04).
Reads raw/FULL_DV4_driver.log, raw/FULL_DV4_heartbeat.log, raw/FULL_DV4_quarantine.log and the cmd.json of every
FULL_DV4 run folder (incl. _quarantine_*), prints:
  1. -Xmx actually passed to every campaign JVM (cmd.json argv);
  2. per driver episode: free RAM with 0 campaign JVMs (baseline), min free RAM, samples under 6/5/4 GB, and the
     implied per-JVM footprint (baseline - free) / n for rows with 4 JVMs whose youngest run is >= 15 min old;
  3. for every guard ABORT: the aborted runs and whether they were the first runs START-ed after the previous
     (re)start (queue-position artefact) or not.
usage (topic folder): tools/venv/Scripts/python.exe -I 02_experiments/scripts/memory_root_cause.py"""
import collections
import datetime as dt
import glob
import json
import os
import re
import statistics as S

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(os.path.dirname(HERE), "raw")


def ts(s):
    return dt.datetime.fromisoformat(s).timestamp()


def main():
    xmx = collections.Counter()
    for p in glob.glob(os.path.join(RAW, "**", "cmd.json"), recursive=True):
        if "FULL_DV4" not in p:
            continue
        argv = json.load(open(p, encoding="utf-8"))["argv"]
        xmx[next((a for a in argv if a.startswith("-Xmx")), "NONE")] += 1
    print(f"1. campaign JVM -Xmx in cmd.json argv: {dict(xmx)}")

    starts, episodes, aborts = {}, [], []
    cur_ep = None
    for ln in open(os.path.join(RAW, "FULL_DV4_driver.log"), encoding="utf-8"):
        m = re.match(r"(\S+) start pid (\d+)", ln)
        if m:
            cur_ep = dict(pid=int(m.group(2)), t=ts(m.group(1)), first_starts=[])
            episodes.append(cur_ep)
            continue
        m = re.match(r"(\S+) START (.+)$", ln)
        if m:
            starts[m.group(2).strip()] = ts(m.group(1))
            if cur_ep is not None and len(cur_ep["first_starts"]) < 4:
                cur_ep["first_starts"].append(m.group(2).strip())
            continue
        m = re.match(r"(\S+) ABORT: (.+?) -> killing", ln)
        if m:
            aborts.append(dict(t=m.group(1), why=m.group(2), runs=[], ep=cur_ep))
            continue
        m = re.match(r"(\S+) ABORTED (.+?) \(no DONE", ln)
        if m and aborts:
            aborts[-1]["runs"].append(m.group(2).strip())

    hb = [json.loads(x) for x in open(os.path.join(RAW, "FULL_DV4_heartbeat.log"), encoding="utf-8") if x.strip()]
    by_pid = collections.defaultdict(list)
    for r in hb:
        by_pid[r["pid"]].append(r)
    print("2. per driver episode (heartbeat every 60 s):")
    foot_all = []
    for pid, rows in by_pid.items():
        base = [r["free_ram_gb"] for r in rows if r["n_current"] == 0]
        b = max(base) if base else None
        frees = [r["free_ram_gb"] for r in rows]
        foot = []
        for r in rows:
            if r["n_current"] != 4 or b is None:
                continue
            t = ts(r["utc"])
            ages = [t - starts[c] for c in r["current_runs"] if c in starts]
            if len(ages) == 4 and min(ages) >= 900:
                foot.append((b - r["free_ram_gb"]) / 4)
        foot_all += foot
        fs = (f"median {S.median(foot):.2f} max {max(foot):.2f} n {len(foot)}" if foot else "n 0")
        print(f"   pid {pid}: rows {len(rows)} {rows[0]['utc'][:16]}..{rows[-1]['utc'][:16]} baseline_free_0jvm "
              f"{b} min_free {min(frees):.2f} under6 {sum(f < 6 for f in frees)} under5 {sum(f < 5 for f in frees)} "
              f"under4 {sum(f < 4 for f in frees)}; implied per-JVM GB (4 JVMs, youngest >= 15 min): {fs}")
    if foot_all:
        q = sorted(foot_all)
        print(f"   ALL episodes implied per-JVM GB: n {len(q)} median {S.median(q):.2f} p90 "
              f"{q[int(0.9 * (len(q) - 1))]:.2f} max {q[-1]:.2f}")
    print("3. guard aborts:")
    for a in aborts:
        first = a["ep"]["first_starts"] if a["ep"] else []
        in_first = sum(r in first for r in a["runs"])
        print(f"   {a['t'][:19]} {a['why']}; aborted {len(a['runs'])}, of which {in_first} were among the first 4 START "
              f"of that driver episode (pid {a['ep']['pid'] if a['ep'] else '?'}); runs {a['runs']}")
    q = collections.Counter()
    for ln in open(os.path.join(RAW, "FULL_DV4_quarantine.log"), encoding="utf-8"):
        m = re.search(r"(FULL_DV4_[^\\/ ]+)[\\/][^ ]*?(seed_\d+(?:_rerun1)?) ->", ln)
        if m:
            q[(m.group(1), m.group(2))] += 1
    print(f"4. quarantine.log entries {sum(q.values())}, distinct runs {len(q)}, max per run {max(q.values())}; "
          f"runs with >= 2: {sorted((k[0][9:] + ' ' + k[1], v) for k, v in q.items() if v >= 2)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
