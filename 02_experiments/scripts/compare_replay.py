# -*- coding: utf-8 -*-
"""Compare per-statement replay outcomes across historical jars (ground-truth validation, NOT campaign data).
A bug-version is kept as a candidate only if its test produces a DIFFERENT outcome signature on the buggy-candidate jar than
on the fixed-candidate jar (the direction - which side is wrong - is not checked automatically).
usage: python -I compare_replay.py GT_DIR"""
import collections, csv, json, os, sys

gt = sys.argv[1]
out_dir = os.path.join(gt, "replay", "out")
SQ = ["3.27.2.1", "3.28.0", "3.30.1", "3.31.1", "3.32.3.2", "3.34.0"]
DK = ["0.1.8", "0.1.9", "0.2.0", "0.2.1", "0.2.2", "0.2.3"]
def load(jar):
    sig = collections.defaultdict(list); hdr = None
    for line in open(os.path.join(out_dir, jar + ".jsonl"), encoding="utf-8"):
        if not line.startswith("{"):
            continue  # the low-priority wrapper appends one "[lowprio] rc=.. wall_s=.." line
        o = json.loads(line)
        if "engine_version" in o:
            hdr = o; continue
        k = o["out"]["kind"]
        sig[o["id"]].append((o["stmt"], k, o["out"].get("rows", o["out"].get("msg", "")) if k != "ok" else ""))
    return hdr, {k: tuple(v) for k, v in sig.items()}
data = {}
for v in SQ:
    data[("SQLite", v)] = load("sqlite-jdbc-" + v)
for v in DK:
    data[("DuckDB", v)] = load("duckdb_jdbc-" + v)
for k, (h, s) in data.items():
    print(f"{k[0]} jar {k[1]}: engine {h['engine_version']}, bugs replayed {len(s)}")
norm = lambda v: "3.32.3.2" if v.startswith("3.32.3") else v
rows = []
for m in csv.DictReader(open(os.path.join(gt, "version_map.csv"), encoding="utf-8")):
    db, vers = m["dbms"], (SQ if m["dbms"] == "SQLite" else DK)
    sigs = {v: data[(db, v)][1].get(m["id"]) for v in vers}
    distinct = len(set(sigs.values()))
    newest = sigs[vers[-1]]
    differs_from_newest = [v for v in vers if sigs[v] != newest]
    b, f = norm(m["buggy_jar_candidate"]), norm(m["fixed_jar_candidate"])
    if m["mapping_status"] != "CANDIDATE_PAIR_UNVERIFIED":
        verdict = "NOT_TESTABLE_" + m["mapping_status"].split(" ")[0]
    elif b not in sigs or f not in sigs:
        verdict = "JAR_NOT_DOWNLOADED"
    elif sigs[b] != sigs[f]:
        verdict = "REPLAY_DIFFERENTIAL"
    else:
        verdict = "NO_DIFFERENTIAL"
    errs_buggy = sum(1 for s in (sigs.get(b) or ()) if s[1] == "error")
    rows.append(dict(id=m["id"], dbms=db, oracle=m["oracle"], buggy_jar=b, fixed_jar=f, verdict=verdict,
                     distinct_signatures_over_6_jars=distinct, jars_differing_from_newest=" ".join(differs_from_newest),
                     errors_on_buggy_jar=errs_buggy))
os.makedirs(os.path.join(gt, "replay"), exist_ok=True)
w = csv.DictWriter(open(os.path.join(gt, "replay", "replay_results.csv"), "w", newline="", encoding="utf-8"),
                   fieldnames=list(rows[0]), lineterminator="\n")
w.writeheader(); w.writerows(rows)
print("verdicts:")
for k, n in sorted(collections.Counter((r["dbms"], r["verdict"]) for r in rows).items()):
    print(f"  {k[0]:7s} {k[1]:55s} {n}")
dif = [r for r in rows if r["verdict"] == "REPLAY_DIFFERENTIAL"]
print("REPLAY_DIFFERENTIAL by oracle:", dict(collections.Counter(r["oracle"] for r in dif)))
print("REPLAY_DIFFERENTIAL non-PQS:", sum(1 for r in dif if r["oracle"] != "PQS"))
print("REPLAY_DIFFERENTIAL by buggy jar:", dict(collections.Counter(r["buggy_jar"] for r in dif)))
print("of which with >=1 error on the buggy jar (version-mismatch risk):", sum(1 for r in dif if int(r["errors_on_buggy_jar"]) > 0))
print("any outcome change across the 6 jars (all rows):",
      dict(collections.Counter((r["dbms"], r["distinct_signatures_over_6_jars"] > 1) for r in rows)))
