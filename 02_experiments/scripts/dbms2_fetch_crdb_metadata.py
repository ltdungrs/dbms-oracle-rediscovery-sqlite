# -*- coding: utf-8 -*-
"""F41 dbms2 / DV2 (ground-truth validation only, NOT campaign data): CockroachDB release + fix metadata.
For each fixed CockroachDB logic-oracle bug in bugs.json: fetch every linked fix PR page (github.com HTML), extract mergedTime,
base branch and merge commit; fetch github.com/cockroachdb/cockroach/branch_commits/<merge commit> and keep the v19.2*/v20.1*
tags that CONTAIN the fix commit. For each candidate release tag: tagged commit (release page) and its committedDate.
usage: python -I dbms2_fetch_crdb_metadata.py BUGS_JSON OUT_DIR"""
import csv, datetime, hashlib, json, os, re, sys, time, urllib.request

UA = {"User-Agent": "research-client"}
def get(url):
    err = None
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:
            err = e; time.sleep(3)
    raise err
d = json.load(open(sys.argv[1], encoding="utf-8")); out = sys.argv[2]; os.makedirs(out, exist_ok=True)
REL = ["v19.2.2", "v19.2.3", "v19.2.4", "v19.2.5", "v19.2.6", "v20.1.0-alpha.20191216", "v20.1.0-alpha.20200123",
       "v20.1.0-beta.1", "v20.1.0-beta.2", "v20.1.0-beta.3", "v20.1.0-beta.4", "v20.1.0-rc.1", "v20.1.0-rc.2", "v20.1.0", "v20.1.1"]
TAGRE = re.compile(r'>(v(?:19\.2|20\.1)\.[0-9][^<\s"]*)<')
rel_rows = []
for t in REL:
    url = f"https://github.com/cockroachdb/cockroach/releases/tag/{t}"
    try:
        h = get(url)
    except Exception as e:
        print("release", t, "FETCH_FAIL", e); continue
    c = re.search(r'/cockroachdb/cockroach/commit/([0-9a-f]{40})', h)
    sha = c.group(1) if c else ""
    cd = ""
    if sha:
        hc = get("https://github.com/cockroachdb/cockroach/commit/" + sha)
        m = re.search(r'"committedDate":"([^"]+)"', hc) or re.search(r'relative-time[^>]*datetime="([^"]+)"', hc)
        cd = m.group(1) if m else ""
    rel_rows.append(dict(tag=t, commit=sha, tagged_commit_date=cd, source=url, page_sha256=hashlib.sha256(h.encode()).hexdigest()))
    print("release", t, sha[:10], cd); time.sleep(1)
rows = []
for i, e in enumerate(d):
    o = e["oracle"]
    if e["dbms"] != "CockroachDB" or e["status"] != "fixed" or not (o.startswith("TLP") or o in ("NoREC", "PQS")):
        continue
    rep = datetime.datetime.strptime(e["date"], "%d/%m/%Y").date().isoformat()
    for key, link in sorted(e["links"].items()):
        if not key.startswith("fix"):
            continue
        h = get(link)
        m = re.search(r'"mergedTime":"([^"]+)"', h)
        mc = re.search(r'merged commit\s*<a href="/cockroachdb/cockroach/commit/([0-9a-f]{40})"', h)
        b = re.search(r'into\s*<span class="commit-ref[^"]*">\s*<span class="base-ref">\s*<span[^>]*>[^<]*</span>:?<span[^>]*>([^<]+)<', h) \
            or re.search(r'class="base-ref"[^>]*>.*?<span[^>]*>([^<]+)</span>\s*</span>', h, re.S)
        sha = mc.group(1) if mc else ""
        tags = []
        if sha:
            hb = get("https://github.com/cockroachdb/cockroach/branch_commits/" + sha)
            tags = sorted(set(TAGRE.findall(hb)))
        bp = []
        for n in sorted(set(int(x) for x in re.findall(r'/cockroachdb/cockroach/pull/(\d+)', h))):
            hp = get(f"https://github.com/cockroachdb/cockroach/pull/{n}")
            tt = re.search(r'<title>\s*(release-(?:20\.1|19\.2)):', hp)
            if not tt:
                continue
            pm = re.search(r'merged commit\s*<a href="/cockroachdb/cockroach/commit/([0-9a-f]{40})"', hp)
            pt = sorted(set(TAGRE.findall(get("https://github.com/cockroachdb/cockroach/branch_commits/" + pm.group(1))))) if pm else []
            bp.append(f"#{n}({tt.group(1)}):" + ",".join(pt)); time.sleep(1)
        rows.append(dict(source_index=i, oracle=o, report_date=rep, fix_key=key, fix_link=link,
                         fix_merged=m.group(1) if m else "", fix_base=b.group(1).strip() if b else "", merge_commit=sha,
                         tags_containing_fix_v19_2_v20_1=" ".join(tags),
                         backports_tags=" ".join(bp), page_sha256=hashlib.sha256(h.encode()).hexdigest(),
                         title=e["title"][:80]))
        print(i, rep, o, key, rows[-1]["fix_merged"], rows[-1]["fix_base"], sha[:10], "tags:", " ".join(tags)[:100], "| bp:", " ".join(bp)[:300])
        time.sleep(1)
for name, rs in (("crdb_releases.csv", rel_rows), ("crdb_fix_dates.csv", rows)):
    w = csv.DictWriter(open(os.path.join(out, name), "w", newline="", encoding="utf-8"), fieldnames=list(rs[0]), lineterminator="\n")
    w.writeheader(); w.writerows(rs)
