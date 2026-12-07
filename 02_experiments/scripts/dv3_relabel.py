# -*- coding: utf-8 -*-
"""F41 DV3 item 1.3 "Relabel of the existing pilot logs" - RE-ANALYSIS ONLY (instrument validation, NOT campaign data,
never pooled). Every judged pilot log (DV1 verdict MATCHED or NOT_FIXED in its events.jsonl) is replayed with the
unchanged DV1 matcher rules (sqlancer_matcher.parse_log / replay / violates) on every V1/V2-admitted pair of its
bracket: pair j confirms iff the logged oracle violation shows on B(P_j) and not on B(F_j).
(i)-label = the one confirming unit, "other" (none) or "multi" (> 1). Reported: share of pilot first events (first
MATCHED log of a run, DV1 event) attributed to the cell's own unit. Descriptive, no threshold.

usage: python -I dv3_relabel.py  -> 03_derived/pilot_r6/relabel_pilot.csv, relabel_pilot.json (stdout = summary)
"""
import csv, glob, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.dirname(HERE)
ROOT = os.path.dirname(EXP)
sys.path.insert(0, HERE)
import sqlancer_matcher as sm  # noqa: E402

TOOLS = os.path.join(ROOT, "tools")
JAVA = os.path.join(TOOLS, "jdk", "jdk-21.0.13.1+2", "bin", "java.exe")
CLASSES = os.path.join(TOOLS, "matcher_classes")
OUT = os.path.join(ROOT, "03_derived", "pilot_r6")
CELLS = {"c1": ("sqlb-0198-457edffc5a", "3.30.1"), "c2": ("sqlb-0309-0963392c57", "3.31.1"),
         "c3": ("sqlb-0257-3fad4d5efb", "3.30.1")}
CPUS = [8, 9, 10, 11]


def lib(build_label):
    return os.path.join(TOOLS, "builds", build_label[2:]).replace("\\", "/")


def pair_confirms(log_path, tag, pair):
    setup, info = sm.parse_log(log_path)
    jar = os.path.join(TOOLS, "jdbc_nonative", f"sqlite-jdbc-{tag}-nonative.jar")
    rb = sm.replay(JAVA, CLASSES, jar, setup, info["queries"], CPUS, 120, lib(pair["parent_build"]))
    rb["_q"] = info["queries"]
    vb = sm.violates(info["kind"], rb)
    if not vb:
        return False, vb, None
    rf = sm.replay(JAVA, CLASSES, jar, setup, info["queries"], CPUS, 120, lib(pair["fix_build"]))
    rf["_q"] = info["queries"]
    vf = sm.violates(info["kind"], rf)
    return vf is False, vb, vf


def main():
    gates = json.load(open(os.path.join(EXP, "builds", "validation_gates.json"), encoding="utf-8"))
    admitted = set(gates["admitted_after_merge"])
    pairs = {u: p for u, p in gates["pairs"].items() if u in admitted}
    os.makedirs(OUT, exist_ok=True)
    rows = []
    for ck, (own, tag) in CELLS.items():
        bpairs = {u: p for u, p in pairs.items() if p["parent_build"].endswith("_" + tag)}
        for seed_dir in sorted(glob.glob(os.path.join(EXP, "raw", f"PILOT_20261202_{ck}_*", "*", "*", "seed_*"))):
            evp = os.path.join(seed_dir, "events.jsonl")
            if not os.path.exists(evp):
                continue
            evs = [json.loads(x) for x in open(evp, encoding="utf-8") if x.strip()]
            first = next((e["bug_log"] for e in evs if e["matcher"] == "MATCHED"), None)
            for e in evs:
                if e["matcher"] not in ("MATCHED", "NOT_FIXED"):
                    continue
                lp = os.path.join(seed_dir, e["bug_log"])
                conf = []
                detail = {}
                for u, p in sorted(bpairs.items()):
                    c, vb, vf = pair_confirms(lp, tag, p)
                    detail[u] = dict(parent_violation=vb, fix_violation=vf, confirms=c)
                    if c:
                        conf.append(u)
                lab = conf[0] if len(conf) == 1 else ("other" if not conf else "multi")
                rows.append(dict(cell=ck, own_unit=own, own_admitted=own in admitted, bracket_tag=tag,
                                 seed=os.path.basename(seed_dir)[5:], bug_log=e["bug_log"], dv1_verdict=e["matcher"],
                                 t_s=round(e["t_monotonic"], 1), is_first_event=(e["bug_log"] == first),
                                 i_label=lab, confirming_units=" ".join(conf), pairs_checked=len(bpairs)))
                print(ck, rows[-1]["seed"], e["bug_log"], e["matcher"], "first" if rows[-1]["is_first_event"] else "",
                      "->", lab, flush=True)
    with open(os.path.join(OUT, "relabel_pilot.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    summ = {}
    for ck, (own, tag) in CELLS.items():
        r = [x for x in rows if x["cell"] == ck]
        fe = [x for x in r if x["is_first_event"]]
        summ[ck] = dict(own_unit=own, own_admitted=own in admitted, judged_logs=len(r),
                        labels={k: sum(1 for x in r if x["i_label"] == k) for k in sorted({x["i_label"] for x in r})},
                        first_events=len(fe), first_events_own_unit=sum(1 for x in fe if x["i_label"] == own))
        print(f"{ck} own {own} (admitted={own in admitted}): judged logs {len(r)}, labels {summ[ck]['labels']}, "
              f"first events {len(fe)}, attributed to own unit {summ[ck]['first_events_own_unit']}/{len(fe)}")
    tot = sum(s["judged_logs"] for s in summ.values())
    fe = sum(s["first_events"] for s in summ.values())
    fo = sum(s["first_events_own_unit"] for s in summ.values())
    print(f"total judged logs {tot}; first events {fe}; attributed to own unit {fo}/{fe} = {fo / fe if fe else float('nan'):.3f}")
    json.dump(dict(label="RE-ANALYSIS ONLY: instrument validation of existing pilot logs; not campaign data; never pooled",
                   per_cell=summ, total_judged=tot, first_events=fe, first_events_own=fo),
              open(os.path.join(OUT, "relabel_pilot.json"), "w", encoding="utf-8", newline="\n"), indent=1)


if __name__ == "__main__":
    sys.exit(main())
