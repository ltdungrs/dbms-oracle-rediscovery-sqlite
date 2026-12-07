# -*- coding: utf-8 -*-
"""Direction check of the replay differences (ground-truth VALIDATION only, not campaign data).
For each differing pair, the reporter's annotation in the bugs.json 'test' (the '-- ...' comment after a statement) is parsed
into a bug-observation predicate Pb and, when stated, a correct-result predicate Pc, and evaluated on the buggy-candidate and
fixed-candidate jar outcomes. Rules (fixed before looking at the counts):
  differing statements D = statements whose outcome differs between the two jars;
  DIFFERENT-CAUSE if a statement in D errors on either jar without an error annotation (feature/version mismatch);
  per annotated statement i in D: confirm_i = Pb(buggy) and (Pc(fixed) if Pc else not Pb(fixed));
                                  reverse_i = Pb(fixed) and (Pc(buggy) if Pc else not Pb(buggy));
  CONFIRMED  = some confirm_i, no reverse_i, and every statement in D annotated;
  REVERSED   = some reverse_i and no confirm_i;
  UNDETERMINED = no statement in D carries a parseable result annotation (none, or e.g. 'non-deterministic');
  DIFFERENT-CAUSE = otherwise (the difference is not the reported wrong result).
Value matching is exact on strings after normalisation (quotes/braces/whitespace stripped, NULL/empty -> null, row order
ignored); numeric re-formatting ('1.0' vs '1') counts as a difference because several reports are about exactly that.
usage: python -I direction_check.py GT_DIR BUGS_JSON"""
import collections, csv, json, os, re, sys

gt, bugs = sys.argv[1], json.load(open(sys.argv[2], encoding="utf-8"))
cand = {r["id"]: r for r in csv.DictReader(open(os.path.join(gt, "candidates.csv"), encoding="utf-8"))}
res = list(csv.DictReader(open(os.path.join(gt, "replay", "replay_results.csv"), encoding="utf-8")))

def load(jar):
    s = collections.defaultdict(list)
    for line in open(os.path.join(gt, "replay", "out", jar + ".jsonl"), encoding="utf-8"):
        if line.startswith("{"):
            o = json.loads(line)
            if "id" in o:
                s[o["id"]].append(o["out"])
    return s
JARS = {}
def outs(jar):
    if jar not in JARS:
        JARS[jar] = load(jar)
    return JARS[jar]

def cell(c):
    c = c.strip().strip("'\"").strip()
    return "null" if c.lower() in ("", "null") else c
def rowset(text, sep):
    rows = [r for r in text.split(sep)] if text != "" else []
    return sorted("|".join(cell(c) for c in r.split("|")) for r in rows)
EMPTY = re.compile(r"\bno rows?\b|not fetched|fetches no\b")
NONEMPTY = re.compile(r"\brows? (is|are) fetched|fetches (a )?rows?\b")
COUNT = re.compile(r"(\d+) rows (are|is) fetched")
NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}

def pred(text):
    """Return a predicate over one outcome dict, or None if the text states no checkable result."""
    t = text.strip().rstrip(".")
    tl = t.lower()
    if "non-deterministic" in tl or tl == "":
        return None
    if "failed" in tl or "error" in tl:
        return ("error", lambda o: o["kind"] == "error")
    m = COUNT.search(tl)
    if m:
        n = int(m.group(1)); return (f"count={n}", lambda o, n=n: o["kind"] == "rows" and len(rowset(o["rows"], "\n")) == n)
    if EMPTY.search(tl):
        return ("empty", lambda o: o["kind"] == "rows" and o["rows"] == "")
    if NONEMPTY.search(tl):
        return ("nonempty", lambda o: o["kind"] == "rows" and o["rows"] != "")
    v = t.strip().strip("{}").strip()
    alts = {tuple(rowset(v.replace(", ", ",").replace(",", "\n"), "\n")), tuple(rowset(v.replace(",", "|"), "\n"))}
    return (f"value={v!r}", lambda o, alts=alts: o["kind"] == "rows" and tuple(rowset(o["rows"], "\n")) in alts)

def annotate(comment):
    """(Pb, Pc, kind) from one '-- ...' comment."""
    c = comment.strip()
    cl = c.lower()
    m = re.search(r"only (\w+) rows? instead of all (\w+) rows?", cl)
    if m:
        b, f = NUM.get(m.group(1), m.group(1)), NUM.get(m.group(2), m.group(2))
        return pred(f"{b} rows are fetched"), pred(f"{f} rows are fetched"), "only-N-instead-of-M"
    m = re.search(r"computes (.+?) rather than (.+)$", c)
    if m:
        return pred(m.group(1)), pred(m.group(2)), "computes-X-rather-than-Y"
    exp = re.search(r"(?<!un)expected:\s*(.+?)(?:,\s*(?:actual|unexpected)\s*:|$)", c, re.I)
    act = re.search(r"(?:actual|unexpected)\s*:\s*(.+?)(?:,\s*expected\s*:|$)", c, re.I)
    if exp or act:
        return (pred(act.group(1)) if act else None), (pred(exp.group(1)) if exp else None), "expected/actual"
    return pred(c), None, "bare (reporter's observation on the buggy version)"

