# -*- coding: utf-8 -*-
"""F41 DV3 items 2 and 4: draw the 9 SQLite identity units, the 20 full-study seeds and the 3 mini-pilot cells from
the V1/V2 result (builds/validation_gates.json). Rules as written in DEVIATIONS.md DV3:
  units: admitted units after V2 merges, sorted by id, per bracket A (3.28.0), B (3.30.1), C (3.31.1) in that order;
         rng = numpy default_rng(41); a bracket with > 3 admitted units -> rng.choice(sorted, 3, replace=False); a
         bracket with <= 3 gives all of them (no draw); a shortfall is filled with the same rng from the not-yet-selected
         units of B, then A.
  seeds: fresh default_rng(41).integers(1, 2**31 - 1, size=20), published here before any run.
  mini-pilot: fresh default_rng(41): TLP-AGGREGATE unit = rng.choice(selected bracket-C units); then NoREC unit =
         rng.choice(remaining selected units); then TLP-WHERE unit = rng.choice(remaining selected units).
         (The order NoREC-before-TLP-WHERE of the two single draws is the worker's reading of "then NoREC and TLP-WHERE",
         stated here before the draw.) 10 runs per cell = the 10 DV1 pilot seeds, tau = 1,800 s.
Writes pilot/minipilot_r6_cells.json; stdout is the published draw.
"""
import json, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.dirname(HERE)
ROOT = os.path.dirname(EXP)
TOOLS = os.path.join(ROOT, "tools")


def main():
    g = json.load(open(os.path.join(EXP, "builds", "validation_gates.json"), encoding="utf-8"))
    adm = sorted(g["admitted_after_merge"])
    pairs = g["pairs"]
    tag_of = {u: pairs[u]["parent_build"].rsplit("_", 1)[1] for u in adm}
    br = {"A": "3.28.0", "B": "3.30.1", "C": "3.31.1"}
    per = {k: sorted(u for u in adm if tag_of[u] == v) for k, v in br.items()}
    print("admitted after V2 merges per bracket:", {k: len(v) for k, v in per.items()}, per)
    rng = np.random.default_rng(41)
    sel = {}
    for k in ("A", "B", "C"):
        sel[k] = sorted(rng.choice(per[k], 3, replace=False).tolist()) if len(per[k]) > 3 else list(per[k])
    short = 9 - sum(len(v) for v in sel.values())
    for k in ("B", "A"):
        if short <= 0:
            break
        rest = [u for u in per[k] if u not in sel[k]]
        take = min(short, len(rest))
        if take:
            extra = sorted(rng.choice(rest, take, replace=False).tolist())
            sel[k] = sorted(sel[k] + extra)
            short -= take
            print(f"shortfall fill from {k}: {extra}")
    units = [u for k in ("A", "B", "C") for u in sel[k]]
    print("selected units", len(units), sel, "unfilled shortfall", max(short, 0))
    seeds = np.random.default_rng(41).integers(1, 2 ** 31 - 1, size=20).tolist()
    print("full-study seeds (fresh default_rng(41)):", seeds)
    r2 = np.random.default_rng(41)
    agg = str(r2.choice(sel["C"])) if sel["C"] else None
    rem = sorted(u for u in units if u != agg)
    nor = str(r2.choice(rem))
    rem = sorted(u for u in rem if u != nor)
    whe = str(r2.choice(rem))
    pilot_seeds = json.load(open(os.path.join(EXP, "pilot", "pilot_cells.json"), encoding="utf-8"))["seeds"]
    cells = []
    for unit, oracle in ((nor, "NoREC"), (whe, "TLP-WHERE"), (agg, "TLP-AGGREGATE")):
        p = pairs[unit]
        tag = tag_of[unit]
        pb, fb = p["parent_build"][2:], p["fix_build"][2:]
        jar = os.path.join(TOOLS, "jdbc_nonative", f"sqlite-jdbc-{tag}-nonative.jar")
        cells.append(dict(bug_id=unit, oracle=oracle, buggy_jar=tag, fixed_jar=tag, sut_jar=jar, fixed_sut_jar=jar,
                          parent_build=pb, fix_build=fb, pair=p["pair"],
                          jvm_props=[f"-Dorg.sqlite.lib.path={os.path.join(TOOLS, 'builds', pb)}".replace("\\", "/"),
                                     "-Dorg.sqlite.lib.name=sqlitejdbc.dll"],
                          matcher_extra=["--buggy-lib", os.path.join(TOOLS, "builds", pb).replace("\\", "/"),
                                         "--fixed-lib", os.path.join(TOOLS, "builds", fb).replace("\\", "/")]))
        print(f"mini-pilot cell {oracle}: unit {unit} bracket {tag} SUT B(P)={pb} discriminator B(F)={fb}")
    print("mini-pilot seeds (the 10 DV1 pilot seeds):", pilot_seeds)
    json.dump(dict(rule="DEVIATIONS.md DV3 items 2 and 4", admitted=adm, selected=sel, full_study_seeds=seeds,
                   seeds=pilot_seeds, drawn=cells, tau_s=1800),
              open(os.path.join(EXP, "pilot", "minipilot_r6_cells.json"), "w", encoding="utf-8", newline="\n"), indent=1)


if __name__ == "__main__":
    sys.exit(main())
