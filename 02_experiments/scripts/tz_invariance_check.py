# -*- coding: utf-8 -*-
"""F41 release v1.1: the analysis path gives byte-identical outputs whatever the time zone of the analysing machine.

The zone is changed per child process with the TZ environment variable (POSIX form, which the C runtime honours on
Windows (UCRT), Linux and macOS): UTC = "UTC0", UTC+7 = "ICT-7", UTC-5 = "EST5". No system setting is touched.
Per zone, in this order (one child process at a time):
  1. probe    the child prints the UTC offset that Python sees (time.timezone and a naive datetime.astimezone()), so the
              table shows that TZ really took effect in the child.
  2. control  events counted over the 27 full-study cells by full_dv4_analyze.read_cell with (a) the v1.0 conversion
              datetime.strptime(...).astimezone().timestamp() patched in and (b) the v1.1 conversion as shipped.
              (a) must change with the zone, (b) must not: this shows the test can see the defect it is about.
  3. path     the commands of the release README into <work_dir>/<zone>/:
              compute_metrics.py all, build_tables.py, generate_figures.py
  4. hash     SHA256 of every file written in step 3 (stdout captures excluded).
Verdict PASS iff every file has the same SHA256 in all zones (and equals --reference <dir>, when given), the v1.1
event count is the same in all zones, and the probe shows three different offsets.
usage: python -I tz_invariance_check.py <work_dir> [--reference 03_derived/full_dv4] [--skip-control]
"""
import argparse
import ctypes
import hashlib
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.dirname(HERE)
F41 = os.path.dirname(EXP)
ZONES = [("UTC", "UTC0"), ("UTC+7", "ICT-7"), ("UTC-5", "EST5")]
INPUTS = ("checksum_verification.json", "m6_paper_provenance.json")
PROBE = ("import time, datetime as dt, os; d = dt.datetime(2026, 12, 6, 5, 13, 3).astimezone(); "
         "print(os.environ.get('TZ'), -time.timezone / 3600, d.utcoffset().total_seconds() / 3600)")
CONTROL = r"""
import datetime as dt, glob, json, os, sys
sys.path.insert(0, sys.argv[1])
import full_dv4_analyze as fda, pilot_analyze as pa
cells = sorted(d for d in glob.glob(os.path.join(os.path.dirname(sys.argv[1]), "raw", "FULL_DV4_*")) if os.path.isdir(d))
def count():
    return sum(sum(fda.read_cell(c, False)["e"]) for c in cells)
new = count()
pa.local_epoch = lambda ts: dt.datetime.strptime(ts, "%Y/%m/%d %H:%M:%S").astimezone().timestamp()
print(json.dumps(dict(cells=len(cells), events_v1_0_conversion=count(), events_v1_1_conversion=new)))
"""


def below_normal():
    try:
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        k.SetPriorityClass(k.GetCurrentProcess(), 0x4000)
    except Exception:
        try:
            os.nice(5)
        except Exception:
            pass


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def tree(d):
    out = {}
    for root, _, files in os.walk(d):
        for f in files:
            rel = os.path.relpath(os.path.join(root, f), d).replace(os.sep, "/")
            if not rel.startswith("_stdout") and not rel.startswith("logs/"):
                out[rel] = sha(os.path.join(root, f))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("work_dir")
    ap.add_argument("--reference")
    ap.add_argument("--skip-control", action="store_true")
    a = ap.parse_args()
    below_normal()
    work = os.path.abspath(a.work_dir)
    ref_dir = os.path.abspath(a.reference) if a.reference else os.path.join(F41, "03_derived", "full_dv4")
    py = [sys.executable, "-I"]
    probes, controls, trees, ok = {}, {}, {}, True
    for name, tz in ZONES:
        env = dict(os.environ, TZ=tz, OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
        out = os.path.join(work, name.replace("+", "plus").replace("-", "minus"))
        shutil.rmtree(out, ignore_errors=True)
        os.makedirs(out)
        for f in INPUTS:
            shutil.copy(os.path.join(ref_dir, f), out)
        probes[name] = subprocess.run(py + ["-c", PROBE], env=env, capture_output=True, text=True).stdout.split()
        print(f"[{name}] TZ={tz} | child sees: TZ {probes[name][0]}, time.timezone offset {probes[name][1]} h, "
              f"naive astimezone offset {probes[name][2]} h", flush=True)
        if not a.skip_control:
            r = subprocess.run(py + ["-c", CONTROL, HERE], env=env, capture_output=True, text=True)
            if r.returncode:
                print(r.stderr[-2000:])
                return 2
            controls[name] = json.loads(r.stdout.strip().splitlines()[-1])
            print(f"[{name}] control over {controls[name]['cells']} cells: events with the v1.0 conversion "
                  f"{controls[name]['events_v1_0_conversion']} | with the v1.1 conversion "
                  f"{controls[name]['events_v1_1_conversion']}", flush=True)
        for step, argv in (("compute_metrics", ["compute_metrics.py", "all", out]),
                           ("build_tables", ["build_tables.py", out]),
                           ("generate_figures", ["generate_figures.py", out])):
            r = subprocess.run(py + [os.path.join(HERE, argv[0])] + argv[1:], env=env, capture_output=True, text=True)
            with open(os.path.join(out, f"_stdout_{step}.txt"), "w", encoding="utf-8", newline="\n") as f:
                f.write(r.stdout + ("\n[stderr]\n" + r.stderr if r.stderr.strip() else ""))
            print(f"[{name}] {' '.join(argv[:2] if step == 'compute_metrics' else argv[:1])} rc {r.returncode}",
                  flush=True)
            if r.returncode:
                print(r.stderr[-2000:])
                return 2
        trees[name] = tree(out)
    names = [n for n, _ in ZONES]
    files = sorted(set().union(*[set(t) for t in trees.values()]))
    ref = tree(ref_dir) if a.reference else None
    print("\nfile | " + " | ".join("sha256 " + n for n in names) + " | identical across zones" +
          (" | equals reference" if ref else ""))
    n_same = n_ref = 0
    for f in files:
        hs = [trees[n].get(f, "MISSING") for n in names]
        same = len(set(hs)) == 1
        n_same += same
        line = f"{f} | " + " | ".join(hs) + f" | {'yes' if same else 'NO'}"
        if ref is not None:
            eq = same and ref.get(f) == hs[0]
            n_ref += eq
            line += f" | {'yes' if eq else 'NO'}"
        print(line)
    offs = {probes[n][1] for n in names}
    print(f"\nfiles written per zone: {len(files)} | identical across the {len(names)} zones: {n_same}"
          + (f" | equal to the reference {os.path.relpath(ref_dir, F41).replace(os.sep, '/')}: {n_ref}" if ref else ""))
    if ref is not None:
        extra = sorted(set(ref) - set(files))
        print("files of the reference not written by the path:", extra)
    print("distinct offsets seen by the children:", sorted(offs, key=float))
    ok = n_same == len(files) and len(offs) == len(names) and (ref is None or n_ref == len(files))
    if controls:
        v10 = [controls[n]["events_v1_0_conversion"] for n in names]
        v11 = [controls[n]["events_v1_1_conversion"] for n in names]
        print("control, events with the v1.0 conversion per zone:", dict(zip(names, v10)),
              "| with the v1.1 conversion:", dict(zip(names, v11)))
        ok = ok and len(set(v11)) == 1 and len(set(v10)) > 1
    print("TZ_INVARIANCE", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
