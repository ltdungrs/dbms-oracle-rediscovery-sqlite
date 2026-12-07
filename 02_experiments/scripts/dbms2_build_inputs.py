# -*- coding: utf-8 -*-
"""F41 dbms2 (ground-truth validation only): one .sql file per fixed logic-oracle bug of DBMS (bugs.json 'test', one statement per
line). Server replay normalisation (stated before any run): a trailing ';' and any trailing '-- ...' reporter comment after the
last ';' are removed, because a MySQL-protocol server treats '; -- ...' as a second statement. Nothing else is changed.
usage: python -I dbms2_build_inputs.py BUGS_JSON DBMS OUT_DIR"""
import json, os, re, sys
d = json.load(open(sys.argv[1], encoding="utf-8")); db = sys.argv[2]; out = sys.argv[3]
os.makedirs(out, exist_ok=True); n = 0
for i, e in enumerate(d):
    o = e["oracle"]
    if e["dbms"] != db or e["status"] != "fixed" or not (o.startswith("TLP") or o in ("NoREC", "PQS")):
        continue
    test = e["test"] if isinstance(e["test"], list) else e["test"].split("\n")
    stmts = []
    for s in test:
        s = s.replace("\r", " ").replace("\n", " ").strip()
        s = re.sub(r";\s*--[^;]*$", "", s).strip().rstrip(";").strip()
        if s and not s.startswith("--"):
            stmts.append(s)
    open(os.path.join(out, f"{db.lower()}-{i:04d}.sql"), "w", encoding="utf-8", newline="\n").write("\n".join(stmts) + "\n")
    n += 1
print("inputs written:", db, n)
