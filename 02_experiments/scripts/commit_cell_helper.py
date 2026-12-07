# -*- coding: utf-8 -*-
"""F41 DV4: commit one finished cell (CELL_DONE present) with the fixed full_driver.commit_cell (pathspec files, one
atomic `git commit --only`, SHA256SUMS from the staged index, unstage on failure). For cells whose in-driver commit
failed (2026-12-02: WinError 206 on cell 1). Logs to raw/FULL_DV4_driver.log with prefix HELPER.
usage: python -I commit_cell_helper.py <cell_id> [--check-only]
--check-only: verify the existing SHA256SUMS.txt against the working-tree bytes and report size stats; no git writes."""
import glob
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import full_driver as fd  # noqa: E402

MAX_BLOB_WARN = 50 * 10 ** 6


def check(raw_run):
    sums = os.path.join(raw_run, "SHA256SUMS.txt")
    bad, n = [], 0
    if os.path.exists(sums):
        for ln in open(sums, encoding="utf-8"):
            h, r = ln.rstrip("\n").split(" *", 1)
            n += 1
            p = os.path.join(raw_run, r)
            if not os.path.exists(p) or hashlib.sha256(open(p, "rb").read()).hexdigest() != h:
                bad.append(r)
    files = [p for p in glob.glob(os.path.join(raw_run, "**", "*"), recursive=True) if os.path.isfile(p)
             and "databases" not in p.replace("\\", "/").split("/") and not p.endswith(("-cur.log", ".tmp"))]
    sizes = sorted((os.path.getsize(p), os.path.relpath(p, raw_run)) for p in files)
    return dict(sha256sums_lines=n, sha256sums_mismatch=len(bad), mismatch_examples=bad[:5],
                commit_candidate_files=len(files), commit_candidate_bytes=sum(s for s, _ in sizes),
                largest=sizes[-3:], over_warn=[x for x in sizes if x[0] > MAX_BLOB_WARN])


def main():
    cid = sys.argv[1]
    raw_run = os.path.join(fd.EXP, "raw", cid)
    if not os.path.exists(os.path.join(raw_run, "CELL_DONE")):
        raise SystemExit(f"{cid}: no CELL_DONE, refusing")
    rep = check(raw_run)
    print(json.dumps(rep, indent=1))
    if "--check-only" in sys.argv:
        return 0
    if rep["over_warn"]:
        raise SystemExit("file over 50 MB: follow the oversize rule (gitignore, keep on disk) before committing")
    fd._LOG["path"] = os.path.join(fd.EXP, "raw", f"{fd.TAG}_driver.log")
    log = lambda m: fd.dlog("HELPER " + m)  # noqa: E731
    cell = json.load(open(os.path.join(raw_run, "plan.json"), encoding="utf-8"))["full_cell"]
    res = [json.load(open(p, encoding="utf-8")) for p in glob.glob(os.path.join(raw_run, "*", "*", "seed_*", "DONE"))]
    n_ev = sum(1 for r in res if r.get("stop_reason") == "matched_rediscovery")
    n_fl = sum(1 for r in res if r.get("flag") is True)
    msg = (f"specs_learning/F41: DV4 full-study cell {cell['order']}/27 {cell['unit']} x {cell['oracle']} "
           f"(SUT B(P)={cell['parent_build'][:8]}, discriminator B(F)={cell['fix_build'][:8]}, 20 runs x tau "
           f"1800 s, {len(res)} run folders, matched stops {n_ev}, throughput-flagged {n_fl}); "
           f"SHA256SUMS from staged index; DBs and -cur.log local-only; committed by commit_cell_helper.py after the "
           f"in-driver commit failed (WinError 206)\n\n{fd.CO_AUTHOR}\n")
    sha = fd.commit_cell(raw_run, msg, log)
    print("commit", sha)
    return 0 if sha else 2


if __name__ == "__main__":
    sys.exit(main())
