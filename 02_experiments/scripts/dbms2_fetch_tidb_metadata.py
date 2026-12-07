# -*- coding: utf-8 -*-
"""F41 dbms2 (ground-truth validation only): for each fixed TiDB logic-oracle bug in bugs.json, fetch the linked fix PR page
(github.com HTML; the REST API was rate-limited) and extract mergedTime + base branch; fetch the release-tag pages for the
TiDB releases around the reports and extract the release datetime. Writes CSV + prints a summary.
usage: python -I dbms2_fetch_tidb_metadata.py BUGS_JSON OUT_DIR"""
import csv, datetime, hashlib, json, os, re, sys, time, urllib.request

UA = {"User-Agent": "research-client"}
def get(url):
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            err = e; time.sleep(3)
    raise err
d = json.load(open(sys.argv[1], encoding="utf-8"))
out = sys.argv[2]; os.makedirs(out, exist_ok=True)
REL = ["v3.0.12", "v4.0.0-beta.1", "v4.0.0-beta.2", "v4.0.0-rc", "v4.0.0-rc.1", "v4.0.0-rc.2", "v4.0.0"]
rel_rows = []
for t in REL:
    url = f"https://github.com/pingcap/tidb/releases/tag/{t}"
    h = get(url)
    m = re.search(r'relative-time[^>]*datetime="([^"]+)"', h)
    c = re.search(r'/pingcap/tidb/commit/([0-9a-f]{40})', h)
    rel_rows.append(dict(tag=t, release_datetime=m.group(1) if m else "", commit=c.group(1) if c else "", source=url,
                         page_sha256=hashlib.sha256(h.encode()).hexdigest()))
    print("release", t, rel_rows[-1]["release_datetime"], rel_rows[-1]["commit"][:10])
rows = []
for i, e in enumerate(d):
    o = e["oracle"]
    if e["dbms"] != "TiDB" or e["status"] != "fixed" or not (o.startswith("TLP") or o in ("NoREC", "PQS")):
        continue
    rep = datetime.datetime.strptime(e["date"], "%d/%m/%Y").date().isoformat()
    fix = e["links"].get("fix", "")
    merged = base = state = ""
    src = fix or e["links"]["bugreport"]
    h = get(src)
    if fix:
        m = re.search(r'"mergedTime":"([^"]+)"', h); merged = m.group(1) if m else ""
        b = re.search(r'merged \d+ commits? into<div[^>]*><a href="/pingcap/tidb/tree/([^"]+)"', h); base = b.group(1) if b else ""
        s = re.search(r'"state":"([A-Z]+)"', h); state = s.group(1) if s else ""
    else:
        m = re.search(r'"closedAt":"([^"]+)"', h) or re.search(r'closed this[^<]*<[^>]*relative-time[^>]*datetime="([^"]+)"', h)
        merged = m.group(1) if m else ""; state = "ISSUE_CLOSED_AT(no fix link)"
    rows.append(dict(source_index=i, oracle=o, report_date=rep, fix_link=fix, fix_merged_or_closed=merged, fix_base=base,
                     fix_state=state, source=src, page_sha256=hashlib.sha256(h.encode()).hexdigest(), title=e["title"][:80]))
    print(i, rep, o, fix[-5:], merged, base, state)
    time.sleep(1)
for name, rs in (("tidb_releases.csv", rel_rows), ("tidb_fix_dates.csv", rows)):
    w = csv.DictWriter(open(os.path.join(out, name), "w", newline="", encoding="utf-8"), fieldnames=list(rs[0]), lineterminator="\n")
    w.writeheader(); w.writerows(rs)
