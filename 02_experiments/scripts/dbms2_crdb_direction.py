# -*- coding: utf-8 -*-
"""F41 DV2 item 3 (ground-truth validation only, NOT campaign data): CockroachDB replay comparison + direction check.
The value normalisation and annotation predicates (cell, rowset, EMPTY/NONEMPTY/COUNT/NUM, pred, annotate) are loaded
VERBATIM from scripts/direction_check.py (source slice 'def cell(' .. 'def classify(', executed unchanged); the verdict rules
below repeat direction_check.classify line for line, reading outcomes from out/crdb/<release>/<id>.jsonl instead of jar files.
REPLAY_DIFFERENTIAL = per-statement outcome list differs between the pre-stated buggy and fixed release.
usage: python -I dbms2_crdb_direction.py GT_DBMS2_DIR BUGS_JSON"""
import collections, csv, json, os, re, sys

gt, bugs = sys.argv[1], json.load(open(sys.argv[2], encoding="utf-8"))
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "direction_check.py"), encoding="utf-8").read()
exec(src[src.index("def cell(c):"):src.index("def classify(")])

def outs(rel, bid):
    o, hdr, tail = {}, None, None
    for line in open(os.path.join(gt, "out", "crdb", rel, bid + ".jsonl"), encoding="utf-8"):
        if line.startswith("[lowprio]"): tail = line.strip(); continue
        if not line.startswith("{"): continue
        j = json.loads(line)
        if "engine_version" in j: hdr = j; continue
        if j["stmt"] >= 1: o[j["stmt"]] = j["out"]
    return [o[k] for k in sorted(o)], hdr, tail

rows = []
for p in csv.DictReader(open(os.path.join(gt, "crdb_pairs_prestated.csv"), encoding="utf-8")):
    idx = int(p["source_index"]); bid = f"cockroachdb-{idx:04d}"; e = bugs[idx]
    test = e["test"] if isinstance(e["test"], list) else [e["test"]]
    stmts = [s.replace("\r", " ").replace("\n", " ").strip() for s in test if s and s.strip()]
    ob, hb, tb = outs(p["buggy_release"], bid); of, hf, tf = outs(p["fixed_release"], bid)
    assert len(ob) == len(of) == len(stmts), (bid, len(ob), len(of), len(stmts))
    differential = ob != of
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
    if not differential:
        v, why = "NO_DIFFERENTIAL", "identical outcome on buggy and fixed release"
    elif err_unann:
        v = "DIFFERENT-CAUSE"; why = f"error on differing stmt(s) {err_unann} (error outcome differs between the releases; not the reported result)"
    elif conf and not rev and not unann:
        v = "CONFIRMED"; why = f"buggy release shows the reported result and fixed release the correct one on stmt(s) {conf}"
    elif rev and not conf:
        v = "REVERSED"; why = f"fixed-candidate release shows the reported wrong result on stmt(s) {rev}"
    elif not has_pred:
        v = "UNDETERMINED"; why = "no checkable result annotation on any differing statement"
    else:
        v = "DIFFERENT-CAUSE"; why = f"differing stmt(s) {D}: neither release shows the reported wrong result (or mixed/unannotated diff {unann})"
    rows.append(dict(id=bid, source_index=idx, oracle=e["oracle"], buggy_release=p["buggy_release"], fixed_release=p["fixed_release"],
                     buggy_engine=(hb or {}).get("engine_version", ""), fixed_engine=(hf or {}).get("engine_version", ""),
                     verdict=v, reason=why, differing_stmts=" ".join(map(str, D)), evidence=" || ".join(ev)))
tests = collections.defaultdict(list)
for x in rows:
    tests[json.dumps(bugs[x["source_index"]]["test"])].append(x["id"])
for x in rows:
    x["identical_test_as"] = " ".join(i for i in tests[json.dumps(bugs[x["source_index"]]["test"])] if i != x["id"])
w = csv.DictWriter(open(os.path.join(gt, "crdb_direction_check.csv"), "w", newline="", encoding="utf-8"), fieldnames=list(rows[0]), lineterminator="\n")
w.writeheader(); w.writerows(rows)
for x in rows:
    print(f"{x['id']} {x['oracle']:16s} {x['buggy_release']}->{x['fixed_release']} {x['verdict']:15s} {x['reason']}")
    print("    ", x["evidence"][:400])
print("verdicts:", dict(collections.Counter(x["verdict"] for x in rows)))
nc = [x for x in rows if x["verdict"] == "CONFIRMED" and x["oracle"] != "PQS"]
print("CockroachDB CONFIRMED non-PQS:", len(nc), dict(collections.Counter(x["oracle"] for x in nc)))
print("CockroachDB CONFIRMED non-PQS distinct tests:", len({json.dumps(bugs[x['source_index']]['test']) for x in nc}))
print("GO rule (DV2 item 4, >= 6 distinct):", "MET" if len({json.dumps(bugs[x['source_index']]['test']) for x in nc}) >= 6 else "NOT MET")
