# -*- coding: utf-8 -*-
"""F41 pilot step-2 cell draw (DEVIATIONS.md DV1). Deterministic; reads only ground_truth/replay/direction_check.csv.

Universe: SQLite bug-versions with direction verdict CONFIRMED and oracle != PQS; tests flagged identical_test_as with
an already-kept id are collapsed (the lower id is kept). Oracles (frozen in run_campaign.ORACLE_ARGS for sqlite3, PQS
excluded by the prereg): NoREC, TLP-AGGREGATE, TLP-WHERE. Cells sorted by (bug id, oracle); draw =
numpy default_rng(41).choice(n_cells, 3, replace=False) in draw order. Seeds = numpy default_rng(41).integers(1, 2**31 - 1,
size=10) (separate generator instance), paired across cells.
"""
import csv
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
CSV = os.path.join(HERE, "..", "ground_truth", "replay", "direction_check.csv")
ORACLES = ["NoREC", "TLP-AGGREGATE", "TLP-WHERE"]


def main():
    rows = list(csv.DictReader(open(CSV, encoding="utf-8")))
    sel = sorted((r for r in rows if r["dbms"] == "SQLite" and r["verdict"] == "CONFIRMED" and r["oracle"] != "PQS"),
                 key=lambda r: r["id"])
    kept, dropped = [], []
    for r in sel:
        twin = r["identical_test_as"].strip()
        if twin and any(k["id"] == twin for k in kept):
            dropped.append((r["id"], twin))
            continue
        kept.append(r)
    print(f"confirmed non-PQS SQLite pairs: {len(sel)}; distinct bug-versions kept: {len(kept)}; collapsed: {dropped}")
    by_oracle = {}
    for r in kept:
        by_oracle[r["oracle"]] = by_oracle.get(r["oracle"], 0) + 1
    print("kept by reporting oracle:", by_oracle)
    cells = [dict(bug_id=r["id"], reporting_oracle=r["oracle"], buggy_jar=r["buggy_jar"], fixed_jar=r["fixed_jar"],
                  oracle=o) for r in kept for o in ORACLES]
    idx = np.random.default_rng(41).choice(len(cells), size=3, replace=False)
    drawn = [dict(cells[int(i)], cell_index=int(i)) for i in idx]
    seeds = [int(s) for s in np.random.default_rng(41).integers(1, 2 ** 31 - 1, size=10)]
    print(f"cells in universe: {len(cells)}; drawn indices: {[int(i) for i in idx]}")
    for d in drawn:
        print("  ", json.dumps(d))
    print("seeds:", seeds)
    if len(sys.argv) > 1:
        json.dump(dict(universe_n=len(cells), kept_bug_versions=[r["id"] for r in kept], collapsed=dropped,
                       drawn=drawn, seeds=seeds, numpy=np.__version__), open(sys.argv[1], "w", encoding="utf-8"),
                  indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
