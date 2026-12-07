# -*- coding: utf-8 -*-
"""F41 dbms2 (ground-truth validation only, NOT campaign data): compare TiDB replay outcomes per bug.
Rules (stated before reading the outputs):
- buggy candidate = latest downloaded release whose tagged commit is before the report date (v4.0.0-beta.2 for all 12 reports).
- fixed candidate = first downloaded release whose tagged commit is after the fix merge time (rc, rc.1 or v4.0.0; rc.2 not
  downloaded, so a fix after rc.1 maps to v4.0.0). A master-merged fix is only assumed, not verified, to reach release-4.0.
  No fix link -> fixed candidate v4.0.0 (newest).
- REPLAY_DIFFERENTIAL = the outcome signature (all statements) differs between buggy and fixed candidate.
- DIRECTION: the reporter's '-- expected: {..}, actual: {..}' on the last statement; CONFIRMED when the buggy-candidate rows equal
  'actual' AND the fixed-candidate rows equal 'expected' (multiset of rows; a '{a, b}' with as many tokens as result columns is
  read as one row; NULL case-insensitive). No parseable annotation -> NO_ANNOTATION.
usage: python -I dbms2_compare_tidb.py BUGS_JSON GT_DBMS2_DIR"""
import collections, csv, datetime, json, os, re, sys
d = json.load(open(sys.argv[1], encoding="utf-8")); gt = sys.argv[2]
TAGS = ["v4.0.0-beta.2", "v4.0.0-rc", "v4.0.0-rc.1", "v4.0.0"]
rel = {r["tag"]: datetime.datetime.fromisoformat(r["tagged_commit_date"]).astimezone(datetime.timezone.utc)
       for r in csv.DictReader(open(os.path.join(gt, "release_metadata", "tidb_releases.csv"), encoding="utf-8"))}
fix = {int(r["source_index"]): r for r in csv.DictReader(open(os.path.join(gt, "release_metadata", "tidb_fix_dates.csv"), encoding="utf-8"))}
def load(t):
    sig = collections.defaultdict(list); last = {}; hdr = None
    for line in open(os.path.join(gt, "out", f"tidb-{t}.jsonl"), encoding="utf-8"):
        if not line.startswith("{"): continue
        o = json.loads(line)
        if "engine_version" in o: hdr = o; continue
        k = o["out"]["kind"]
        sig[o["id"]].append((o["stmt"], k, o["out"].get("rows", o["out"].get("msg", "")) if k != "ok" else ""))
        last[o["id"]] = o["out"]
    return hdr, {k: tuple(v) for k, v in sig.items()}, last
data = {t: load(t) for t in TAGS}
for t in TAGS:
    print(f"TiDB {t}: engine {data[t][0]['engine_version']}, bugs replayed {len(data[t][1])}")
def rows_of(out):
    if out.get("kind") != "rows": return None
    return collections.Counter(r.lower() for r in out["rows"].split("\n")) if out["n"] else collections.Counter()
def parse_set(s, ncol):
    s = s.strip()
    if not s: return collections.Counter()
    tok = [x.strip().lower() for x in s.split(",")]
    if ncol > 1 and len(tok) == ncol: return collections.Counter(["|".join(tok)])
    return collections.Counter(tok)
rows = []
for idx, f in sorted(fix.items()):
    e = d[idx]; bid = f"tidb-{idx:04d}"
    rep = datetime.datetime.fromisoformat(f["report_date"]).replace(tzinfo=datetime.timezone.utc)
    buggy = [t for t in TAGS if rel[t] < rep][-1]
    if f["fix_link"] and f["fix_merged_or_closed"]:
        m = datetime.datetime.fromisoformat(f["fix_merged_or_closed"].replace("Z", "+00:00"))
        after = [t for t in TAGS if rel[t] > m]; fixed = after[0] if after else ""
    else:
        fixed = "v4.0.0"
    sb, sf = data[buggy][1].get(bid), data[fixed][1].get(bid) if fixed else None
    verdict = "NO_FIXED_RELEASE_DOWNLOADED" if not fixed else ("REPLAY_DIFFERENTIAL" if sb != sf else "NO_DIFFERENTIAL")
    test = e["test"] if isinstance(e["test"], list) else e["test"].split("\n")
    ann = re.search(r"--\s*expected:\s*\{(.*?)\},\s*actual:\s*\{(.*?)\}", test[-1])
    direction = "NO_ANNOTATION"
    if ann and fixed:
        ob, of = data[buggy][2].get(bid, {}), data[fixed][2].get(bid, {})
        ncol = (ob.get("rows", "").split("\n")[0].count("|") + 1) if ob.get("n") else (of.get("rows", "").split("\n")[0].count("|") + 1 if of.get("n") else 1)
        exp, act = parse_set(ann.group(1), ncol), parse_set(ann.group(2), ncol)
        rb, rf = rows_of(ob), rows_of(of)
        cb, cf = rb == act, rf == exp
        direction = "CONFIRMED" if (cb and cf) else ("BUGGY_ONLY" if cb else ("FIXED_ONLY" if cf else "NOT_CONFIRMED"))
    diff_final = [t for t in TAGS if data[t][1].get(bid) != data["v4.0.0"][1].get(bid)]
    rows.append(dict(id=bid, source_index=idx, oracle=e["oracle"], report_date=f["report_date"], fix_merged=f["fix_merged_or_closed"],
                     fix_base=f["fix_base"], buggy_release=buggy, fixed_release=fixed, verdict=verdict, direction=direction,
                     releases_differing_from_v4_0_0=" ".join(diff_final),
                     buggy_last_out=json.dumps(data[buggy][2].get(bid)), fixed_last_out=json.dumps(data[fixed][2].get(bid)) if fixed else ""))
