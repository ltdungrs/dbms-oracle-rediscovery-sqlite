# -*- coding: utf-8 -*-
"""F41 dbms2: add 'tagged_commit_date' (committedDate on the github.com commit page of each release's tagged commit) to
tidb_releases.csv; the release-page datetime is the 2020-05 backfill of GitHub release objects, not the tag date.
usage: python -I dbms2_tag_commit_dates.py TIDB_RELEASES_CSV"""
import csv, re, sys, time, urllib.request
p = sys.argv[1]; rows = list(csv.DictReader(open(p, encoding="utf-8")))
for r in rows:
    h = urllib.request.urlopen(urllib.request.Request("https://github.com/pingcap/tidb/commit/" + r["commit"],
                               headers={"User-Agent": "research-client"}), timeout=60).read().decode("utf-8", "replace")
    m = re.search(r'"committedDate":"([^"]+)"', h) or re.search(r'relative-time[^>]*datetime="([^"]+)"', h)
    r["tagged_commit_date"] = m.group(1) if m else ""
    print(r["tag"], r["tagged_commit_date"]); time.sleep(1)
w = csv.DictWriter(open(p, "w", newline="", encoding="utf-8"), fieldnames=list(rows[0]), lineterminator="\n")
w.writeheader(); w.writerows(rows)
