# -*- coding: utf-8 -*-
"""Retry only the DuckDB fix-date rows whose earlier GitHub REST call failed (http column starts with 'ERR').
Polite: checks /rate_limit first and waits for the reset if no unauthenticated quota is left; 2 s between calls.
usage: python -I retry_duckdb_fix_dates.py FIX_DATES_CSV"""
import csv, hashlib, json, sys, time, urllib.request

H = {"User-Agent": "f41-ground-truth", "Accept": "application/vnd.github+json"}
def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=60).read()
p = sys.argv[1]
rows = list(csv.DictReader(open(p, encoding="utf-8")))
todo = [r for r in rows if r["http"].startswith("ERR")]
print("rows to retry:", [r["id"] for r in todo], flush=True)
core = json.loads(get("https://api.github.com/rate_limit"))["resources"]["core"]
print("rate_limit core:", core, flush=True)
if core["remaining"] < len(todo):
    wait = max(0, core["reset"] - time.time()) + 30
    print(f"waiting {wait:.0f} s for the quota reset", flush=True)
    time.sleep(wait)
for r in todo:
    try:
        body = get(r["url"]); d = json.loads(body)
        r["fix_date_utc"] = d["commit"]["committer"]["date"] if r["kind"] == "github_commit" else (d.get("merged_at") or "")
        r["fix_sha"] = d.get("sha") or d.get("merge_commit_sha") or ""
        r["http"], r["response_sha256"] = "200", hashlib.sha256(body).hexdigest()
    except Exception as e:
        r["http"] = f"ERR {e}"
    print(r["id"], r["http"], r["fix_date_utc"], r["fix_sha"], flush=True)
    time.sleep(2)
w = csv.DictWriter(open(p, "w", newline="", encoding="utf-8"), fieldnames=list(rows[0]), lineterminator="\n")
w.writeheader(); w.writerows(rows)
print("missing after retry:", sum(1 for r in rows if r["http"].startswith("ERR")))
