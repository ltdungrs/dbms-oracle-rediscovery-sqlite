# -*- coding: utf-8 -*-
"""F41 DV4 watchdog with AUTO-RECOVER (upgraded 2026-12-03 from alert-only after a 7 h unseen stop).
One check per invocation; user-level scheduled task F41_DV4_watchdog (every 5 min):
    tools/venv/Scripts/pythonw.exe -I full_study_watchdog.py            # real tick
    tools/venv/Scripts/python.exe  -I full_study_watchdog.py --dry-run  # real facts, decision printed, nothing done
Remove the task: schtasks /Delete /TN F41_DV4_watchdog /F

Facts per tick: heartbeat age, driver PID alive AND its command line contains full_driver.py (guards PID reuse),
totals from full_study_status.py --json, driver-log mtime, FINISH_CELL_ERROR/COMMIT_FAILED after the ack offset in
raw/FULL_DV4_watchdog_ack.txt, F41 raw paths staged in the git index, AC power, free RAM/disk, other full_driver
processes, campaign SQLancer JVMs.

Decision (pure function decide(), unit-tested in test_full_study_watchdog.py):
- Study complete (27/27 cells): OK, nothing to do.
- Driver alive: ALERT if heartbeat stale > 600 s, free RAM < 8 GB, or no driver-log line for > 3*tau (5,400 s).
  HUNG -> kill (stop_driver.py, tree kill, reason logged) only under a conservative rule, see HUNG RULE below.
- Driver dead, study incomplete: AUTO-RELAUNCH via launch_full_detached.ps1 (the driver quarantines runs without DONE
  at start-up, exactly the manual resume procedure; launcher refuses if the PID file's driver is alive; the driver
  holds a named mutex) only if ALL hold: AC power; free RAM >= 8 GB; free disk >= 20 GB; no other full_driver
  process; no staged F41 raw paths; no unacknowledged FINISH_CELL_ERROR/COMMIT_FAILED; no raw/FULL_DV4_DRAIN file;
  and the EXPONENTIAL BACKOFF of the current failure streak has elapsed (0, 5, 15, 30, 60 min, then 60 min forever;
  streak resets after 1 h of healthy driver). 2026-12-04: the old "3 relaunches per rolling 6 h, then alert-only"
  cap is REMOVED - it left the study dead for ~10.5 h overnight (23:45Z -> 10:18Z). The watchdog never gives up while
  the study is incomplete. Orphan campaign JVMs (command line contains FULL_DV4) are killed first. Low RAM / no AC ->
  wait (re-checked every tick). Blocker needing a human (git index, commit error, 2nd driver) -> alert + one entry
  in specs_learning/research_pipeline/NEEDS_USER.md per episode.
NOTIFY: every death, relaunch, deferral step (backoff / RAM / AC) and hung kill -> one line in ORCH_STATUS.txt AND
  one line in NEEDS_USER.md. Every tick writes raw/FULL_DV4_ALERT.json {state, since_utc, reason, last_relaunch_utc,
  next_relaunch_not_before_utc, ...} (state OK | HOLDING | ALERT | DEAD_WAITING | RELAUNCHED | HUNG_KILLED |
  BLOCKED_HUMAN | DRAINED | COMPLETE) for the main session to poll.
HUNG RULE (kill only if one holds, each observed on >= 2 ticks with no tick gap > 900 s, so host sleep resets it):
  (a) process alive, heartbeat older than 1,200 s and the heartbeat timestamp unchanged for >= 600 s of watch time
      (the 60 s heartbeat thread is frozen);
  (b) process alive, heartbeat fresh, but no driver-log line for > 14,400 s (8 * tau; every run ends by tau 1,800 s,
      max observed 1,839 s) sustained for >= 2,400 s of watch time.
  A kill counts as a recovery of the backoff streak; the relaunch goes through the dead-driver path.
- Each tick ensures keep_awake.py (process-scoped SetThreadExecutionState, no power-setting change) is running while
  the study is incomplete.
Logging: one line per tick to raw/FULL_DV4_watchdog.log; every recovery action -> one line in ORCH_STATUS.txt;
OK->ALERT transition -> one ORCH_STATUS line + best-effort toast. State: raw/FULL_DV4_watchdog_state.json."""
import argparse
import copy
import ctypes
import datetime as dt
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(os.path.dirname(HERE), "raw")
TOPIC = os.path.dirname(os.path.dirname(HERE))
PY = os.path.join(TOPIC, "tools", "venv", "Scripts", "python.exe")
PYW = os.path.join(TOPIC, "tools", "venv", "Scripts", "pythonw.exe")
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", ".."))
ORCH = os.path.join(REPO, "specs_learning", "research_pipeline", "ORCH_STATUS.txt")
NEEDS = os.path.join(REPO, "specs_learning", "research_pipeline", "NEEDS_USER.md")
STATE = os.path.join(RAW, "FULL_DV4_watchdog_state.json")
LOG = os.path.join(RAW, "FULL_DV4_watchdog.log")
CREATE_NO_WINDOW = 0x08000000
CELLS_TOTAL = 27
TAU_S = 1800
STALE_S = 600
LOW_RAM_GB = 5.0
RELAUNCH_MIN_RAM_GB = 8.0
MIN_DISK_GB = 20.0
SILENT_ALERT_S = 3 * TAU_S
HB_HUNG_S = 1200
HB_HUNG_PERSIST_S = 600
LOG_HUNG_S = 8 * TAU_S
LOG_HUNG_PERSIST_S = 2400
TICK_GAP_RESET_S = 900
BACKOFF_S = [0, 300, 900, 1800, 3600]
HEALTHY_RESET_S = 3600
ALERT_JSON = os.path.join(RAW, "FULL_DV4_ALERT.json")
DRAIN = os.path.join(RAW, "FULL_DV4_DRAIN")
KEEP_AWAKE_MUTEX = "Local\\F41_FULL_DV4_keep_awake"


