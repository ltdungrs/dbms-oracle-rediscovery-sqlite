# -*- coding: utf-8 -*-
"""Curate F41 ground-truth candidates from the sqlancer/bugs list (bugs.json).

Expected input schema (sqlancer/bugs bugs.json, per 01_literature/scoop_r3_evidence/bugs_json_summary.txt):
  a JSON list of objects with keys date, dbms, links, oracle, reporter, status, test, title.

Inclusion: dbms in {SQLite, DuckDB}; oracle is a logic oracle (TLP*, NoREC, PQS); status == "fixed" exactly.
Every non-included SQLite/DuckDB entry is written to the exclusion log with its reason.
Version mapping (bug -> last release containing it) is NOT derivable from bugs.json alone: the list carries the
report date only, not the fix date or the bug-introducing commit. When release tables are given, a CANDIDATE
release (latest release dated <= report date) is attached, and needs_version_mapping stays True until the
scripted buggy-jar/fixed-jar differential check (preregistration_draft.md section 1) confirms it.

Exit codes: 0 ok, 2 input does not match the bugs.json schema (nothing written).
"""
import argparse
import bisect
import collections
import csv
import hashlib
import json
import os
import re
import sys
from datetime import datetime

DBMS = ("SQLite", "DuckDB")
REQUIRED_KEYS = {"date", "dbms", "oracle", "status", "title"}  # links absent in 4 non-SQLite/DuckDB entries of the real file
FIELDS = ["id", "dbms", "oracle", "oracle_family", "date", "title", "links", "fix_reference", "fix_reference_kind",
          "candidate_release", "candidate_release_date", "needs_version_mapping", "source_index", "status"]

FIX_PATTERNS = [
    ("sqlite_checkin", re.compile(r"sqlite\.org/src/(?:info|commit|ci)/([0-9a-f]{10,64})", re.I)),
    ("sqlite_ticket", re.compile(r"sqlite\.org/src/(?:tktview|info)\?name=([0-9a-f]{6,64})|sqlite\.org/src/tktview/([0-9a-f]{6,64})", re.I)),
    ("github_commit", re.compile(r"github\.com/([\w.-]+/[\w.-]+)/commit/([0-9a-f]{7,40})", re.I)),
    ("github_pull", re.compile(r"github\.com/([\w.-]+/[\w.-]+)/pull/(\d+)", re.I)),
    ("github_issue", re.compile(r"github\.com/([\w.-]+/[\w.-]+)/issues/(\d+)", re.I)),
    ("sqlite_forum", re.compile(r"sqlite\.org/forum/(?:forumpost|info)/([0-9a-f]{6,64})", re.I)),
]
FIX_RANK = {"sqlite_checkin": 0, "github_commit": 0, "github_pull": 1, "sqlite_ticket": 2, "github_issue": 2,
            "sqlite_forum": 3}


def oracle_family(oracle):
    o = (oracle or "").strip()
    if o.upper().startswith("TLP"):
        return "TLP"
    if o == "NoREC":
        return "NoREC"
    if o == "PQS":
        return "PQS"
    return None


def flatten_links(links):
    if links is None:
        return []
    if isinstance(links, str):
        return [links]
    if isinstance(links, dict):
        return [str(v) for v in links.values() if v]
    return [str(v) for v in links if v]


def parse_fix_reference(links):
    found = []
    for url in links:
        for kind, pat in FIX_PATTERNS:
            m = pat.search(url)
            if m:
                ref = "/".join(g for g in m.groups() if g)
                found.append((FIX_RANK[kind], kind, ref))
                break
    if not found:
        return "", ""
    found.sort()
    return found[0][2], found[0][1]


