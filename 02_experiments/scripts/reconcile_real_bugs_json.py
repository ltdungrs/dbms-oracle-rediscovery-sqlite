# -*- coding: utf-8 -*-
"""Reconcile candidates.csv (exact status 'fixed', logic oracles) against the producer's 122 and the earlier 114/72 estimate,
using the real sqlancer/bugs bugs.json. usage: python -I reconcile_real_bugs_json.py BUGS_JSON CANDIDATES_CSV"""
import collections, csv, json, sys

d = json.load(open(sys.argv[1], encoding="utf-8"))
c = list(csv.DictReader(open(sys.argv[2], encoding="utf-8")))
sd = [e for e in d if e["dbms"] in ("SQLite", "DuckDB")]
fixedlike = [e for e in sd if e["status"].strip().lower().startswith("fixed")]
print(f"bugs.json entries {len(d)}; SQLite+DuckDB {len(sd)}")
print(f"producer-style filter (status startswith 'fixed', any oracle): {len(fixedlike)}")
for k, n in sorted(collections.Counter((e['dbms'], e['oracle'], e['status']) for e in fixedlike).items()):
    print(f"  {k[0]:7s} {k[1]:20s} {k[2]:28s} {n}")
logic = lambda o: o.upper().startswith("TLP") or o in ("NoREC", "PQS")
fl_logic = [e for e in fixedlike if logic(e["oracle"])]
print(f"  of which logic oracles (TLP*/NoREC/PQS): {len(fl_logic)}; non-logic: {len(fixedlike) - len(fl_logic)}")
print(f"exact status 'fixed' + logic oracle (= candidates.csv rows): {len(c)}")
print(f"  difference producer-filter logic vs exact: {len(fl_logic) - len(c)} "
      f"({collections.Counter(e['status'] for e in fl_logic if e['status'] != 'fixed')})")
pqs = sum(1 for r in c if r["oracle_family"] == "PQS")
print(f"PQS rows {pqs}; non-PQS candidates (prereg excludes PQS) {len(c) - pqs}")
print("non-PQS by dbms x oracle:", dict(collections.Counter((r['dbms'], r['oracle']) for r in c if r['oracle_family'] != 'PQS')))
print(f"rows with candidate_release (latest non-prerelease <= report date): {sum(1 for r in c if r['candidate_release'])}")
for db in ("SQLite", "DuckDB"):
    rs = [r for r in c if r["dbms"] == db]
    print(f"  {db}: {len(rs)} rows, {sum(1 for r in rs if r['candidate_release'])} with candidate release; "
          f"fix_reference kinds {dict(collections.Counter(r['fix_reference_kind'] for r in rs))}")
print("verdict: earlier upper bound 114 (exact 'fixed') vs actual", len(c), "; earlier non-PQS 72 vs actual", len(c) - pqs)
