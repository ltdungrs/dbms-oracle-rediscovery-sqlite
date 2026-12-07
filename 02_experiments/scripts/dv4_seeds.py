# -*- coding: utf-8 -*-
"""F41 DV4 item 2 (M8): fresh full-study seed list, disjoint from every seed already used or published.
Rule: rng = numpy.random.default_rng(MASTER); draw rng.integers(1, 2**31 - 1) one at a time; skip a value if it is in
FORBIDDEN or already kept; stop at 20. FORBIDDEN = every 'seed' in any cmd.json under raw/, smoke/, pilot/ (incl. aborted
partials) + the DV1 pilot list + the DV3 full-study list (pilot/minipilot_r6_cells.json). Asserts disjointness."""
import json, os, sys
import numpy as np

MASTER = 20261202
N = 20
HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.dirname(HERE)


def used_seeds():
    s = set()
    n_files = 0
    for top in ("raw", "smoke", "pilot"):
        for root, dirs, files in os.walk(os.path.join(EXP, top)):
            dirs[:] = [d for d in dirs if d not in ("databases",)]
            if "cmd.json" in files:
                n_files += 1
                with open(os.path.join(root, "cmd.json"), encoding="utf-8") as f:
                    c = json.load(f)
                s.add(int(c["cell"]["seed"]))
    return s, n_files


def main():
    from_cmd, n_files = used_seeds()
    dv1 = {1426227163, 2049023890, 1779849301, 1649121606, 1520472979, 270520119, 545861647, 1775943390, 717035210,
           1823368392}
    with open(os.path.join(EXP, "pilot", "minipilot_r6_cells.json"), encoding="utf-8") as f:
        dv3_full = set(int(x) for x in json.load(f)["full_study_seeds"])
    forbidden = from_cmd | dv1 | dv3_full
    rng = np.random.default_rng(MASTER)
    kept, skipped = [], []
    while len(kept) < N:
        v = int(rng.integers(1, 2**31 - 1))
        if v in forbidden or v in kept:
            skipped.append(v)
            continue
        kept.append(v)
    assert len(set(kept)) == N
    assert not (set(kept) & forbidden), "overlap with a used/published seed"
    print("numpy", np.__version__, "master", MASTER)
    print("cmd.json files scanned", n_files, "distinct seeds in them", len(from_cmd), sorted(from_cmd))
    print("forbidden total", len(forbidden), "(cmd.json + DV1 10 + DV3 full-study 20, union)")
    print("skipped draws", len(skipped), skipped)
    print("full-study seeds DV4 (paired across oracles and units, run order index 1..20):", kept)
    print("overlap with forbidden", len(set(kept) & forbidden))
    with open(os.path.join(EXP, "dv4", "full_study_seeds_dv4.json"), "w", encoding="utf-8") as f:
        json.dump(dict(rule=__doc__.strip(), master=MASTER, numpy=np.__version__, seeds=kept,
                       forbidden=sorted(forbidden)), f, indent=1)


if __name__ == "__main__":
    sys.exit(main())
