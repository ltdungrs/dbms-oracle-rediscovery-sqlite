# -*- coding: utf-8 -*-
"""F41 pilot step-2 driver (DEVIATIONS.md DV1 item 5). Uses run_campaign.run_cell for every run; one raw/<run_id>/ per
cell; runs queued cell by cell (c1, c2, c3) on one pool of --max-parallel JVMs; writes <raw>/<run_id>/CELL_DONE when a
cell's last run ends. Aborts (kills the pilot JVMs, launches nothing new) on battery power.

Usage: python pilot_driver.py --cells pilot_cells.json --base-config pilot_base_config.json --tag PILOT_20261202
"""
import argparse
import ctypes
import json
import os
import random
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_campaign as rc  # noqa: E402

ABORT = threading.Event()


class SPS(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte), ("BatteryLifePercent", ctypes.c_byte),
                ("SystemStatusFlag", ctypes.c_byte), ("BatteryLifeTime", ctypes.c_ulong),
                ("BatteryFullLifeTime", ctypes.c_ulong)]


def power():
    s = SPS()
    ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s))
    return dict(ac_line=int(s.ACLineStatus), battery_pct=int(s.BatteryLifePercent))


class MSX(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


MIN_FREE_RAM_GB = 4.0


def free_ram_gb():
    m = MSX()
    m.dwLength = ctypes.sizeof(MSX)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.ullAvailPhys / 2 ** 30


def kill_pilot_jvms(tag):
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='java.exe'\" | Where-Object { $_.CommandLine -like '*" + tag +
          "*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=120)


def watchdog(tag, log):
    while not ABORT.is_set():
        p = power()
        if p["ac_line"] != 1:
            log(f"ABORT: power {p} (not on AC) -> killing pilot JVMs")
            ABORT.set()
            kill_pilot_jvms(tag)
            return
        ram = free_ram_gb()
        if ram < MIN_FREE_RAM_GB:
            log(f"ABORT: free physical RAM {ram:.2f} GB < {MIN_FREE_RAM_GB} GB -> killing pilot JVMs")
            ABORT.set()
            kill_pilot_jvms(tag)
            return
        time.sleep(30)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cells", required=True)
    ap.add_argument("--base-config", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--max-parallel", type=int, default=4)
    ap.add_argument("--affinity", default="8-11")
    ap.add_argument("--only", default="", help="comma-separated cell numbers k to run (keeps original k)")
    ap.add_argument("--raw-root", default=os.path.join(HERE, "..", "raw"))
    a = ap.parse_args()
    sel = json.load(open(a.cells, encoding="utf-8"))
    base = json.load(open(a.base_config, encoding="utf-8"))
    raw_root = os.path.abspath(a.raw_root)
    cpus = rc.parse_cpus(a.affinity)
    driver_log = os.path.join(raw_root, f"{a.tag}_driver.log")
    os.makedirs(raw_root, exist_ok=True)
    rc.ensure_gitattributes(os.path.dirname(raw_root))
    lk = threading.Lock()

    def log(msg):
        line = f"{rc.now_iso()} {msg}"
        with lk:
            print(line, flush=True)
            open(driver_log, "a", encoding="utf-8", newline="\n").write(line + "\n")

    p0 = power()
    log(f"start power {p0} free_ram_gb {free_ram_gb():.1f} affinity {cpus} max_parallel {a.max_parallel}")
    if p0["ac_line"] != 1:
        log("ABORT before start: not on AC power")
        return 2
    jobs, cellinfo = [], {}
    only = {int(x) for x in a.only.split(",") if x}
    for k, cell in enumerate(sel["drawn"], 1):
        if only and k not in only:
            continue
        run_id = f"{a.tag}_c{k}_{cell['bug_id'][:9]}_{cell['oracle']}"
        raw_run = os.path.join(raw_root, run_id)
        if os.path.exists(raw_run):
            raise SystemExit(f"refusing to reuse {raw_run}")
        jar = cell.get("sut_jar") or base["jdbc_jars"][cell["buggy_jar"]]
        fixed = cell.get("fixed_sut_jar") or base["jdbc_jars"][cell["fixed_jar"]]
        jar_sha = rc.sha256_file(jar) if cell.get("sut_jar") else base["jar_sha256"][cell["buggy_jar"]]
        cfg = dict(sqlancer_jar=base["sqlancer_jar"], lib_dir=base["lib_dir"], java=base["java"], xmx="2g",
                   timeout_s=base["timeout_s"], seeds=sel["seeds"], num_tries=1000000, prune_cur_logs=True,
                   targets=[dict(dbms="sqlite3", version=cell["buggy_jar"], jdbc_jar=jar, oracles=[cell["oracle"]],
                                 exclude_lib_prefixes=["sqlite-jdbc", "duckdb_jdbc"],
                                 jvm_props=cell.get("jvm_props", []))],
                   jar_manifest={base["sqlancer_jar"]: base["jar_sha256"]["sqlancer"], jar: jar_sha},
                   matcher_cmd=[base["python"], "-I", os.path.join(HERE, "sqlancer_matcher.py"), "--java", base["java"],
                                "--classes", base["matcher_classes"], "--buggy-jar", jar, "--fixed-jar", fixed,
                                "--cpus", ",".join(map(str, cpus))] + cell.get("matcher_extra", []))
        os.makedirs(raw_run)
        rc.check_disk(raw_run)
        env = rc.environment(cfg)
        env["power_at_start"] = p0
        env["fixed_jar_sha256"] = {fixed: rc.sha256_file(fixed)}
        for key in ("parent_build", "fix_build"):
            if cell.get(key):
                dll = os.path.join(os.path.dirname(os.path.dirname(jar)), "builds", cell[key], "sqlitejdbc.dll")
                env.setdefault("dv3_dll_sha256", {})[cell[key]] = rc.sha256_file(dll)
        rc.verify_jar_manifest(cfg, env)
        cells = rc.expand_plan(cfg)
        random.Random(41).shuffle(cells)
        json.dump(env, open(os.path.join(raw_run, "environment.json"), "w", encoding="utf-8"), indent=1)
        json.dump(dict(pilot_cell=dict(cell, k=k), cells=cells, config=cfg, max_parallel=a.max_parallel, affinity=cpus,
                       below_normal=True, queue="cell by cell (DV1 item 5)"),
                  open(os.path.join(raw_run, "plan.json"), "w", encoding="utf-8"), indent=1)
        cellinfo[run_id] = dict(raw_run=raw_run, cfg=cfg, env=env, left=len(cells), results=[])
        jobs += [(run_id, c) for c in cells]
    threading.Thread(target=watchdog, args=(a.tag, log), daemon=True).start()

    def job(item):
        run_id, c = item
        ci = cellinfo[run_id]
        if ABORT.is_set():
            return None
        if power()["ac_line"] != 1:
            ABORT.set()
            log("ABORT: not on AC power at run start")
            return None
        if free_ram_gb() < MIN_FREE_RAM_GB:
            ABORT.set()
            log(f"ABORT: free physical RAM {free_ram_gb():.2f} GB < {MIN_FREE_RAM_GB} GB at run start")
            return None
        rc.check_disk(ci["raw_run"])
        log(f"START {run_id} seed {c['seed']}")
        r = rc.run_cell(ci["cfg"], ci["raw_run"], c, cpus, True, False)
        log(f"END   {run_id} seed {c['seed']} reason {r['stop_reason']} rc {r['exit_code']} "
            f"gap {r['wall_minus_monotonic_s']:.2f}")
        with lk:
            ci["results"].append(r)
            ci["left"] -= 1
            done = ci["left"] == 0
        if done:
            rc.write_readme(ci["raw_run"], ci["cfg"], ci["env"], ci["results"])
            open(os.path.join(ci["raw_run"], "CELL_DONE"), "w", encoding="ascii").write(rc.now_iso() + "\n")
            log(f"CELL_DONE {run_id}")
        return r

    with ThreadPoolExecutor(max_workers=a.max_parallel) as pool:
        list(pool.map(job, jobs))
    ABORT.set()
    log("driver finished" + (" (ABORTED)" if any(ci["left"] for ci in cellinfo.values()) else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