def utcnow():
    return dt.datetime.now(dt.timezone.utc)


def ps(cmd, timeout=120):
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True,
                       text=True, timeout=timeout, creationflags=CREATE_NO_WINDOW)
    return r.stdout.strip()


def proc_cmdline(pid):
    return ps(f"(Get-CimInstance Win32_Process -Filter 'ProcessId={int(pid)}').CommandLine")


def count_driver_procs():
    out = ps("(Get-CimInstance Win32_Process -Filter \"Name='python.exe' or Name='pythonw.exe'\" | Where-Object "
             "{ $_.CommandLine -like '*full_driver.py* run*' } | Measure-Object).Count")
    try:
        return int(out or 0)
    except ValueError:
        return -1


def ac_line():
    class SPS(ctypes.Structure):
        _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte),
                    ("BatteryLifePercent", ctypes.c_byte), ("SystemStatusFlag", ctypes.c_byte),
                    ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]
    s = SPS()
    ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s))
    return int(s.ACLineStatus)


def keep_awake_running():
    h = ctypes.windll.kernel32.OpenMutexW(0x00100000, False, KEEP_AWAKE_MUTEX)
    if h:
        ctypes.windll.kernel32.CloseHandle(h)
        return True
    return False


def gather():
    now = utcnow()
    f = dict(utc=now.isoformat())
    try:
        hb = json.load(open(os.path.join(RAW, "FULL_DV4_heartbeat.json"), encoding="utf-8"))
        f["heartbeat_utc"] = hb["utc"]
        f["heartbeat_age_s"] = round((now - dt.datetime.fromisoformat(hb["utc"])).total_seconds(), 1)
        f["heartbeat_runs"] = hb.get("n_current")
        f["admission_hold"] = hb.get("admission_hold")
        f["preemptions"] = hb.get("preemptions")
    except Exception as e:  # noqa: BLE001
        f["heartbeat_error"] = f"{type(e).__name__}: {e}"
    try:
        r = subprocess.run([PY, "-I", os.path.join(HERE, "full_study_status.py"), "--json"], capture_output=True,
                           text=True, timeout=300, creationflags=CREATE_NO_WINDOW)
        s = json.loads(r.stdout)
        f.update(driver_pid=s["driver_pid"], driver_alive=s["driver_alive"], totals=s["totals"],
                 runs_total=s["runs_total"], jvms=s["campaign_sqlancer_jvms"], free_ram_gb=s["free_ram_gb"],
                 free_disk_gb=s["free_disk_gb"], last_event=(s["last_event"] or "")[:160])
    except Exception as e:  # noqa: BLE001
        f["status_error"] = f"{type(e).__name__}: {e}"
    if f.get("driver_alive") and f.get("driver_pid"):
        try:  # PID reuse guard: alive only counts if that PID is really full_driver.py
            f["driver_cmd_ok"] = "full_driver.py" in (proc_cmdline(f["driver_pid"]) or "")
        except Exception as e:  # noqa: BLE001
            f["driver_cmd_error"] = f"{type(e).__name__}: {e}"
    try:
        f["driver_log_age_s"] = round(now.timestamp() - os.path.getmtime(os.path.join(RAW, "FULL_DV4_driver.log")), 1)
    except OSError as e:
        f["driver_log_error"] = str(e)
    bad = []
    try:
        ackf = os.path.join(RAW, "FULL_DV4_watchdog_ack.txt")
        off = int(open(ackf, encoding="utf-8").read().split()[0]) if os.path.exists(ackf) else 0
        with open(os.path.join(RAW, "FULL_DV4_driver.log"), "rb") as fh:
            fh.seek(off)
            bad = [ln[:160] for ln in fh.read().decode("utf-8", "replace").splitlines()
                   if "FINISH_CELL_ERROR" in ln or "COMMIT_FAILED" in ln]
        f["commit_error_lines_after_ack"] = len(bad)
        if bad:
            f["first_commit_error"] = bad[0]
    except Exception as e:  # noqa: BLE001
        f["ack_scan_error"] = f"{type(e).__name__}: {e}"
    try:
        r = subprocess.run(["git", "diff", "--cached", "--name-only", "--", "."], cwd=RAW, capture_output=True,
                           text=True, timeout=120, creationflags=CREATE_NO_WINDOW)
        f["staged_raw_paths"] = len([x for x in r.stdout.splitlines() if x.strip()])
    except Exception as e:  # noqa: BLE001
        f["git_index_error"] = f"{type(e).__name__}: {e}"
    try:
        f["ac_line"] = ac_line()
    except Exception as e:  # noqa: BLE001
        f["ac_error"] = str(e)
    try:
        f["keep_awake_running"] = keep_awake_running()
    except Exception as e:  # noqa: BLE001
        f["keep_awake_error"] = str(e)
    f["drain_file"] = os.path.exists(DRAIN)
    if not f.get("driver_alive"):
        try:
            f["other_driver_procs"] = count_driver_procs()
        except Exception as e:  # noqa: BLE001
            f["other_driver_procs"] = -1
            f["proc_scan_error"] = str(e)
    return f


