# -*- coding: utf-8 -*-
"""F41 DV2 (ground-truth validation only): PRE-STATE the CockroachDB buggy/fixed release pairs BEFORE any binary is fetched.
Rule (stated before any replay): download set = 6 official linux-amd64 builds on the v20.1 master/release line
  {v20.1.0-alpha.20200123, v20.1.0-beta.1, v20.1.0-beta.2, v20.1.0-beta.4, v20.1.0-rc.1, v20.1.1};
  buggy candidate = latest release in the set that does NOT contain the fix (master merge commit or release-20.1 backport) and
  whose tagged commit is before the fix merge; fixed candidate = the next release in the set, which MUST contain the fix.
  Containment is verified here: (a) master merge commit -> github.com branch_commits tag list (crdb_fix_dates.csv), or
  (b) for release-20.1 backports, 'Merge #<PR>' / '#<PR>' in the commit messages of the GitHub compare API buggy...fixed.
  A pair whose containment cannot be verified is written with verified=no and stays in the CSV (no silent drop).
usage: python -I dbms2_crdb_pairs.py RELEASE_METADATA_DIR OUT_CSV"""
import csv, json, os, sys, time, urllib.request

md, out = sys.argv[1], sys.argv[2]
SET = ["v20.1.0-alpha.20200123", "v20.1.0-beta.1", "v20.1.0-beta.2", "v20.1.0-beta.4", "v20.1.0-rc.1", "v20.1.1"]
PAIRS = {  # source_index: (buggy, fixed, fix PRs whose presence in 'fixed' and absence in 'buggy' is checked)
    260: ("v20.1.0-alpha.20200123", "v20.1.0-beta.1", [44728]),
    266: ("v20.1.0-alpha.20200123", "v20.1.0-beta.1", [44500, 44668]),
    268: ("v20.1.0-alpha.20200123", "v20.1.0-beta.1", [44307]),
    269: ("v20.1.0-alpha.20200123", "v20.1.0-beta.1", [44219]),
    276: ("v20.1.0-beta.2", "v20.1.0-beta.4", [45372]),
    295: ("v20.1.0-beta.4", "v20.1.0-rc.1", [46891]),          # PQS: replayed, excluded from the GO count
    298: ("v20.1.0-beta.4", "v20.1.0-rc.1", [46456]),          # bugs.json fix link #46494 was CLOSED; it supersedes it by #46456
    307: ("v20.1.0-beta.4", "v20.1.0-rc.1", [46436]),
    358: ("v20.1.0-rc.1", "v20.1.1", [47485]),                 # release-20.1 backport of #47036
    359: ("v20.1.0-beta.4", "v20.1.0-rc.1", [47103]),          # release-20.1 backport of #47035
    366: ("v20.1.0-rc.1", "v20.1.1", [48463]),                 # release-20.1 backport of #48052
    377: ("v20.1.0-rc.1", "v20.1.1", [48345]),                 # release-20.1 backport of #47483
}
UA = {"User-Agent": "research-client", "Accept": "application/vnd.github+json"}
cache = {}
def msgs(a, b):
    if (a, b) not in cache:
        m, pg = [], 1
        while True:
            j = json.loads(urllib.request.urlopen(urllib.request.Request(
                f"https://api.github.com/repos/cockroachdb/cockroach/compare/{a}...{b}?per_page=250&page={pg}", headers=UA),
                timeout=90).read())
            m += [c["commit"]["message"] for c in j["commits"]]
            if len(j["commits"]) < 250 or pg >= 8: break
            pg += 1; time.sleep(1)
        cache[(a, b)] = (j["ahead_by"], len(m), "\n".join(m)); time.sleep(1)
    return cache[(a, b)]
fix = {}
for r in csv.DictReader(open(os.path.join(md, "crdb_fix_dates.csv"), encoding="utf-8")):
    fix.setdefault(int(r["source_index"]), []).append(r)
rows = []
for idx, (b, f, prs) in sorted(PAIRS.items()):
    assert SET.index(f) == SET.index(b) + 1, idx
    ahead, listed, m = msgs(b, f)
    found = {p: (f"#{p}" in m) for p in prs}
    tagged = [r for r in fix[idx] if r["tags_containing_fix_v19_2_v20_1"]]
    master_ok = bool(tagged) and all(f in r["tags_containing_fix_v19_2_v20_1"].split() and b not in r["tags_containing_fix_v19_2_v20_1"].split() for r in tagged)
    ok = all(found.values()) or master_ok
    rows.append(dict(source_index=idx, oracle=fix[idx][0]["oracle"], report_date=fix[idx][0]["report_date"], buggy_release=b,
                     fixed_release=f, fix_prs_checked=" ".join(map(str, prs)),
                     in_compare_messages=" ".join(f"{p}:{v}" for p, v in found.items()), compare_ahead_by=ahead,
                     compare_commits_listed=listed, master_commit_tag_check=master_ok, verified="yes" if ok else "no",
                     url=f"https://binaries.cockroachdb.com/cockroach-{b}.linux-amd64.tgz | https://binaries.cockroachdb.com/cockroach-{f}.linux-amd64.tgz"))
    print(idx, rows[-1]["oracle"], b, "->", f, rows[-1]["in_compare_messages"], f"ahead={ahead} listed={listed}", "master_tag_check", master_ok, "verified", rows[-1]["verified"])
w = csv.DictWriter(open(out, "w", newline="", encoding="utf-8"), fieldnames=list(rows[0]), lineterminator="\n")
w.writeheader(); w.writerows(rows)
print("download set:", " ".join(SET))
print("non-PQS pairs:", sum(1 for r in rows if r["oracle"] != "PQS"), "verified:", sum(1 for r in rows if r["oracle"] != "PQS" and r["verified"] == "yes"))
