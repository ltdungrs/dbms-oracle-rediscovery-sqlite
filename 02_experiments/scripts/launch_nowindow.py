# -*- coding: utf-8 -*-
"""F41 DV4: start `full_driver.py run` with NO console window (CREATE_NO_WINDOW) and return.

Why (resume 2026-12-02): the first launch ran cmd.exe with a visible console; Windows 11 handed that console to
Windows Terminal (AppX container created 10:45:15Z = launch second). Closing that window at 13:41:44Z killed cmd,
the driver and all 4 JVMs at once (container destroyed 13:41:45Z) with no log line. A windowless console cannot be
closed by a user and is not hosted by Windows Terminal; every child (java, powershell, git) inherits it.

Run it with tools/venv/Scripts/pythonw.exe (no console of its own) from launch_full_detached.ps1 (Win32_Process.Create,
outside any agent job object). Refuses if a driver PID from raw/FULL_DV4_driver.pid is still alive; the driver also
holds a named mutex. Appends one line per launch to raw/FULL_DV4_launches.txt."""
import datetime as dt
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(os.path.dirname(HERE), "raw")
TOPIC = os.path.dirname(os.path.dirname(HERE))
PY = os.path.join(TOPIC, "tools", "venv", "Scripts", "python.exe")
CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_PROCESS_GROUP = 0x00000200


def note(rec):
    rec = dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(), launcher_pid=os.getpid(), **rec)
    with open(os.path.join(RAW, "FULL_DV4_launches.txt"), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(rec) + "\n")


def alive(pid):
    r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                       creationflags=CREATE_NO_WINDOW)
    return f'"{pid}"' in r.stdout


def main():
    pidf = os.path.join(RAW, "FULL_DV4_driver.pid")
    if os.path.exists(pidf):
        old = json.load(open(pidf, encoding="utf-8")).get("pid")
        if old and alive(old):
            note(dict(action="refused", reason=f"driver pid {old} from FULL_DV4_driver.pid is alive"))
            return 3
    out = open(os.path.join(RAW, "_full_dv4_stdout.txt"), "ab")
    p = subprocess.Popen([PY, "-I", os.path.join(HERE, "full_driver.py"), "run"] + sys.argv[1:], cwd=HERE,
                         stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                         creationflags=CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP, close_fds=True)
    note(dict(action="launched", driver_pid=p.pid, argv=["python.exe", "-I", "full_driver.py", "run"] + sys.argv[1:],
              creationflags="CREATE_NO_WINDOW|CREATE_NEW_PROCESS_GROUP"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
