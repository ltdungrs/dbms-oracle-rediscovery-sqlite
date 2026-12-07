# -*- coding: utf-8 -*-
"""F41 DV4: operator stop of the running full driver (tree kill: driver + its SQLancer JVMs). Writes the reason to
raw/FULL_DV4_driver.log FIRST (TerminateProcess gives the driver no chance to log). In-flight runs have no DONE and are
quarantined at the next start. usage: python -I stop_driver.py "<reason>" """
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import full_driver as fd  # noqa: E402


def main():
    reason = sys.argv[1]
    pid = json.load(open(os.path.join(fd.EXP, "raw", f"{fd.TAG}_driver.pid"), encoding="utf-8"))["pid"]
    fd._LOG["path"] = os.path.join(fd.EXP, "raw", f"{fd.TAG}_driver.log")
    hb = os.path.join(fd.EXP, "raw", f"{fd.TAG}_heartbeat.json")
    cur = json.load(open(hb, encoding="utf-8")).get("current_runs") if os.path.exists(hb) else None
    fd.dlog(f"EXIT pid {pid} reason: OPERATOR STOP (stop_driver.py, taskkill /T /F): {reason}; runs in flight {cur}")
    r = subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, text=True)
    fd.dlog(f"OPERATOR STOP taskkill rc {r.returncode}: {(r.stdout + r.stderr).strip()[:300]}")
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
