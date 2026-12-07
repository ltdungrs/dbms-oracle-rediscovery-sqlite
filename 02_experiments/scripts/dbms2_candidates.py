# -*- coding: utf-8 -*-
"""F41 dbms2: per-DBMS count of bugs.json entries with status exactly 'fixed' and oracle TLP*/NoREC/PQS (DuckDB: report date
after 2020-05-29 only), plus the availability facts measured on 2026-12-02 (sizes = HTTP Content-Length / Docker Hub full_size,
see dbms2/README.txt). usage: python -I dbms2_candidates.py BUGS_JSON OUT_CSV"""
import collections, csv, datetime, json, os, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
AV = {
 "TiDB": ("official Docker image pingcap/tidb (amd64, ~42.8-49.3 MB compressed per tag); download.pingcap.org tarballs did not respond", "yes (sqlancer/tidb)", "REPLAYED"),
 "CockroachDB": ("binaries.cockroachdb.com: windows zip 284.9-290.6 MB each (>200 MB STOP); linux tgz 70.4-73.4 MB each (needs WSL; >=2 needed)", "yes (sqlancer/cockroachdb)", "NOT FETCHED (budget)"),
 "MySQL": ("downloads.mysql.com archives: mysql-8.0.16-winx64.zip 240.0 MB (>200 MB STOP)", "yes (sqlancer/mysql)", "NOT FETCHED (size; 11 of 12 are PQS)"),
 "H2": ("Maven Central com.h2database:h2 (in-process; 1.4.200 jar 2.3 MB)", "yes (sqlancer/h2)", "NOT FETCHED (only 1 bug < 6)"),
 "MariaDB": ("not checked", "yes (sqlancer/mariadb)", "NOT FETCHED (only 1 bug)"),
 "PostgreSQL": ("not checked", "yes (sqlancer/postgres)", "NOT FETCHED (only 1 PQS bug)"),
 "DuckDB": ("Maven Central duckdb_jdbc", "yes (sqlancer/duckdb)", "0 bugs after 2020-05-29"),
}
cut = datetime.date(2020, 5, 29); c = collections.defaultdict(lambda: collections.Counter()); span = collections.defaultdict(list)
for e in d:
    o = e["oracle"]
    if e["status"] != "fixed" or not (o.startswith("TLP") or o in ("NoREC", "PQS")) or e["dbms"] == "SQLite": continue
    dt = datetime.datetime.strptime(e["date"], "%d/%m/%Y").date()
    if e["dbms"] == "DuckDB" and dt <= cut: continue
    c[e["dbms"]][o.split(" ")[0]] += 1; span[e["dbms"]].append(dt)
rows = []
for db in sorted(AV, key=lambda k: -sum(c[k].values())):
    n = sum(c[db].values())
    rows.append(dict(dbms=db, fixed_logic_bugs=n, tlp=c[db]["TLP"], norec=c[db]["NoREC"], pqs=c[db]["PQS"], non_pqs=n - c[db]["PQS"],
                     report_span=f"{min(span[db])}..{max(span[db])}" if span[db] else "", availability=AV[db][0],
                     sqlancer_a513c877=AV[db][1], status=AV[db][2]))
    print(rows[-1])
w = csv.DictWriter(open(sys.argv[2], "w", newline="", encoding="utf-8"), fieldnames=list(rows[0]), lineterminator="\n")
w.writeheader(); w.writerows(rows)
