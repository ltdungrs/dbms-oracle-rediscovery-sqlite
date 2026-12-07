# -*- coding: utf-8 -*-
"""F41 DV3 item 1.3 batch: build B(F_u), B(P_u) for the 20 fix check-ins and the 3 release check-ins, one WSL build at
a time (dv3_build_one.sh). P_u = 'P' line of F_u's manifest, cross-checked against the Context-graph parent of the
sqlite.org /info page (builds/checkins.csv). Appends one JSON line per build to builds/build_results.jsonl and stops
before any fetch that would push the DV3 running download total over the approved 263.6 MB cap.

usage: python -I dv3_build_all.py [--start-bytes N]
"""
import argparse, csv, json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.dirname(HERE)
ROOT = os.path.dirname(EXP)
B = os.path.join(EXP, "builds")
CAP = 263_600_000
WSL_SCRIPT = "/mnt<F41_ROOT>/02_experiments/scripts/dv3_build_one.sh"


def done_map(path):
    m = {}
    if os.path.exists(path):
        for ln in open(path, encoding="utf-8"):
            d = json.loads(ln)
            if d.get("status") == "ok":
                m[(d["checkin"], d["tag"])] = d
    return m


def build(h, tag, role, unit, total, res_path):
    tar = os.path.join(ROOT, "tools", "dl", "dv3", "tar", h[:16] + ".tar.gz")
    if not os.path.exists(tar) and total + 4_800_000 > CAP:
        raise SystemExit(f"STOP: next tarball would exceed the cap (running total {total} B)")
    t0 = time.time()
    p = subprocess.run(["wsl", "-d", "Ubuntu-24.04", "--", "bash", WSL_SCRIPT, h, tag, "ex1"],
                       capture_output=True, text=True, env=dict(os.environ, MSYS_NO_PATHCONV="1"))
    line = [ln for ln in p.stdout.splitlines() if ln.startswith("RESULT ")]
    d = json.loads(line[-1][7:]) if (p.returncode == 0 and line) else dict(checkin=h, tag=tag, status="fail",
                                                                            rc=p.returncode, tail=(p.stdout + p.stderr)[-800:])
    d.setdefault("status", "ok")
    d.update(role=role, unit=unit, wall_s_windows=round(time.time() - t0, 1))
    with open(res_path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(d) + "\n")
    print(json.dumps({k: d.get(k) for k in ("unit", "role", "checkin", "tag", "status", "total_s", "tar_bytes",
                                             "fetched_now")}), flush=True)
    if d["status"] != "ok":
        raise SystemExit(f"STOP: build failed {h} {tag}")
    if d.get("fetched_now") == "1":
        total += int(d["tar_bytes"])
    return d, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start-bytes", type=int, required=True)
    a = ap.parse_args()
    res = os.path.join(B, "build_results.jsonl")
    rows = list(csv.DictReader(open(os.path.join(B, "checkins.csv"), encoding="utf-8")))
    total = a.start_bytes
    prev = done_map(res)
    for r in rows:
        tag = r["bracket_jar"]
        if r["kind"] == "release":
            if (r["checkin"], tag) not in prev:
                _, total = build(r["checkin"], tag, "release", r["id"], total, res)
            continue
        if (r["checkin"], tag) in prev:
            df = prev[(r["checkin"], tag)]
        else:
            df, total = build(r["checkin"], tag, "fix", r["id"], total, res)
            prev[(r["checkin"], tag)] = df
        par = df["manifest_parent"]
        if r["parent_short"] and not par.startswith(r["parent_short"]):
            raise SystemExit(f"STOP: parent mismatch {r['id']} manifest {par} info-graph {r['parent_short']}")
        if (par, tag) not in prev:
            dp, total = build(par, tag, "parent", r["id"], total, res)
            prev[(par, tag)] = dp
    print("running_total_bytes", total)


if __name__ == "__main__":
    sys.exit(main())
