# -*- coding: utf-8 -*-
"""Fetch the commit/merge date of each DuckDB candidate's fix reference from the GitHub REST API (unauthenticated).
usage: python -I fetch_duckdb_fix_dates.py CANDIDATES_CSV OUT_CSV"""
import csv, json, sys, time, urllib.request, hashlib

rows = [r for r in csv.DictReader(open(sys.argv[1], encoding="utf-8")) if r["dbms"] == "DuckDB"]
out = []
for r in rows:
    repo, ref = r["fix_reference"].rsplit("/", 1)
    url = (f"https://api.github.com/repos/{repo}/commits/{ref}" if r["fix_reference_kind"] == "github_commit"
           else f"https://api.github.com/repos/{repo}/pulls/{ref}")
    req = urllib.request.Request(url, headers={"User-Agent": "f41-ground-truth", "Accept": "application/vnd.github+json"})
    try:
        body = urllib.request.urlopen(req, timeout=60).read()
        d = json.loads(body)
        date = (d["commit"]["committer"]["date"] if r["fix_reference_kind"] == "github_commit" else d.get("merged_at") or "")
        sha = d.get("sha") or d.get("merge_commit_sha") or ""
        status, h = "200", hashlib.sha256(body).hexdigest()
    except Exception as e:
        date, sha, status, h = "", "", f"ERR {e}", ""
    out.append(dict(id=r["id"], fix_reference=r["fix_reference"], kind=r["fix_reference_kind"], url=url, http=status,
                    fix_sha=sha, fix_date_utc=date, response_sha256=h))
    print(r["id"], status, date, flush=True)
    time.sleep(1)
w = csv.DictWriter(open(sys.argv[2], "w", newline="", encoding="utf-8"), fieldnames=list(out[0]), lineterminator="\n")
w.writeheader(); w.writerows(out)
