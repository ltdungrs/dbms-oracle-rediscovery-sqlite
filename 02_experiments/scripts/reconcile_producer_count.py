# -*- coding: utf-8 -*-
"""Reconcile the producer's "122" with the curation filter, using ONLY the counters the producer logged in
01_literature/scoop_r3_evidence/bugs_json_summary.txt (bugs.json itself is not on disk)."""
import ast
import re
import sys

path = sys.argv[1]
text = open(path, encoding="utf-8").read()
triples = {}
for m in re.finditer(r"^(\d+) (\('[^']*', '[^']*', '[^']*'\))$", text, re.M):
    triples[ast.literal_eval(m.group(2))] = int(m.group(1))
pair_line = [l for l in text.splitlines() if l.startswith("Counter({('SQLite', 'PQS')")][0]
pairs = ast.literal_eval(pair_line[len("Counter("):-1])
total = sum(pairs.values())
print(f"producer pair counter total = {total}")
non_logic = {k: v for k, v in pairs.items() if not (k[1].startswith("TLP") or k[1] in ("NoREC", "PQS"))}
print(f"non-logic oracle entries inside the 122: {non_logic} -> {sum(non_logic.values())}")
logic = total - sum(non_logic.values())
print(f"logic-oracle (TLP*/NoREC/PQS) under producer's status filter = {logic}")
print("status split visible in the logged top-30 (dbms, oracle, status) triples:")
for (db, o, st), n in sorted(triples.items()):
    if db in ("SQLite", "DuckDB") and (o.startswith("TLP") or o in ("NoREC", "PQS")):
        print(f"  {db:7s} {o:16s} {st:28s} {n}")
for (db, o) in sorted(k for k in pairs if k not in non_logic):
    exact = triples.get((db, o, "fixed"))
    if exact is not None:
        print(f"  {db} {o}: producer {pairs[(db, o)]}, exact 'fixed' {exact}, other fixed-like {pairs[(db, o)] - exact}")
    else:
        print(f"  {db} {o}: producer {pairs[(db, o)]}, exact 'fixed' count not in logged top-30 (UNKNOWN)")
known_doc = sum(pairs[(db, o)] - triples[(db, o, 'fixed')] for (db, o) in pairs
                if (db, o) not in non_logic and (db, o, 'fixed') in triples)
print(f"upper bound with status == 'fixed' exactly = {logic - known_doc} (exact value needs bugs.json)")
pqs = sum(v for k, v in pairs.items() if k[1] == "PQS")
print(f"PQS entries in the producer's 122 = {pqs}; prereg draft section 1 EXCLUDES PQS -> "
      f"non-PQS logic-oracle count under producer filter = {logic - pqs}")
