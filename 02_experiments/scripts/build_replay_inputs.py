# -*- coding: utf-8 -*-
"""Write one .sql file per candidate (one statement per line, from bugs.json 'test') for the buggy/fixed-jar replay.
usage: python -I build_replay_inputs.py BUGS_JSON CANDIDATES_CSV OUT_DIR"""
import csv, json, os, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
out = sys.argv[3]
n = collections = {}
for r in csv.DictReader(open(sys.argv[2], encoding="utf-8")):
    e = d[int(r["source_index"])]
    test = e["test"] if isinstance(e["test"], list) else [e["test"]]
    stmts = [s.replace("\r", " ").replace("\n", " ").strip() for s in test if s and s.strip()]
    sub = os.path.join(out, r["dbms"].lower())
    os.makedirs(sub, exist_ok=True)
    open(os.path.join(sub, r["id"] + ".sql"), "w", encoding="utf-8", newline="\n").write("\n".join(stmts) + "\n")
    n[r["dbms"]] = n.get(r["dbms"], 0) + 1
print("inputs written:", n)