w = csv.DictWriter(open(os.path.join(gt, "tidb_replay_results.csv"), "w", newline="", encoding="utf-8"), fieldnames=list(rows[0]), lineterminator="\n")
w.writeheader(); w.writerows(rows)
for r in rows: print(r["id"], r["oracle"], r["buggy_release"], "->", r["fixed_release"] or "-", r["verdict"], r["direction"])
print("verdicts:", dict(collections.Counter(r["verdict"] for r in rows)))
print("direction among REPLAY_DIFFERENTIAL:", dict(collections.Counter(r["direction"] for r in rows if r["verdict"] == "REPLAY_DIFFERENTIAL")))
print("REPLAY_DIFFERENTIAL non-PQS:", sum(1 for r in rows if r["verdict"] == "REPLAY_DIFFERENTIAL" and r["oracle"] != "PQS"))
print("CONFIRMED non-PQS:", sum(1 for r in rows if r["direction"] == "CONFIRMED" and r["verdict"] == "REPLAY_DIFFERENTIAL" and r["oracle"] != "PQS"))
# ---- POST-HOC sensitivity (added AFTER reading the pre-stated output above; reported separately, never merged into it) ----
# (a) numeric tokens compared as numbers ('0.0' == '0'); a result row whose cells are all NULL equals a reporter '{NULL}';
# (b) widest bracket: buggy candidate vs the newest downloaded release v4.0.0 (master fixes may reach release-4.0 after rc.1).
def nz(c):
    out = collections.Counter()
    for k, v in c.items():
        cells = []
        for x in k.split("|"):
            try: cells.append(repr(float(x)))
            except ValueError: cells.append(x)
        out["null" if all(x == "null" for x in cells) else "|".join(cells)] += v
    return out
print("POST-HOC sensitivity (not pre-registered):")
ph = []
for r in rows:
    idx = r["source_index"]; e = d[idx]; bid = r["id"]
    test = e["test"] if isinstance(e["test"], list) else e["test"].split("\n")
    ann = re.search(r"--\s*expected:\s*\{(.*?)\},\s*actual:\s*\{(.*?)\}", test[-1])
    for label, fx in (("pre-stated pair", r["fixed_release"]), ("widest pair", "v4.0.0")):
        b = r["buggy_release"]; diff = data[b][1].get(bid) != data[fx][1].get(bid)
        dirn = "NO_ANNOTATION"
        if ann:
            ob, of = data[b][2].get(bid, {}), data[fx][2].get(bid, {})
            ncol = max((o.get("rows", "").split("\n")[0].count("|") + 1) if o.get("n") else 1 for o in (ob, of))
            exp, act = nz(parse_set(ann.group(1), ncol)), nz(parse_set(ann.group(2), ncol))
            rb, rf = rows_of(ob), rows_of(of)
            ok_b = rb is not None and nz(rb) == act; ok_f = rf is not None and nz(rf) == exp
            dirn = "CONFIRMED" if (ok_b and ok_f) else ("BUGGY_ONLY" if ok_b else ("FIXED_ONLY" if ok_f else "NOT_CONFIRMED"))
        ph.append((label, bid, diff, dirn))
        print(f"  {label:15s} {bid} {b}->{fx} differential={diff} direction={dirn}")
for label in ("pre-stated pair", "widest pair"):
    s = [x for x in ph if x[0] == label]
    print(f"  {label}: differential={sum(x[2] for x in s)}  differential+CONFIRMED={sum(1 for x in s if x[2] and x[3] == 'CONFIRMED')}")
