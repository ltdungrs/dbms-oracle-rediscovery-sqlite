# -*- coding: utf-8 -*-
"""Candidate buggy/fixed JDBC jar per ground-truth bug (UNVERIFIED until the buggy-jar/fixed-jar replay).
buggy candidate = latest jar whose DBMS release date <= bug report date; fixed candidate = earliest jar whose DBMS release
date >= fix commit date (fix date from sqlite_fix_dates.csv / duckdb_fix_dates.csv). A bug may be trunk-only (introduced
after the buggy candidate release): only the replay can tell.
usage: python -I map_versions.py GT_DIR"""
import csv, os, re, sys, collections
from datetime import date, datetime

gt = sys.argv[1]
rel = {db: {r["version"]: r["date"] for r in csv.DictReader(open(os.path.join(gt, "release_metadata", f), encoding="utf-8"))
            if r["prerelease"] != "True"}
       for db, f in (("SQLite", "sqlite_releases.csv"), ("DuckDB", "duckdb_releases.csv"))}
jars = {}
for db, f in (("SQLite", "sqlite-jdbc-maven-metadata.xml"), ("DuckDB", "duckdb_jdbc-maven-metadata.xml")):
    vs = re.findall(r"<version>([^<]+)</version>", open(os.path.join(gt, "jdbc_metadata", f), encoding="utf-8").read())
    lst = []
    for v in vs:
        if not re.fullmatch(r"\d+(\.\d+)+", v):
            continue
        base = ".".join(v.split(".")[:3]) if db == "SQLite" else ".".join(v.split(".")[:3])
        d = rel[db].get(base) or rel[db].get(".".join(v.split(".")[:2]))
        if d:
            lst.append((d, v))
    jars[db] = sorted(lst)
downloaded = {"SQLite": {"3.27.2.1", "3.28.0", "3.30.1", "3.31.1", "3.32.3.2", "3.34.0"},
              "DuckDB": {"0.1.8", "0.1.9", "0.2.0", "0.2.1", "0.2.2", "0.2.3"}}
fix = {}
for f in ("sqlite_fix_dates.csv", "duckdb_fix_dates.csv"):
    for r in csv.DictReader(open(os.path.join(gt, f), encoding="utf-8")):
        fix[r["id"]] = r["fix_date_utc"][:10]
def pdate(s):
    return datetime.strptime(s, "%d/%m/%Y").date().isoformat()
out = []
for r in csv.DictReader(open(os.path.join(gt, "candidates.csv"), encoding="utf-8")):
    db, rep, fx = r["dbms"], pdate(r["date"]), fix.get(r["id"], "")
    J = jars[db]
    buggy = [v for d, v in J if d <= rep]
    fixed = [v for d, v in J if fx and d >= fx]
    nxt_rel = min((d for d in rel[db].values() if d > rep), default="")
    if not buggy:
        status = "NO_BUGGY_JAR_ON_CENTRAL (first jar released after the report date)"
    elif not fx:
        status = "NO_FIX_DATE"
    elif fx < rep:
        status = "FIX_DATE_BEFORE_REPORT (check reference)"
    else:
        status = "CANDIDATE_PAIR_UNVERIFIED"
    b, f_ = (buggy[-1] if buggy else ""), (fixed[0] if fixed else "")
    out.append(dict(id=r["id"], dbms=db, oracle=r["oracle"], report_date=rep, fix_date=fx,
                    next_release_after_report=nxt_rel,
                    fixed_before_next_release=str(bool(fx and nxt_rel and fx < nxt_rel)),
                    buggy_jar_candidate=b, fixed_jar_candidate=f_,
                    buggy_jar_downloaded=str(b in downloaded[db]), fixed_jar_downloaded=str(f_ in downloaded[db]),
                    mapping_status=status, verified="False"))
w = csv.DictWriter(open(os.path.join(gt, "version_map.csv"), "w", newline="", encoding="utf-8"), fieldnames=list(out[0]),
                   lineterminator="\n")
w.writeheader(); w.writerows(out)
print(f"rows {len(out)} (all verified=False until replay)")
for k, n in sorted(collections.Counter((o["dbms"], o["mapping_status"]) for o in out).items()):
    print(f"  {k[0]:7s} {k[1]:70s} {n}")
c = [o for o in out if o["mapping_status"] == "CANDIDATE_PAIR_UNVERIFIED"]
print("candidate pairs (buggy -> fixed jar):")
for k, n in sorted(collections.Counter((o["dbms"], o["buggy_jar_candidate"], o["fixed_jar_candidate"]) for o in c).items()):
    print(f"  {k[0]} {k[1]} -> {k[2]}: {n}")
print(f"pairs with both jars downloaded: {sum(1 for o in c if o['buggy_jar_downloaded'] == o['fixed_jar_downloaded'] == 'True')}")
print(f"non-PQS pairs with both jars downloaded: {sum(1 for o in c if o['buggy_jar_downloaded'] == o['fixed_jar_downloaded'] == 'True' and o['oracle'] != 'PQS')}")
print(f"fixed on trunk before the next release (bug must pre-date the buggy release to be replayable): "
      f"{sum(1 for o in c if o['fixed_before_next_release'] == 'True')} of {len(c)}")
d = [o for o in out if o["dbms"] == "DuckDB"]
print(f"DuckDB: earliest duckdb_jdbc on Central {jars['DuckDB'][0]}; latest DuckDB report {max(o['report_date'] for o in d)}; "
      f"latest known fix {max(o['fix_date'] for o in d if o['fix_date'])}; fix dates missing {sum(1 for o in d if not o['fix_date'])}")