def parse_date(s):
    s = (s or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def load_releases(path):
    if not path or not os.path.exists(path):
        return None
    rows = [r for r in csv.DictReader(open(path, encoding="utf-8")) if r["prerelease"] != "True"]
    rows.sort(key=lambda r: r["date"])
    return [r["date"] for r in rows], rows


def candidate_release(table, d):
    if table is None or d is None:
        return "", ""
    dates, rows = table
    i = bisect.bisect_right(dates, d.isoformat()) - 1
    if i < 0:
        return "", ""
    return rows[i]["version"], rows[i]["date"]


def stable_id(idx, e):
    h = hashlib.sha256(f"{e.get('dbms')}|{e.get('date')}|{e.get('title')}".encode("utf-8")).hexdigest()[:10]
    return f"sqlb-{idx:04d}-{h}"


def validate(data):
    if not isinstance(data, list):
        return f"top-level is {type(data).__name__}, expected list (keys: {sorted(data)[:10] if isinstance(data, dict) else '-'})"
    if not data:
        return "empty list"
    bad = [i for i, e in enumerate(data) if not isinstance(e, dict) or not REQUIRED_KEYS <= set(e)]
    if bad:
        return f"{len(bad)} entries lack required keys {sorted(REQUIRED_KEYS)}; first bad index {bad[0]}"
    return None


def curate(data, releases):
    cands, excl = [], []
    for idx, e in enumerate(data):
        if e.get("dbms") not in DBMS:
            continue
        fam = oracle_family(e.get("oracle"))
        reason = None
        if fam is None:
            reason = f"oracle not a logic oracle: {e.get('oracle')}"
        elif (e.get("status") or "").strip() != "fixed":
            reason = f"status not exactly 'fixed': {e.get('status')}"
        links = flatten_links(e.get("links"))
        row = dict(id=stable_id(idx, e), dbms=e["dbms"], oracle=e.get("oracle"), oracle_family=fam or "",
                   date=e.get("date"), title=e.get("title"), links=" | ".join(links), source_index=idx,
                   status=e.get("status"))
        if reason:
            row["reason"] = reason
            excl.append(row)
            continue
        ref, kind = parse_fix_reference(links)
        d = parse_date(e.get("date"))
        rel, rel_date = candidate_release(releases.get(e["dbms"]), d)
        row.update(fix_reference=ref, fix_reference_kind=kind, candidate_release=rel,
                   candidate_release_date=rel_date, needs_version_mapping=True)
        cands.append(row)
    return cands, excl


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--sqlite-releases")
    ap.add_argument("--duckdb-releases")
    a = ap.parse_args(argv)
    raw = open(a.input, "rb").read()
    print(f"input {a.input}")
    print(f"input sha256 {hashlib.sha256(raw).hexdigest()} bytes {len(raw)}")
    data = json.loads(raw.decode("utf-8"))
    err = validate(data)
    if err:
        print(f"SCHEMA MISMATCH: {err}")
        print("This file is not the sqlancer/bugs bugs.json list; no candidates.csv written.")
        return 2
    releases = {"SQLite": load_releases(a.sqlite_releases), "DuckDB": load_releases(a.duckdb_releases)}
    cands, excl = curate(data, releases)
    os.makedirs(a.out_dir, exist_ok=True)
    with open(os.path.join(a.out_dir, "candidates.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(cands)
    with open(os.path.join(a.out_dir, "exclusions.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id", "dbms", "oracle", "status", "date", "title", "reason", "source_index"],
                           lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(excl)
    print(f"entries {len(data)}; candidates {len(cands)}; sqlite/duckdb exclusions {len(excl)}")
    for (db, o), n in sorted(collections.Counter((c["dbms"], c["oracle"]) for c in cands).items()):
        print(f"  {db:7s} {o:20s} {n}")
    print("by dbms x oracle_family:")
    for (db, o), n in sorted(collections.Counter((c["dbms"], c["oracle_family"]) for c in cands).items()):
        print(f"  {db:7s} {o:6s} {n}")
    print(f"with parseable fix_reference: {sum(1 for c in cands if c['fix_reference'])}")
    print(f"with candidate_release: {sum(1 for c in cands if c['candidate_release'])}")
    print("exclusion reasons:")
    for r, n in collections.Counter(x["reason"] for x in excl).most_common():
        print(f"  {n:4d} {r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