def classify(rid, eid, bj, fj):
    e = bugs[int(cand[rid]["source_index"])]
    test = e["test"] if isinstance(e["test"], list) else [e["test"]]
    stmts = [s.replace("\r", " ").replace("\n", " ").strip() for s in test if s and s.strip()]
    ob, of = outs(bj)[rid], outs(fj)[rid]
    ev, D, conf, rev, unann, err_unann, has_pred = [], [], [], [], [], [], False
    for i, s in enumerate(stmts):
        com = s.split("--", 1)[1] if "--" in s else None
        a = annotate(com) if com else (None, None, None)
        pb, pc = a[0], a[1]
        diff = ob[i] != of[i]
        short = lambda o: o["kind"] + ("" if o["kind"] == "ok" else ":" + (o.get("rows") or o.get("msg") or "").replace("\n", "/")[:60])
        line = f"s{i+1}{'*' if diff else ''} [{short(ob[i])} | {short(of[i])}]"
        if com:
            line += f" ann={com.strip()[:70]!r} Pb={pb[0] if pb else None} Pc={pc[0] if pc else None}"
        if diff:
            D.append(i + 1)
            if (ob[i]["kind"] == "error" or of[i]["kind"] == "error") and not (pb and pb[0] == "error"):
                err_unann.append(i + 1)
            if not com:
                unann.append(i + 1)
            elif pb:
                has_pred = True
                c_ = pb[1](ob[i]) and (pc[1](of[i]) if pc else not pb[1](of[i]))
                r_ = pb[1](of[i]) and (pc[1](ob[i]) if pc else not pb[1](ob[i]))
                if c_: conf.append(i + 1)
                if r_: rev.append(i + 1)
                line += f" confirm={c_} reverse={r_}"
        ev.append(line)
    if err_unann:
        v = "DIFFERENT-CAUSE"; why = f"error on differing stmt(s) {err_unann} (error outcome differs between the jars, e.g. unsupported syntax or changed message; not the reported result)"
    elif conf and not rev and not unann:
        v = "CONFIRMED"; why = f"buggy jar shows the reported result and fixed jar the correct one on stmt(s) {conf}"
    elif rev and not conf:
        v = "REVERSED"; why = f"fixed-candidate jar shows the reported wrong result on stmt(s) {rev}"
    elif not has_pred:
        v = "UNDETERMINED"; why = "no checkable result annotation on any differing statement"
    else:
        v = "DIFFERENT-CAUSE"; why = f"differing stmt(s) {D}: neither jar shows the reported wrong result (or mixed/unannotated diff {unann})"
    return dict(id=rid, dbms=e["dbms"], oracle=cand[rid]["oracle"], buggy_jar=bj.split("-")[-1], fixed_jar=fj.split("-")[-1],
                verdict=v, reason=why, differing_stmts=" ".join(map(str, D)), evidence=" || ".join(ev))

rows = []
for r in res:
    if r["dbms"] == "SQLite" and r["verdict"] == "REPLAY_DIFFERENTIAL":
        rows.append(classify(r["id"], None, "sqlite-jdbc-" + r["buggy_jar"], "sqlite-jdbc-" + r["fixed_jar"]))
    elif r["dbms"] == "DuckDB" and r["distinct_signatures_over_6_jars"] != "1":
        rows.append(classify(r["id"], None, "duckdb_jdbc-" + r["jars_differing_from_newest"].split()[0], "duckdb_jdbc-0.2.3"))
tests = collections.defaultdict(list)
for x in rows:
    e = bugs[int(cand[x["id"]]["source_index"])]
    tests[json.dumps(e["test"])].append(x["id"])
for x in rows:
    e = bugs[int(cand[x["id"]]["source_index"])]
    x["identical_test_as"] = " ".join(i for i in tests[json.dumps(e["test"])] if i != x["id"])
out = os.path.join(gt, "replay", "direction_check.csv")
w = csv.DictWriter(open(out, "w", newline="", encoding="utf-8"), fieldnames=list(rows[0]), lineterminator="\n")
w.writeheader(); w.writerows(rows)
for x in rows:
    print(f"{x['id']} {x['dbms']:6s} {x['oracle']:16s} {x['buggy_jar']}->{x['fixed_jar']} {x['verdict']:15s} {x['reason']}"
          + (f" [identical test: {x['identical_test_as']}]" if x["identical_test_as"] else ""))
print("rows:", collections.Counter(x["dbms"] for x in rows))
print("verdict by dbms:")
for k, n in sorted(collections.Counter((x["dbms"], x["verdict"]) for x in rows).items()):
    print(f"  {k[0]:7s} {k[1]:16s} {n}")
print("CONFIRMED by dbms x oracle:", dict(sorted(collections.Counter((x["dbms"], x["oracle"]) for x in rows if x["verdict"] == "CONFIRMED").items())))
sc = [x for x in rows if x["dbms"] == "SQLite" and x["verdict"] == "CONFIRMED" and x["oracle"] != "PQS"]
print("SQLite CONFIRMED non-PQS:", len(sc), dict(collections.Counter(x["oracle"] for x in sc)))
print("SQLite CONFIRMED non-PQS distinct tests:", len({json.dumps(bugs[int(cand[x['id']]['source_index'])]['test']) for x in sc}))