def _ts(s):
    return dt.datetime.fromisoformat(s).timestamp()


def backoff_s(streak):
    """Wait before recovery number streak+1 of the current failure streak: 0, 5, 15, 30, 60 min, then 60 min forever."""
    return BACKOFF_S[min(streak, len(BACKOFF_S) - 1)]


def decide(f, state, now_ts):
    """Pure decision. Returns (alerts, actions, new_state). actions: list of (name, detail).
    new_state["status"] = (STATE, reason) for raw/FULL_DV4_ALERT.json. Never gives up while the study is incomplete:
    a dead driver is relaunched with exponential backoff (BACKOFF_S) as soon as AC / RAM / disk allow."""
    st = copy.deepcopy(state or {})
    st.pop("relaunches", None)  # old 3-per-6-h cap state (removed 2026-12-04)
    st.pop("kills", None)
    st.setdefault("streak", 0)
    alerts, actions = [], []
    last_tick = st.get("last_tick_ts")
    tick_gap = (now_ts - last_tick) if last_tick else None
    st["last_tick_ts"] = now_ts
    if tick_gap is not None and tick_gap > TICK_GAP_RESET_S:
        st.pop("stall", None)  # host slept / task skipped: persistence must be re-observed
    totals = f.get("totals") or {}
    finished = totals.get("cells_done", 0) >= CELLS_TOTAL
    if "status_error" in f:
        alerts.append("status script failed")
        st["status"] = ("ALERT", "status script failed: " + str(f.get("status_error"))[:120])
        return alerts, actions, st
    if finished:
        st.pop("stall", None)
        st["episode"] = None
        st["status"] = ("COMPLETE", "27/27 cells done")
        return alerts, actions, st
    if not f.get("keep_awake_running", True):
        actions.append(("ensure_keep_awake", ""))
    alive = bool(f.get("driver_alive")) and f.get("driver_cmd_ok", True)
    if f.get("driver_alive") and f.get("driver_cmd_ok") is False:
        alerts.append(f"pid {f.get('driver_pid')} alive but is NOT full_driver.py (PID reuse) -> treated as dead")
    hb_age = f.get("heartbeat_age_s")
    log_age = f.get("driver_log_age_s")
    if alive:
        st["episode"] = None
        st["was_alive"] = True
        st.pop("backoff_noted", None)
        if st["streak"] and now_ts - (st.get("last_recovery_ts") or 0) >= HEALTHY_RESET_S:
            st["streak"] = 0  # driver healthy for an hour after the last recovery: backoff starts again at 0
        if hb_age is None or hb_age > STALE_S:
            alerts.append(f"heartbeat stale/missing (> {STALE_S} s) while driver alive")
        if f.get("free_ram_gb") is not None and f["free_ram_gb"] < LOW_RAM_GB:
            alerts.append(f"free RAM {f['free_ram_gb']} GB < {LOW_RAM_GB} GB while running (driver preempts one run "
                          f"at 4 GB, aborts all at 2.5 GB)")
        if log_age is not None and log_age > SILENT_ALERT_S:
            alerts.append(f"no driver-log line for {log_age:.0f} s (> {SILENT_ALERT_S} s)")
        kind = None
        if hb_age is not None and hb_age > HB_HUNG_S:
            kind = "hb_frozen"
        elif log_age is not None and log_age > LOG_HUNG_S:
            kind = "log_silent"
        stall = st.get("stall")
        if kind is None:
            st.pop("stall", None)
        elif not stall or stall.get("kind") != kind or (kind == "hb_frozen" and
                                                        stall.get("hb_utc") != f.get("heartbeat_utc")):
            st["stall"] = dict(kind=kind, since=now_ts, hb_utc=f.get("heartbeat_utc"))
            alerts.append(f"possible hang ({kind}) first observed; kill only if it persists")
        else:
            held = now_ts - stall["since"]
            need = HB_HUNG_PERSIST_S if kind == "hb_frozen" else LOG_HUNG_PERSIST_S
            if held >= need:
                alerts.append(f"HUNG ({kind}) persisted {held:.0f} s -> kill driver tree; relaunch next tick")
                actions.append(("kill_hung", f"{kind} persisted {held:.0f} s, hb_age {hb_age}, log_age {log_age}"))
                actions.append(("notify", f"HUNG driver killed ({kind}, {held:.0f} s); relaunch follows with backoff"))
                st["last_recovery_ts"] = now_ts
                st["streak"] += 1
                st.pop("stall", None)
                st["was_alive"] = False
                st["status"] = ("HUNG_KILLED", f"{kind} persisted {held:.0f} s")
                return alerts, actions, st
            alerts.append(f"possible hang ({kind}) held {held:.0f}/{need} s")
        hold = f.get("admission_hold")
        if alerts:
            st["status"] = ("ALERT", "; ".join(alerts))
        elif hold:
            st["status"] = ("HOLDING", f"driver alive, admission on hold: {hold}")
        else:
            st["status"] = ("OK", f"driver alive, {f.get('heartbeat_runs')} runs in flight")
        return alerts, actions, st
    st.pop("stall", None)
    if st.get("was_alive", True):
        st["was_alive"] = False
        st["dead_since_ts"] = now_ts
        actions.append(("notify", "DRIVER DEAD (study incomplete); last driver-log line: "
                        + str(f.get("last_event") or "")[:140]))
    if f.get("drain_file"):
        st["status"] = ("DRAINED", "driver stopped by drain request (raw/FULL_DV4_DRAIN present); no auto-relaunch "
                        "until that file is removed")
        alerts.append("driver dead after DRAIN request (intentional); relaunch blocked while FULL_DV4_DRAIN exists")
        return alerts, actions, st
    alerts.append("driver dead, study incomplete")
    blockers = []
    if f.get("staged_raw_paths"):
        blockers.append(f"{f['staged_raw_paths']} F41 raw paths staged in the git index")
    if f.get("commit_error_lines_after_ack"):
        blockers.append(f"{f['commit_error_lines_after_ack']} FINISH_CELL_ERROR/COMMIT_FAILED after ack offset")
    if f.get("other_driver_procs", 0) != 0:
        blockers.append(f"other full_driver processes = {f.get('other_driver_procs')}")
    if blockers:
        alerts.append("auto-relaunch BLOCKED (human): " + "; ".join(blockers))
        actions += _needs_user_once(st, "blocker", "; ".join(blockers))
        st["status"] = ("BLOCKED_HUMAN", "; ".join(blockers))
        return alerts, actions, st
    waits = []
    if f.get("ac_line") != 1:
        waits.append(f"not on AC power (ac_line={f.get('ac_line')})")
    if f.get("free_ram_gb") is None or f["free_ram_gb"] < RELAUNCH_MIN_RAM_GB:
        waits.append(f"free RAM {f.get('free_ram_gb')} GB < {RELAUNCH_MIN_RAM_GB} GB")
    if f.get("free_disk_gb") is None or f["free_disk_gb"] < MIN_DISK_GB:
        waits.append(f"free disk {f.get('free_disk_gb')} GB < {MIN_DISK_GB} GB")
    wait_b = backoff_s(st["streak"])
    not_before = (st.get("last_recovery_ts") or 0) + wait_b
    st["next_relaunch_not_before_ts"] = not_before
    if now_ts < not_before:
        waits.append(f"backoff: recovery {st['streak'] + 1} of this streak not before "
                     f"{dt.datetime.fromtimestamp(not_before, dt.timezone.utc).isoformat(timespec='seconds')} "
                     f"(wait {wait_b // 60} min)")
    if waits:
        alerts.append("relaunch deferred: " + "; ".join(waits))
        key = (st["streak"], tuple(w.split(" ")[0] for w in waits))
        if st.get("backoff_noted") != list(key[:1]) + list(key[1]):
            st["backoff_noted"] = list(key[:1]) + list(key[1])
            actions.append(("notify", "relaunch deferred: " + "; ".join(waits)))
        st["status"] = ("DEAD_WAITING", "; ".join(waits))
        return alerts, actions, st
    try:
        if int(f.get("jvms") or 0) > 0:
            actions.append(("kill_orphan_jvms", str(f.get("jvms"))))
    except ValueError:
        pass
    actions.append(("relaunch", f"recovery {st['streak'] + 1} of this streak (backoff {wait_b // 60} min)"))
    st["streak"] += 1
    st["last_recovery_ts"] = now_ts
    st["last_relaunch_ts"] = now_ts
    st.pop("backoff_noted", None)
    st["was_alive"] = True  # the next dead observation is a new death (and is notified)
    st["status"] = ("RELAUNCHED", f"relaunch #{st['streak']} of this streak")
    return alerts, actions, st


