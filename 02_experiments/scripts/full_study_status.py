# -*- coding: utf-8 -*-
"""F41 DV4 full-study status (read-only): runs DONE / quarantined / remaining per cell, flags, re-runs, last driver
event time, free RAM, free disk, AC power, and whether the driver PID is alive.
usage: python -I full_study_status.py [--json]"""
import ctypes
import glob
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(os.path.dirname(HERE), "raw")
TAG = "FULL_DV4"


class MSX(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


class SPS(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte), ("BatteryLifePercent", ctypes.c_byte),
                ("SystemStatusFlag", ctypes.c_byte), ("BatteryLifeTime", ctypes.c_ulong),
                ("BatteryFullLifeTime", ctypes.c_ulong)]


def free_ram_gb():
    m = MSX()
    m.dwLength = ctypes.sizeof(MSX)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.ullAvailPhys / 2 ** 30


def ac_line():
    s = SPS()
    ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s))
    return int(s.ACLineStatus)


def pid_alive(pid):
    r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True, text=True)
    return str(pid) in r.stdout


def sqlancer_jvms():
    ps = ("(Get-CimInstance Win32_Process -Filter \"Name='java.exe'\" | Where-Object { $_.CommandLine -like "
          f"'*sqlancer.Main*{TAG}*' -or $_.CommandLine -like '*{TAG}*sqlancer.Main*' }} | Measure-Object).Count")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=120)
    return r.stdout.strip()


def main():
    plan = json.load(open(os.path.join(RAW, f"{TAG}_plan.json"), encoding="utf-8"))
    n_seeds = len(plan["seeds"])
    cells, tot = [], dict(done=0, quarantined=0, remaining=0, reruns_done=0, flagged=0, cells_done=0, running=0)
    qcount = {}
    for q in glob.glob(os.path.join(RAW, "_quarantine_*", f"{TAG}_*", "seed_*")):
        cid = os.path.basename(os.path.dirname(q))
        qcount[cid] = qcount.get(cid, 0) + 1
    for c in plan["cells"]:
        raw = os.path.join(RAW, c["cell_id"])
        done = rer = fl = running = 0
        for d in glob.glob(os.path.join(raw, "*", "*", "seed_*")):
            if os.path.exists(os.path.join(d, "DONE")):
                dn = json.load(open(os.path.join(d, "DONE"), encoding="utf-8"))
                if d.endswith("_rerun1"):
                    rer += 1
                else:
                    done += 1
                    fl += dn.get("flag") is True
            else:
                running += 1
        cd = os.path.exists(os.path.join(raw, "CELL_DONE"))
        row = dict(order=c["order"], cell=c["cell_id"], done=done, rerun1_done=rer, flagged=fl,
                   quarantined=qcount.get(c["cell_id"], 0), in_progress_or_partial=running,
                   remaining=n_seeds - done, cell_done=cd)
        cells.append(row)
        tot["done"] += done
        tot["reruns_done"] += rer
        tot["flagged"] += fl
        tot["quarantined"] += row["quarantined"]
        tot["remaining"] += row["remaining"]
        tot["cells_done"] += cd
        tot["running"] += running
    last = None
    log = os.path.join(RAW, f"{TAG}_driver.log")
    if os.path.exists(log):
        with open(log, "rb") as f:
            f.seek(max(0, os.path.getsize(log) - 4096))
            lines = f.read().decode("utf-8", "replace").strip().splitlines()
            last = lines[-1] if lines else None
    pidf = os.path.join(RAW, f"{TAG}_driver.pid")
    pid = json.load(open(pidf, encoding="utf-8")) if os.path.exists(pidf) else {}
    out = dict(cells=cells, totals=tot, runs_total=len(plan["cells"]) * n_seeds, last_event=last,
               driver_pid=pid.get("pid"), driver_started=pid.get("started"),
               driver_alive=pid_alive(pid["pid"]) if pid.get("pid") else False,
               campaign_sqlancer_jvms=sqlancer_jvms(), free_ram_gb=round(free_ram_gb(), 2),
               free_disk_gb=round(shutil.disk_usage(RAW).free / 1e9, 1), ac_line=ac_line())
    if "--json" in sys.argv:
        print(json.dumps(out, indent=1))
        return 0
    print(f"{'#':>2} {'cell':38} done rer1 flag quar part remain CELL_DONE")
    for r in cells:
        print(f"{r['order']:>2} {r['cell']:38} {r['done']:>4} {r['rerun1_done']:>4} {r['flagged']:>4} "
              f"{r['quarantined']:>4} {r['in_progress_or_partial']:>4} {r['remaining']:>6} {r['cell_done']}")
    print("totals", json.dumps(tot), f"of {out['runs_total']} runs")
    print("last driver event:", last)
    print(f"driver pid {out['driver_pid']} started {out['driver_started']} alive {out['driver_alive']}; "
          f"campaign SQLancer JVMs {out['campaign_sqlancer_jvms']}; free RAM {out['free_ram_gb']} GB; "
          f"free disk {out['free_disk_gb']} GB; AC line {out['ac_line']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
