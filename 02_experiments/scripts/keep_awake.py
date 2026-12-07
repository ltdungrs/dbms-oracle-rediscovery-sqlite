# -*- coding: utf-8 -*-
"""F41 DV4 keep-awake companion (2026-12-03). Holds SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED) on
its own thread, so Windows does not IDLE-sleep while the study is incomplete. Process-scoped: no powercfg, no power
plan or system setting is changed; the request disappears when this process exits. It does NOT stop sleep on lid
close, a user-chosen Sleep, or a Windows Update restart.
Single instance (named mutex). Started detached by full_study_watchdog.py; run by hand:
    tools/venv/Scripts/pythonw.exe -I 02_experiments/scripts/keep_awake.py
Exits when 27/27 cells are done, or when the driver has been dead for > 6 h (human needed; no point keeping awake).
Log: raw/FULL_DV4_keep_awake.log"""
import ctypes
import datetime as dt
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(os.path.dirname(HERE), "raw")
PY = os.path.join(os.path.dirname(os.path.dirname(HERE)), "tools", "venv", "Scripts", "python.exe")
MUTEX = "Local\\F41_FULL_DV4_keep_awake"
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
CHECK_S = 300
DEAD_GIVE_UP_S = 6 * 3600
CREATE_NO_WINDOW = 0x08000000


def log(msg):
    with open(os.path.join(RAW, "FULL_DV4_keep_awake.log"), "a", encoding="utf-8", newline="\n") as f:
        f.write(f"{dt.datetime.now(dt.timezone.utc).isoformat()} pid {os.getpid()} {msg}\n")


def status():
    r = subprocess.run([PY, "-I", os.path.join(HERE, "full_study_status.py"), "--json"], capture_output=True,
                       text=True, timeout=300, creationflags=CREATE_NO_WINDOW)
    s = json.loads(r.stdout)
    return s["totals"].get("cells_done", 0), bool(s["driver_alive"])


def main():
    k = ctypes.windll.kernel32
    k.CreateMutexW.restype = ctypes.c_void_p
    h = k.CreateMutexW(None, 0, MUTEX)
    if k.GetLastError() == 183:
        return 0
    k.SetThreadExecutionState.restype = ctypes.c_uint
    prev = k.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    log(f"START keep-awake ES_CONTINUOUS|ES_SYSTEM_REQUIRED (prev state 0x{prev:08x}, 0 = call failed)")
    dead_since = None
    reason = "loop end"
    try:
        while True:
            try:
                cells, alive = status()
            except Exception as e:  # noqa: BLE001
                log(f"status error {type(e).__name__}: {e}")
                cells, alive = 0, True
            if cells >= 27:
                reason = "study complete 27/27 cells"
                break
            now = time.monotonic()
            dead_since = None if alive else (dead_since or now)
            if dead_since and now - dead_since > DEAD_GIVE_UP_S:
                reason = f"driver dead > {DEAD_GIVE_UP_S} s"
                break
            k.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
            time.sleep(CHECK_S)
    finally:
        k.SetThreadExecutionState(ES_CONTINUOUS)
        log(f"STOP keep-awake: {reason}")
        k.CloseHandle(ctypes.c_void_p(h))
    return 0


if __name__ == "__main__":
    sys.exit(main())
