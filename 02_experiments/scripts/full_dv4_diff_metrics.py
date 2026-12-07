# -*- coding: utf-8 -*-
"""F41 P06 round 2: prove that a relabelling changed no number.

usage: python -I full_dv4_diff_metrics.py <old_metrics.json> <new_metrics.json>
Compares the id sets and, per id, every field except the text fields label / formula / caveat (so value, numerator,
denominator, ci95, lo, hi, chi2, p_holm, se, decision, distributions, ... are all compared). Prints the differences.
"""
import json
import sys

TEXT = {"label", "formula", "caveat"}
old = json.load(open(sys.argv[1], encoding="utf-8"))["metrics"]
new = json.load(open(sys.argv[2], encoding="utf-8"))["metrics"]
only_old, only_new = sorted(set(old) - set(new)), sorted(set(new) - set(old))
diffs, compared = [], 0
for k in sorted(set(old) & set(new)):
    for f in sorted((set(old[k]) | set(new[k])) - TEXT):
        compared += 1
        if old[k].get(f, "<absent>") != new[k].get(f, "<absent>"):
            diffs.append((k, f, old[k].get(f, "<absent>"), new[k].get(f, "<absent>")))
labels = sum(old[k].get("label") != new[k].get("label") for k in set(old) & set(new))
for d in diffs:
    print("DIFF", *d)
print(f"ids old {len(old)} new {len(new)} only_old {len(only_old)} only_new {len(only_new)}")
print(f"fields compared {compared} (all except {sorted(TEXT)}); numeric/decision differences {len(diffs)}")
print(f"labels changed {labels}; caveat/formula text not compared")
sys.exit(1 if diffs or only_old or only_new else 0)