def _needs_user_once(st, kind, msg):
    if st.get("episode") == kind:
        return []
    st["episode"] = kind
    return [("needs_user", msg)]


def orch(line):
    with open(ORCH, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(f"{utcnow().isoformat(timespec='seconds')} F41 DV4 watchdog: {line}\n")


def wlog(line):
    with open(LOG, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(line + "\n")


def do_relaunch(f):
    t0 = utcnow()
    out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                          os.path.join(HERE, "launch_full_detached.ps1")], capture_output=True, text=True,
                         timeout=120, creationflags=CREATE_NO_WINDOW).stdout.strip()
    pid, ok = None, False
    for _ in range(18):
        time.sleep(5)
        try:
            p = json.load(open(os.path.join(RAW, "FULL_DV4_driver.pid"), encoding="utf-8"))
            if dt.datetime.fromisoformat(p["started"]) >= t0 - dt.timedelta(seconds=5):
                pid = p["pid"]
                ok = "full_driver.py" in (proc_cmdline(pid) or "")
                if ok:
                    break
        except Exception:  # noqa: BLE001
            pass
    return f"launcher: {out[:200]} | new driver pid {pid} alive_and_cmd_ok {ok}", ok


def do_kill_hung(detail):
    r = subprocess.run([PY, "-I", os.path.join(HERE, "stop_driver.py"), f"watchdog HUNG RULE: {detail}"],
                       capture_output=True, text=True, timeout=180, creationflags=CREATE_NO_WINDOW)
    return f"stop_driver rc {r.returncode}"


