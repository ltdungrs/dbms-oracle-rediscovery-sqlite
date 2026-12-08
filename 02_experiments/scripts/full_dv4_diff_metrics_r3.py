# -*- coding: utf-8 -*-
"""F41 round 3 (release v1.1): machine diff of metrics.json, old -> new.

usage: python -I full_dv4_diff_metrics_r3.py <old_metrics.json> <new_metrics.json>
Prints: meta differences; ids only in one file; per field name the number of ids where the field was ADDED or
REMOVED; every CHANGED value of a field present on both sides (numbers with new - old; text fields label / formula /
caveat counted and listed once per distinct old -> new pair); and a consistency check of every unrounded companion
field <f>_raw against its rounded field <f> (the rounded value must be the unrounded one, rounded once).
Exit code 1 iff an id was added/removed, a non-text field present on both sides changed, or a companion check fails.
"""
import json
import math
import sys

TEXT = {"label", "formula", "caveat"}
O = json.load(open(sys.argv[1], encoding="utf-8"))
N = json.load(open(sys.argv[2], encoding="utf-8"))
old, new = O["metrics"], N["metrics"]

print("== meta")
for k in sorted(set(O.get("meta", {})) | set(N.get("meta", {}))):
    a, b = O.get("meta", {}).get(k, "<absent>"), N.get("meta", {}).get(k, "<absent>")
    if a != b:
        print(f"META {k}: {a!r} -> {b!r}")

only_old, only_new = sorted(set(old) - set(new)), sorted(set(new) - set(old))
print("== ids")
print(f"ids old {len(old)} new {len(new)} only_old {only_old} only_new {only_new}")

added, removed, changed, text_changed, compared = {}, {}, [], {}, 0
for k in sorted(set(old) & set(new)):
    for f in sorted(set(old[k]) | set(new[k])):
        if f not in old[k]:
            added[f] = added.get(f, 0) + 1
        elif f not in new[k]:
            removed[f] = removed.get(f, 0) + 1
        else:
            compared += 1
            if old[k][f] != new[k][f]:
                if f in TEXT:
                    text_changed.setdefault((f, str(old[k][f]), str(new[k][f])), []).append(k)
                else:
                    changed.append((k, f, old[k][f], new[k][f]))
print("== fields")
print("fields added (field: number of ids):", dict(sorted(added.items())))
print("fields removed (field: number of ids):", dict(sorted(removed.items())))
print(f"fields present on both sides compared: {compared}")
for k, f, a, b in changed:
    num = isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool)
    print(f"CHANGED {k} #{f}: {a!r} -> {b!r}" + (f" (new - old = {b - a!r})" if num else ""))
print(f"non-text fields changed: {len(changed)}")
for (f, a, b), ks in sorted(text_changed.items()):
    print(f"TEXT {f} on {len(ks)} ids (first {ks[0]}): {a!r} -> {b!r}")
print(f"text fields changed: {sum(len(v) for v in text_changed.values())} ids x field, "
      f"{len(text_changed)} distinct old -> new pairs")


def once(raw, rounded):
    """True iff `rounded` is `raw` rounded once: to n decimals (n = decimals of the repr of rounded, tried 0..6)
    or to 4 significant digits (the %.4g form used for p-values)."""
    if isinstance(raw, (list, tuple)):
        return len(raw) == len(rounded) and all(once(x, y) for x, y in zip(raw, rounded))
    if isinstance(raw, dict):
        return set(raw) == set(rounded) and all(once(raw[x], rounded[x]) for x in raw)
    if raw is None or rounded is None:
        return raw is None and rounded is None
    if isinstance(rounded, str) or isinstance(raw, str):
        return raw == rounded
    if isinstance(raw, float) and math.isnan(raw):
        return isinstance(rounded, float) and math.isnan(rounded)
    return any(round(raw, n) == rounded for n in range(0, 7)) or float(f"{raw:.4g}") == rounded


print("== unrounded companions (<f>_raw vs <f>)")
n_pairs, bad = 0, []
for k, m in sorted(new.items()):
    for f in sorted(m):
        if f.endswith("_raw"):
            n_pairs += 1
            if f[:-4] not in m or not once(m[f], m[f[:-4]]):
                bad.append((k, f, m[f], m.get(f[:-4], "<absent>")))
for b in bad:
    print("COMPANION MISMATCH", *b)
print(f"companion pairs checked {n_pairs}; mismatches {len(bad)}")
fail = bool(only_old or only_new or changed or bad)
print("DIFF_R3", "differences in pre-existing non-text fields or ids: YES" if (only_old or only_new or changed) else
      "no id added/removed and no pre-existing non-text field changed", "| companions",
      "FAIL" if bad else "consistent")
sys.exit(1 if fail else 0)
