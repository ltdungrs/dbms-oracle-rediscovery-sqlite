# -*- coding: utf-8 -*-
"""F41 DV4 P06 step 0: verify every full-study cell against its committed SHA256SUMS.txt BEFORE analysis.

Cells = the 27 cell_ids of raw/FULL_DV4_plan.json (raw/_quarantine*/ and raw/_aborted*/ are never opened; their run
folders are only counted from raw/FULL_DV4_quarantine.log and one os.listdir per folder level).
Per cell: every "<sha256> *<relpath>" line is re-hashed from the working tree, sequentially, one process.
Writes <out_dir>/checksum_verification.json (per cell: listed, ok, mismatch, missing, verdict) and prints a summary.
A cell with any mismatch/missing file gets verdict FAIL and is refused by compute_metrics.py.
usage: python -I full_dv4_verify_checksums.py <out_dir>
"""
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(os.path.dirname(HERE), "raw")


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(out_dir):
    t0 = time.time()
    plan = json.load(open(os.path.join(RAW, "FULL_DV4_plan.json"), encoding="utf-8"))
    res, nbytes = {}, 0
    for c in plan["cells"]:
        cid = c["cell_id"]
        cdir = os.path.join(RAW, cid)
        r = dict(listed=0, ok=0, mismatch=[], missing=[], cell_done=os.path.exists(os.path.join(cdir, "CELL_DONE")))
        sums = os.path.join(cdir, "SHA256SUMS.txt")
        if not os.path.exists(sums):
            r["verdict"] = "FAIL (no SHA256SUMS.txt)"
            res[cid] = r
            continue
        r["sha256sums_sha256"] = sha(sums)
        for ln in open(sums, encoding="utf-8"):
            ln = ln.rstrip("\n")
            if not ln:
                continue
            want, rel = ln.split(" ", 1)
            rel = rel.lstrip("*")
            p = os.path.join(cdir, rel)
            r["listed"] += 1
            if not os.path.exists(p):
                r["missing"].append(rel)
            elif sha(p) == want:
                r["ok"] += 1
                nbytes += os.path.getsize(p)
            else:
                r["mismatch"].append(rel)
        r["verdict"] = "PASS" if r["ok"] == r["listed"] and r["listed"] > 0 and r["cell_done"] else "FAIL"
        res[cid] = r
        print(f"{cid}: listed {r['listed']} ok {r['ok']} mismatch {len(r['mismatch'])} missing {len(r['missing'])} "
              f"CELL_DONE {r['cell_done']} -> {r['verdict']}", flush=True)
    excl = {}
    for d in sorted(os.listdir(RAW)):
        if d.startswith(("_quarantine", "_aborted")) and os.path.isdir(os.path.join(RAW, d)):
            n = 0
            for sub in os.listdir(os.path.join(RAW, d)):
                sp = os.path.join(RAW, d, sub)
                if os.path.isdir(sp):
                    n += sum(1 for x in os.listdir(sp) if x.startswith("seed_"))
            excl[d] = n
    qlog = os.path.join(RAW, "FULL_DV4_quarantine.log")
    qlines = sum(1 for ln in open(qlog, encoding="utf-8") if ln.strip()) if os.path.exists(qlog) else None
    npass = sum(r["verdict"] == "PASS" for r in res.values())
    out = dict(cells=res, cells_pass=npass, cells_total=len(res), bytes_hashed=nbytes,
               excluded_not_data=dict(folders=excl, n_folders=len(excl), seed_folders_direct=sum(excl.values()),
                                      quarantine_log_lines=qlines,
                                      note="_quarantine*/ and _aborted*/ are never read by the analysis; "
                                           "seed_folders_direct counts <folder>/<cell>/seed_* directories only"),
               wall_s=round(time.time() - t0, 1), cpu_s=round(time.process_time(), 1))
    os.makedirs(out_dir, exist_ok=True)
    json.dump(out, open(os.path.join(out_dir, "checksum_verification.json"), "w", encoding="utf-8", newline="\n"),
              indent=1)
    print(f"SUMMARY cells PASS {npass}/{len(res)} files listed {sum(r['listed'] for r in res.values())} "
          f"ok {sum(r['ok'] for r in res.values())} mismatch {sum(len(r['mismatch']) for r in res.values())} "
          f"missing {sum(len(r['missing']) for r in res.values())} bytes {nbytes}")
    print(f"EXCLUDED (not data) folders {len(excl)}: {excl}; quarantine log lines {qlines}")
    print(f"wall_s {out['wall_s']} cpu_s {out['cpu_s']}")
    return 0 if npass == len(res) else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