def do_kill_orphans():
    ps("Get-CimInstance Win32_Process -Filter \"Name='java.exe'\" | Where-Object { $_.CommandLine -like "
       "'*FULL_DV4*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")
    return "orphan FULL_DV4 JVMs stopped"


def do_keep_awake():
    cmd = f'"{PYW}" -I "{os.path.join(HERE, "keep_awake.py")}"'
    out = ps("$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = '"
             + cmd.replace("'", "''") + "'; CurrentDirectory = '" + HERE.replace("'", "''") + "' }; "
             "\"ReturnValue=$($r.ReturnValue) pid=$($r.ProcessId)\"")
    return out


def notify(msg, f):
    """One line in ORCH_STATUS.txt AND one line in NEEDS_USER.md for every death / relaunch / backoff / hung kill."""
    tot = json.dumps(f.get("totals"))
    line = f"{utcnow().isoformat(timespec='seconds')} F41 DV4 watchdog: {msg} | totals={tot}"
    with open(ORCH, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(line + "\n")
    with open(NEEDS, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(f"- [F41 DV4 auto-notice, no action needed unless it repeats] {line}\n")


def write_alert_json(st, f):
    state, reason = st.get("status") or ("UNKNOWN", "")
    prev = {}
    try:
        prev = json.load(open(ALERT_JSON, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        pass
    since = prev.get("since_utc") if prev.get("state") == state else utcnow().isoformat(timespec="seconds")
    iso = lambda t: dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat(timespec="seconds") if t else None  # noqa
    rec = dict(state=state, since_utc=since, reason=reason, last_relaunch_utc=iso(st.get("last_relaunch_ts")),
               next_relaunch_not_before_utc=iso(st.get("next_relaunch_not_before_ts")) if state == "DEAD_WAITING"
               else None, backoff_streak=st.get("streak", 0), driver_pid=f.get("driver_pid"),
               totals=f.get("totals"), free_ram_gb=f.get("free_ram_gb"), preemptions=f.get("preemptions"),
               updated_utc=utcnow().isoformat(timespec="seconds"),
               ok_states=["OK", "HOLDING", "COMPLETE"], needs_attention_states=["ALERT", "DEAD_WAITING",
                                                                               "BLOCKED_HUMAN", "HUNG_KILLED",
                                                                               "RELAUNCHED", "DRAINED", "UNKNOWN"])
    tmp = ALERT_JSON + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(rec, fh, indent=1)
    os.replace(tmp, ALERT_JSON)


def do_needs_user(msg, f):
    tot = json.dumps(f.get("totals"))
    with open(NEEDS, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(f"\n## {utcnow().date().isoformat()} — F41 DV4 watchdog cần người (tự động, phạm vi chỉ F41)\n"
                 f"- {utcnow().isoformat(timespec='seconds')}: {msg}. totals={tot}.\n"
                 "- Câu hỏi: kiểm tra nguyên nhân (dòng EXIT/ABORT cuối trong raw/FULL_DV4_driver.log, RAM, git index) "
                 "rồi relaunch tay `powershell -File 02_experiments/scripts/launch_full_detached.ps1`?\n"
                 "- Mặc định đã áp dụng: watchdog KHÔNG tự relaunch khi còn blocker cần người (git index / commit "
                 "lỗi / driver thứ hai); vẫn cảnh báo mỗi tick và ghi raw/FULL_DV4_ALERT.json.\n")


def toast(msg):
    safe = msg.replace("'", "").replace('"', "")[:250]
    cmd = ("[Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime]"
           "|Out-Null;$t=[Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent("
           "[Windows.UI.Notifications.ToastTemplateType]::ToastText02);"
           "$x=$t.GetElementsByTagName('text');$x.Item(0).AppendChild($t.CreateTextNode('F41 study ALERT'))|Out-Null;"
           f"$x.Item(1).AppendChild($t.CreateTextNode('{safe}'))|Out-Null;"
           "$n=[Windows.UI.Notifications.ToastNotification]::new($t);"
           "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("
           r"'{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe').Show($n)")
    try:
        ps(cmd, timeout=60)
    except Exception:  # noqa: BLE001
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="gather real facts, print decision, change nothing")
    a = ap.parse_args()
    f = gather()
    try:
        state = json.load(open(STATE, encoding="utf-8")) if os.path.exists(STATE) else {}
    except Exception:  # noqa: BLE001
        state = {}
    prev_alert = bool(state.get("alert"))
    alerts, actions, st = decide(f, state, utcnow().timestamp())
    line = ("ALERT " + "; ".join(alerts) + " " if alerts else "OK ") + json.dumps(
        dict(f, actions=[x[0] for x in actions]))
    if a.dry_run:
        print("DRY-RUN (nothing executed, state/log untouched)")
        print(line)
        print("actions:", actions)
        print("status:", st.get("status"))
        return 0
    results = []
    for name, detail in actions:
        try:
            if name == "relaunch":
                res, ok = do_relaunch(f)
                notify(f"AUTO-RELAUNCH ({detail}) {'OK' if ok else 'FAILED'}: {res}", f)
            elif name == "kill_hung":
                res = do_kill_hung(detail)
                orch(f"HUNG KILL ({detail}): {res}; relaunch with backoff")
            elif name == "kill_orphan_jvms":
                res = do_kill_orphans()
            elif name == "ensure_keep_awake":
                res = do_keep_awake()
            elif name == "notify":
                notify(detail, f)
                res = "notified (ORCH_STATUS + NEEDS_USER)"
            elif name == "needs_user":
                do_needs_user(detail, f)
                res = "NEEDS_USER.md entry written"
                orch(f"AUTO-RECOVERY STOPPED, human needed: {detail}")
            else:
                res = "unknown action"
        except Exception as e:  # noqa: BLE001
            res = f"FAILED {type(e).__name__}: {e}"
        results.append(f"{name}: {res}")
    if results:
        line += " RESULTS " + " | ".join(results)
    wlog(line)
    print(line)
    st["alert"] = bool(alerts)
    st["utc"] = f["utc"]
    try:
        write_alert_json(st, f)
    except Exception as e:  # noqa: BLE001
        wlog(f"ALERT_JSON_ERROR {type(e).__name__}: {e}")
    with open(STATE, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(st, fh)
    if alerts and not prev_alert:
        msg = f"ALERT: {'; '.join(alerts)}"[:300]
        try:
            orch(f"{msg} | totals={json.dumps(f.get('totals'))} | auto-recover per README RESUME (4)")
        except Exception:  # noqa: BLE001
            pass
        toast(msg)
    return 1 if alerts else 0


if __name__ == "__main__":
    sys.exit(main())
