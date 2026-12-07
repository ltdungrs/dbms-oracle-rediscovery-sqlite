# -*- coding: utf-8 -*-
"""F41 DV4 full-study driver (06_reviews/full_study_runbook.md section 1; DEVIATIONS.md DV4 items 2, 3, 6).

Reuses run_campaign.run_cell (pilot_driver.py is not edited). SQLite only: 9 units x {NoREC, TLP-WHERE, TLP-AGGREGATE}
= 27 cells x 20 DV4 seeds (index order) = 540 runs, tau 1,800 s, matcher B(P_u) vs B(F_u), early stop at MATCHED.

Sub-commands
  plan   build + assert the 27 cells, write raw/FULL_DV4_plan.json (no JVM)
  smoke  DV4 item 3 throughput smoke: one 900 s run, matcher off, seed 1, B(P_0127) x NoREC -> smoke/SMOKE_DV4_throughput/
  run    the campaign (resumable). Per run: DONE marker (atomic) after matcher events + throughput.json. At start-up a run
         folder without DONE is PARTIAL -> moved to raw/_quarantine_<UTC>/ (logged in raw/FULL_DV4_quarantine.log) and
         re-run. Flagged throughput or host-sleep gap > 30 s -> one re-run, same seed, into seed_<s>_rerun1/ at the end
         of its cell queue. CELL_DONE when all runs (+ rerun1) are DONE, then one git commit of that cell by explicit
         paths (databases/ and *-cur.log stay local, hashed in LOCAL_ONLY_SHA256.txt; SHA256SUMS.txt from the staged
         index). Guards: <= max_parallel SQLancer JVMs, -Xmx2g, 1 thread, affinity 8-11, BELOW_NORMAL; abort on battery,
         free RAM < 4 GB, free disk < 20 GB (before each run and every 30 s). No git worktrees, no push.
         Resume 2026-12-02: every exit path logs "EXIT ... reason" (+ traceback) to raw/FULL_DV4_driver.log (normal return,
         guard stop, exception, Python signals, Win32 console control events incl. CTRL_CLOSE, atexit); heartbeat every
         60 s to raw/FULL_DV4_heartbeat.json (+ .log); named-mutex single-driver guard.
  resume-plan  dry resume report: what run would quarantine / skip / queue (no JVM, no moves, no writes)

RAM control (2026-12-04, DEVIATIONS.md "DV4-OPS-1"; root cause in 06_reviews/full_dv4_ram_rootcause_stdout.txt): the
old "free RAM < 4 GB -> kill ALL campaign JVMs and exit" guard killed the driver 5 times. Replaced by scheduling only
(no change to any run's argv, -Xmx2g, tau, seeds, oracle, matcher, or to what counts as a result):
  - admission: a run starts only if free RAM >= ADMIT_MIN_FREE_GB and free RAM minus the projected growth of every
    in-flight run (reserve - current private bytes) minus the new run's reserve stays >= ADMIT_RESERVE_GB; else wait.
    reserve = RUN_PEAK_GB until this cell has >= 2 DONE runs sampled in this session, then 1.15 x the cell's
    observed max private bytes, clamped to [RUN_MIN_RESERVE_GB, RUN_PEAK_GB];
  - hard floor (free < HARD_FLOOR_GB on PREEMPT_CONFIRM consecutive 10 s samples): preempt ONE run, the youngest
    non-solo one (selection by age only, never by outcome); its folder -> raw/_quarantine_<UTC>/ with reason
    PREEMPTED in FULL_DV4_quarantine.log, the seed re-queued at the front of its cell and re-run from scratch
    (identical to the existing PARTIAL rule). Cooldown PREEMPT_COOLDOWN_S between preemptions;
  - emergency floor (free < EMERGENCY_FLOOR_GB): old behaviour, kill all campaign JVMs and exit;
  - a run with >= SOLO_AFTER_ENV_ABORTS environmental aborts (PARTIAL + PREEMPTED lines in the quarantine log) runs
    SOLO: it waits until no campaign run is in flight, nothing else is admitted while it waits or runs, and it is
    never preempted (only the emergency floor stops it);
  - drain: if raw/FULL_DV4_DRAIN exists, nothing new is admitted; when no run is in flight the driver exits
    ("drain"); the watchdog does not relaunch while that file exists.
Battery / disk guards unchanged (abort all).
"""
import argparse
import atexit
import collections
import ctypes
import datetime as dt
import hashlib
import json
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.dirname(HERE)
TOPIC = os.path.dirname(EXP)
TOOLS = os.path.join(TOPIC, "tools")
sys.path.insert(0, HERE)
import run_campaign as rc  # noqa: E402
import throughput_proxy as tp  # noqa: E402

ORACLES = ["NoREC", "TLP-AGGREGATE", "TLP-WHERE"]
TAG = "FULL_DV4"
MIN_FREE_RAM_GB = 4.0
HARD_FLOOR_GB = MIN_FREE_RAM_GB
EMERGENCY_FLOOR_GB = 2.5
ADMIT_MIN_FREE_GB = 8.0
ADMIT_RESERVE_GB = 6.0
RUN_PEAK_GB = 2.6
RUN_MIN_RESERVE_GB = 1.0
PREEMPT_CONFIRM = 2
PREEMPT_COOLDOWN_S = 90
SOLO_AFTER_ENV_ABORTS = 2
GUARD_SAMPLE_S = 10
WAIT_S = 30
MEM_SAMPLE_S = 30
MIN_FREE_DISK_GB = 20.0
CO_AUTHOR = "Co-Authored-By: Claude Opus 5.5 <<EMAIL>>"
ABORT = threading.Event()
HEARTBEAT_S = 60
MUTEX_NAME = "Local\\F41_FULL_DV4_full_driver"
EXIT = dict(reason=None, logged=False)
CURRENT = {}
MEM = dict(hold_reason=None, preemptions=0, jvm_priv={}, cell_max={}, cell_n={}, inflight={}, solo_waiting=set())
_LOG = dict(path=None, lock=threading.Lock())
_KEEP = []


def dlog(msg):
    """Driver log line (stdout + raw/FULL_DV4_driver.log). Never raises."""
    line = f"{dt.datetime.now(dt.timezone.utc).isoformat()} {msg}"
    try:
        with _LOG["lock"]:
            try:
                print(line, flush=True)
            except Exception:  # noqa: BLE001
                pass
            if _LOG["path"]:
                with open(_LOG["path"], "a", encoding="utf-8", newline="\n") as f:
                    f.write(line + "\n")
                    f.flush()
                    os.fsync(f.fileno())
    except Exception:  # noqa: BLE001
        pass


def log_exit(reason, tb=None):
    """Every exit path calls this once with a reason (and traceback when there is one)."""
    if EXIT["logged"]:
        if tb:
            dlog(f"EXIT_EXTRA {reason}\n{tb.rstrip()}")
        return
    EXIT["logged"] = True
    EXIT["reason"] = reason
    dlog(f"EXIT pid {os.getpid()} reason: {reason}" + (f"\n{tb.rstrip()}" if tb else ""))


def install_exit_hooks():
    """atexit, Python signals, Win32 console control events, uncaught exceptions in any thread."""
    atexit.register(lambda: log_exit("atexit without an explicit exit reason (interpreter shutdown)"))

    def on_signal(signum, frame):
        name = signal.Signals(signum).name
        log_exit(f"signal {name} ({signum}); current runs {sorted(CURRENT)} -> killing campaign JVMs, hard exit "
                 f"(in-flight runs have no DONE and are quarantined at next start)",
                 "".join(traceback.format_stack(frame)) if frame else None)
        ABORT.set()
        try:
            kill_campaign_jvms(TAG)
        finally:
            os._exit(128 + signum)

    for s in ("SIGINT", "SIGTERM", "SIGBREAK", "SIGABRT"):
        if hasattr(signal, s):
            try:
                signal.signal(getattr(signal, s), on_signal)
            except (ValueError, OSError):
                pass

    if os.name == "nt":
        names = {0: "CTRL_C_EVENT", 1: "CTRL_BREAK_EVENT", 2: "CTRL_CLOSE_EVENT", 5: "CTRL_LOGOFF_EVENT",
                 6: "CTRL_SHUTDOWN_EVENT"}
        proto = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_ulong)

        def on_ctrl(ev):
            log_exit(f"Win32 console control event {names.get(ev, ev)} (console closed / logoff / shutdown / ctrl "
                     f"key); current runs {sorted(CURRENT)}")
            return 0  # let default processing continue

        h = proto(on_ctrl)
        _KEEP.append(h)
        ctypes.windll.kernel32.SetConsoleCtrlHandler(h, 1)

    def excepthook(t, v, tb):
        log_exit(f"uncaught exception in main thread: {t.__name__}: {v}", "".join(traceback.format_exception(t, v, tb)))

    sys.excepthook = excepthook

    def thook(args):
        dlog(f"THREAD_EXCEPTION in {args.thread.name if args.thread else '?'}: {args.exc_type.__name__}: "
             f"{args.exc_value}\n" + "".join(traceback.format_exception(args.exc_type, args.exc_value,
                                                                         args.exc_traceback)).rstrip())

    threading.excepthook = thook


def single_instance():
    """Named mutex: refuse to start a second driver. Returns handle or None if another driver holds it."""
    if os.name != "nt":
        return True
    k = ctypes.windll.kernel32
    k.CreateMutexW.restype = ctypes.c_void_p
    h = k.CreateMutexW(None, 0, MUTEX_NAME)
    if k.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        return None
    _KEEP.append(h)
    return h


class SPS(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte), ("BatteryLifePercent", ctypes.c_byte),
                ("SystemStatusFlag", ctypes.c_byte), ("BatteryLifeTime", ctypes.c_ulong),
                ("BatteryFullLifeTime", ctypes.c_ulong)]


class MSX(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def power():
    s = SPS()
    ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s))
    return dict(ac_line=int(s.ACLineStatus), battery_pct=int(s.BatteryLifePercent))


def free_ram_gb():
    m = MSX()
    m.dwLength = ctypes.sizeof(MSX)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.ullAvailPhys / 2 ** 30


def free_disk_gb(path):
    return shutil.disk_usage(path).free / 1e9


def sqlancer_jvms():
    ps = ("(Get-CimInstance Win32_Process -Filter \"Name='java.exe'\" | Where-Object { $_.CommandLine -like "
          "'*sqlancer.Main*' } | Measure-Object).Count")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=120)
    try:
        return int(r.stdout.strip() or 0)
    except ValueError:
        return -1


def kill_campaign_jvms(tag):
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='java.exe'\" | Where-Object { $_.CommandLine -like '*" + tag +
          "*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=120)


def guard_reason(path):
    p = power()
    if p["ac_line"] != 1:
        return f"power {p} (not on AC)"
    ram = free_ram_gb()
    if ram < MIN_FREE_RAM_GB:
        return f"free physical RAM {ram:.2f} GB < {MIN_FREE_RAM_GB} GB"
    disk = free_disk_gb(path)
    if disk < MIN_FREE_DISK_GB:
        return f"free disk {disk:.1f} GB < {MIN_FREE_DISK_GB} GB"
    return None


def power_disk_reason(path):
    """Guards that still abort everything (battery, disk). RAM is handled by admission / preemption."""
    p = power()
    if p["ac_line"] != 1:
        return f"power {p} (not on AC)"
    disk = free_disk_gb(path)
    if disk < MIN_FREE_DISK_GB:
        return f"free disk {disk:.1f} GB < {MIN_FREE_DISK_GB} GB"
    return None


# ------------------------------------------------------------------------------------------- RAM control (pure)
def run_label(cid, seed, suffix=""):
    return f"{cid} seed {seed}{suffix}"


def run_reserve_gb(cell_max_priv_gb, cell_n_sampled):
    """GB to reserve for one run of a cell: RUN_PEAK_GB until >= 2 DONE runs of the cell were sampled, then
    1.15 x observed max private bytes, clamped to [RUN_MIN_RESERVE_GB, RUN_PEAK_GB]."""
    if not cell_max_priv_gb or cell_n_sampled < 2:
        return RUN_PEAK_GB
    return max(RUN_MIN_RESERVE_GB, min(RUN_PEAK_GB, 1.15 * cell_max_priv_gb))


def admit_decision(free_gb, inflight, max_parallel, cand_reserve_gb, cand_solo=False, solo_waiting_other=False,
                   draining=False):
    """inflight: list of dict(label, priv_gb or None, reserve_gb, solo). Returns (ok, reason)."""
    if draining:
        return False, "drain requested"
    if len(inflight) >= max_parallel:
        return False, f"slots full ({len(inflight)}/{max_parallel})"
    if any(r.get("solo") for r in inflight):
        return False, "a SOLO run is in flight"
    if solo_waiting_other and not cand_solo:
        return False, "a SOLO run is waiting for an empty host"
    if cand_solo and inflight:
        return False, f"SOLO run waits for an empty host ({len(inflight)} in flight)"
    if free_gb < ADMIT_MIN_FREE_GB:
        return False, f"free RAM {free_gb:.2f} GB < admit minimum {ADMIT_MIN_FREE_GB} GB"
    growth = sum(max(0.0, r["reserve_gb"] - (r.get("priv_gb") or 0.0)) for r in inflight)
    proj = free_gb - growth - cand_reserve_gb
    if proj < ADMIT_RESERVE_GB:
        return False, (f"projected free {proj:.2f} GB < reserve {ADMIT_RESERVE_GB} GB (free {free_gb:.2f}, in-flight "
                       f"growth {growth:.2f}, new run {cand_reserve_gb:.2f})")
    return True, f"projected free {proj:.2f} GB"


def memory_action(free_gb, below_n, inflight, now_ts, last_preempt_ts):
    """inflight: list of dict(label, start_ts, solo). Returns ("none"|"abort_all"|"preempt", label_or_reason)."""
    if free_gb < EMERGENCY_FLOOR_GB:
        return "abort_all", f"free RAM {free_gb:.2f} GB < emergency floor {EMERGENCY_FLOOR_GB} GB"
    if free_gb >= HARD_FLOOR_GB or below_n < PREEMPT_CONFIRM:
        return "none", ""
    if last_preempt_ts is not None and now_ts - last_preempt_ts < PREEMPT_COOLDOWN_S:
        return "none", "preempt cooldown"
    cands = sorted((r for r in inflight if not r.get("solo")), key=lambda r: r["start_ts"], reverse=True)
    if not cands:
        return "none", "only SOLO runs in flight; waiting (emergency floor still applies)"
    return "preempt", cands[0]["label"]


def env_abort_counts(qlog_path):
    """{(cell_id, 'seed_<s>[_rerun1]'): n} from FULL_DV4_quarantine.log (PARTIAL and PREEMPTED lines)."""
    out = collections.Counter()
    if not os.path.exists(qlog_path):
        return out
    pat = re.compile(r"(FULL_DV4_[^\\/ ]+)[\\/][^ ]*?(seed_\d+(?:_rerun1)?) ->")
    with open(qlog_path, encoding="utf-8") as fh:
        for ln in fh:
            m = pat.search(ln)
            if m:
                out[(m.group(1), m.group(2))] += 1
    return out


def campaign_jvm_mem():
    """{run label: private GB} for live campaign SQLancer JVMs (matched via the argfile path in the command line)."""
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='java.exe'\" | Where-Object { $_.CommandLine -like '*" + TAG +
          "*sqlancer.Main*' } | ForEach-Object { \"$($_.PrivatePageCount)`t$($_.CommandLine)\" }")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, text=True,
                       timeout=120, creationflags=0x08000000 if os.name == "nt" else 0)
    pat = re.compile(r"[\\/](" + TAG + r"_[^\\/]+)[\\/][^\"]*?[\\/]seed_(\d+)(_rerun1)?[\\/]classpath\.argfile")
    out = {}
    for ln in r.stdout.splitlines():
        if "\t" not in ln:
            continue
        b, cmd = ln.split("\t", 1)
        m = pat.search(cmd)
        if m and b.strip().isdigit():
            out[run_label(m.group(1), m.group(2), m.group(3) or "")] = int(b) / 2 ** 30
    return out


def kill_run_jvm(cid, seed, suffix):
    """Kill the one campaign JVM of this run; returns the number of processes stopped."""
    pat = f"*\\{cid}\\*\\seed_{seed}{suffix}\\classpath.argfile*"
    ps = ("$n=0; Get-CimInstance Win32_Process -Filter \"Name='java.exe'\" | Where-Object { $_.CommandLine -like '" +
          pat + "' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force; $n++ }; $n")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, text=True,
                       timeout=120, creationflags=0x08000000 if os.name == "nt" else 0)
    try:
        return int((r.stdout.strip().splitlines() or ["0"])[-1])
    except ValueError:
        return -1


def utc_stamp():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def atomic_write(path, text):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


# ----------------------------------------------------------------------------------------------------------- cells
def load_base():
    return json.load(open(os.path.join(EXP, "pilot", "pilot_base_config.json"), encoding="utf-8"))


def builds_by_unit():
    out = {}
    for line in open(os.path.join(EXP, "builds", "build_results.jsonl"), encoding="utf-8"):
        r = json.loads(line)
        if r.get("status") == "ok" and r.get("role") in ("parent", "fix"):
            out.setdefault(r["unit"], {})[r["role"]] = f"{r['checkin'][:16]}_{r['tag']}"
    return out


def unit_cell(unit, oracle, bmap):
    pb, fb = bmap[unit]["parent"], bmap[unit]["fix"]
    tag = pb.rsplit("_", 1)[1]
    assert fb.rsplit("_", 1)[1] == tag, (unit, pb, fb)
    jar = os.path.join(TOOLS, "jdbc_nonative", f"sqlite-jdbc-{tag}-nonative.jar")
    bdir = lambda b: os.path.join(TOOLS, "builds", b).replace("\\", "/")  # noqa: E731
    return dict(bug_id=unit, unit=unit[:9], oracle=oracle, buggy_jar=tag, fixed_jar=tag, sut_jar=jar, fixed_sut_jar=jar,
                parent_build=pb, fix_build=fb, pair=unit,
                jvm_props=[f"-Dorg.sqlite.lib.path={bdir(pb)}", "-Dorg.sqlite.lib.name=sqlitejdbc.dll"],
                matcher_extra=["--buggy-lib", bdir(pb), "--fixed-lib", bdir(fb)])


def used_seeds_in(top_dirs, skip_prefixes=(TAG, "_quarantine_")):
    s = set()
    for top in top_dirs:
        for root, dirs, files in os.walk(top):
            dirs[:] = [d for d in dirs if d not in ("databases", "logs") and not (
                os.path.normpath(root) == os.path.normpath(os.path.join(EXP, "raw")) and d.startswith(skip_prefixes))]
            if "cmd.json" in files:
                s.add(int(json.load(open(os.path.join(root, "cmd.json"), encoding="utf-8"))["cell"]["seed"]))
    return s


def build_plan():
    sel = json.load(open(os.path.join(EXP, "pilot", "minipilot_r6_cells.json"), encoding="utf-8"))
    sd = json.load(open(os.path.join(EXP, "dv4", "full_study_seeds_dv4.json"), encoding="utf-8"))
    seeds = [int(x) for x in sd["seeds"]]
    assert len(seeds) == 20 and len(set(seeds)) == 20, "DV4 seeds: need 20 distinct"
    forb = set(int(x) for x in sd["forbidden"])
    assert not set(seeds) & forb, "DV4 seeds overlap forbidden list"
    used = used_seeds_in([os.path.join(EXP, "raw"), os.path.join(EXP, "smoke"), os.path.join(EXP, "pilot")])
    assert not set(seeds) & used, f"DV4 seeds overlap cmd.json seeds {sorted(set(seeds) & used)}"
    units = sorted(u for b in ("A", "B", "C") for u in sel["selected"][b])
    assert len(units) == 9
    bmap = builds_by_unit()
    cells = [unit_cell(u, o, bmap) for u in units for o in ORACLES]
    cells.sort(key=lambda c: (c["bug_id"], c["oracle"]))
    assert len({(c["bug_id"], c["oracle"]) for c in cells}) == 27
    triples = [(c["parent_build"], c["oracle"], s) for c in cells for s in seeds]
    assert len(triples) == 540 and len(set(triples)) == 540, "duplicated (SUT, oracle, seed) triple"
    for d in sel["drawn"]:  # cross-check against the mini-pilot cells built by dv3_select.py
        mine = unit_cell(d["bug_id"], d["oracle"], bmap)
        for k in ("parent_build", "fix_build", "sut_jar", "fixed_sut_jar", "jvm_props", "matcher_extra"):
            assert mine[k] == d[k], (d["bug_id"], k, mine[k], d[k])
    order = list(cells)
    random.Random(41).shuffle(order)
    for i, c in enumerate(order, 1):
        c["order"] = i
        c["cell_id"] = f"{TAG}_{c['unit']}_{c['oracle']}"
    return dict(rule="06_reviews/full_study_runbook.md s1; DEVIATIONS.md DV4 items 2, 3, 6", seeds=seeds,
                seeds_source="dv4/full_study_seeds_dv4.json", n_cells=27, n_runs=540, tau_s=1800,
                cell_order_rule="sorted by (unit, oracle), then random.Random(41).shuffle",
                asserts=dict(seeds_distinct=20, overlap_forbidden=0, overlap_cmd_json_seeds=0, distinct_unit_oracle=27,
                             duplicated_sut_oracle_seed=0, minipilot_cells_crosschecked=len(sel["drawn"]),
                             cmd_json_seeds_scanned=len(used)),
                cells=order)


def cell_cfg(base, cell, seeds, timeout_s, matcher=True, cpus=(8, 9, 10, 11)):
    jar, fixed = cell["sut_jar"], cell["fixed_sut_jar"]
    cfg = dict(sqlancer_jar=base["sqlancer_jar"], lib_dir=base["lib_dir"], java=base["java"], xmx="2g",
               timeout_s=timeout_s, seeds=seeds, num_tries=1000000, prune_cur_logs=True, print_progress=True,
               targets=[dict(dbms="sqlite3", version=cell["buggy_jar"], jdbc_jar=jar, oracles=[cell["oracle"]],
                             exclude_lib_prefixes=["sqlite-jdbc", "duckdb_jdbc"], jvm_props=cell["jvm_props"])],
               jar_manifest={base["sqlancer_jar"]: base["jar_sha256"]["sqlancer"]})
    if matcher:
        cfg["matcher_cmd"] = [base["python"], "-I", os.path.join(HERE, "sqlancer_matcher.py"), "--java", base["java"],
                              "--classes", base["matcher_classes"], "--buggy-jar", jar, "--fixed-jar", fixed,
                              "--cpus", ",".join(map(str, cpus))] + cell["matcher_extra"]
    return cfg


def cell_env(cfg, cell):
    env = rc.environment(cfg)
    env["power_at_start"] = power()
    env["dv3_dll_sha256"] = {b: rc.sha256_file(os.path.join(TOOLS, "builds", b, "sqlitejdbc.dll"))
                             for b in (cell["parent_build"], cell["fix_build"])}
    rc.verify_jar_manifest(cfg, env)
    return env


# ----------------------------------------------------------------------------------------------------------- git
def git(args, check=True, **kw):
    return subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.safecrlf=false"] + args, cwd=TOPIC,
                          capture_output=True, text=True, check=check, **kw)


def _pathspec_file(rel):
    """NUL-separated pathspec file outside the repo (avoids WinError 206 on ~2,100-path command lines)."""
    fd, path = tempfile.mkstemp(prefix="f41_pathspec_", suffix=".txt")
    with os.fdopen(fd, "wb") as f:
        f.write(b"\0".join(r.encode("utf-8") for r in rel) + b"\0")
    return path


def unstage(rel, log):
    """Remove these paths from the shared index again (new files -> untracked; tracked -> back to HEAD)."""
    ps = _pathspec_file(rel)
    try:
        r = git(["restore", "--staged", f"--pathspec-from-file={ps}", "--pathspec-file-nul"], check=False)
        log(f"UNSTAGE {len(rel)} paths rc {r.returncode} {(r.stderr or '').strip()[:200]}")
        return r.returncode == 0
    finally:
        os.remove(ps)


def commit_paths(files, msg, log, retries=20):
    """files: absolute paths. git add -f + git commit --only of exactly these paths, via --pathspec-from-file (no long
    command line). On final failure the paths are unstaged so the shared index is never left dirty."""
    rel = [os.path.relpath(f, TOPIC).replace(os.sep, "/") for f in files]
    ps = _pathspec_file(rel)
    fd, mf = tempfile.mkstemp(prefix="f41_commitmsg_", suffix=".txt")
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        f.write(msg)
    try:
        for attempt in range(retries):
            try:
                git(["add", "-f", f"--pathspec-from-file={ps}", "--pathspec-file-nul"])
                git(["commit", "--only", "-F", mf, f"--pathspec-from-file={ps}", "--pathspec-file-nul"])
                return git(["rev-parse", "--short", "HEAD"]).stdout.strip()
            except (subprocess.CalledProcessError, OSError) as e:
                err = ((getattr(e, "stderr", "") or "") + (getattr(e, "stdout", "") or "")) or repr(e)
                log(f"git attempt {attempt + 1} failed: {err.strip()[:300]}")
                time.sleep(30)
        log(f"COMMIT_FAILED after {retries} attempts; unstaging {len(rel)} paths")
        unstage(rel, log)
        return None
    finally:
        os.remove(ps)
        os.remove(mf)


def staged_sha256(rel_paths, rev=""):
    """SHA256 of index blobs (rev="") or of rev:path blobs, one `git cat-file --batch` process."""
    prefix = git(["rev-parse", "--show-prefix"]).stdout.strip()
    p = subprocess.Popen(["git", "cat-file", "--batch"], cwd=TOPIC, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    out = {}
    try:
        for r in rel_paths:
            p.stdin.write(f"{rev}:{prefix}{r}\n".encode("utf-8"))
            p.stdin.flush()
            head = p.stdout.readline().decode("utf-8").split()
            if len(head) < 3 or head[1] != "blob":
                raise RuntimeError(f"cat-file: no blob for {rev}:{r} ({head})")
            blob = p.stdout.read(int(head[2]))
            p.stdout.read(1)
            out[r] = hashlib.sha256(blob).hexdigest()
    finally:
        p.stdin.close()
        p.wait()
    return out


def commit_cell(raw_run, msg, log):
    tracked, local = [], []
    for root, dirs, files in os.walk(raw_run):
        for f in files:
            p = os.path.join(root, f)
            rel_in = os.path.relpath(p, raw_run).replace(os.sep, "/")
            if "/databases/" in "/" + rel_in or f.endswith("-cur.log") or f.endswith(".tmp"):
                local.append((rel_in, p))
            elif f not in ("SHA256SUMS.txt", "LOCAL_ONLY_SHA256.txt"):
                tracked.append(p)
    lo = os.path.join(raw_run, "LOCAL_ONLY_SHA256.txt")
    atomic_write(lo, "".join(f"{rc.sha256_file(p)} *{r}\n" for r, p in sorted(local)))
    tracked.append(lo)
    rel = [os.path.relpath(f, TOPIC).replace(os.sep, "/") for f in tracked]
    sums_path = os.path.join(raw_run, "SHA256SUMS.txt")
    all_rel = rel + [os.path.relpath(sums_path, TOPIC).replace(os.sep, "/")]
    try:
        ps = _pathspec_file(rel)
        try:
            for attempt in range(20):
                try:
                    git(["add", "-f", f"--pathspec-from-file={ps}", "--pathspec-file-nul"])
                    break
                except subprocess.CalledProcessError as e:
                    log(f"git add attempt {attempt + 1} failed: {(e.stderr or '').strip()[:200]}")
                    time.sleep(30)
            else:
                raise RuntimeError("git add failed 20 times")
        finally:
            os.remove(ps)
        sums = staged_sha256(rel)
        base_rel = os.path.relpath(raw_run, TOPIC).replace(os.sep, "/") + "/"
        atomic_write(sums_path, "".join(f"{h} *{r[len(base_rel):]}\n" for r, h in sorted(sums.items())))
        sha = commit_paths(tracked + [sums_path], msg, log)
    except Exception as e:  # noqa: BLE001
        log(f"COMMIT_FAILED {os.path.basename(raw_run)}: {type(e).__name__}: {e}\n" + traceback.format_exc().rstrip())
        unstage(all_rel, log)
        return None
    if sha:  # verify against the committed blobs (no worktree)
        got = staged_sha256(rel, rev="HEAD")
        bad = sum(got[r] != h for r, h in sums.items())
        log(f"COMMIT {os.path.basename(raw_run)} {sha} files {len(rel) + 1} post-commit sha256 mismatches {bad}")
    else:
        log(f"COMMIT_FAILED {os.path.basename(raw_run)} (paths unstaged)")
    return sha


# ----------------------------------------------------------------------------------------------------------- run
def run_one(cfg, raw_run, c, cpus, log):
    r = rc.run_cell(cfg, raw_run, c, cpus, True, False)
    d = rc.cell_dir(raw_run, c)
    th = tp.summary(os.path.join(d, "stdout.log"), r["start_wall_epoch"])
    atomic_write(os.path.join(d, "throughput.json"), json.dumps(th, indent=1))
    return r, th, d


def smoke(a):
    base = load_base()
    bmap = builds_by_unit()
    cell = unit_cell("sqlb-0127-7bdbdf0834", "NoREC", bmap)
    out = os.path.join(EXP, "smoke", "SMOKE_DV4_throughput")
    if os.path.exists(out):
        raise SystemExit(f"refusing to reuse {out}")
    why = guard_reason(EXP)
    if why:
        raise SystemExit("ABORT before smoke: " + why)
    os.makedirs(out)
    cpus = rc.parse_cpus(a.affinity)
    cfg = cell_cfg(base, cell, [1], a.smoke_seconds, matcher=False, cpus=cpus)
    env = cell_env(cfg, cell)
    json.dump(env, open(os.path.join(out, "environment.json"), "w", encoding="utf-8"), indent=1)
    c = rc.expand_plan(cfg)[0]
    json.dump(dict(smoke_cell=cell, run=c, config=cfg, rule="DV4 item 3 smoke: 900 s, matcher off, seed 1, "
                   "B(P_0127) x NoREC; PASS iff stdout non-empty AND >= 14 windows AND flag() returns a value"),
              open(os.path.join(out, "plan.json"), "w", encoding="utf-8"), indent=1)
    r, th, d = run_one(cfg, out, c, cpus, print)
    size = os.path.getsize(os.path.join(d, "stdout.log"))
    ok = size > 0 and th["n_windows"] >= 14 and th["flag"] in (True, False, "too_short")
    res = dict(verdict="PASS" if ok else "FAIL", stdout_bytes=size, n_windows=th["n_windows"], flag=th["flag"],
               n_progress_lines=th["n_progress_lines"], first_line_offset_s=th["first_line_offset_s"],
               exit_code=r["exit_code"], stop_reason=r["stop_reason"], run_wall_s=round(
                   r["end_wall_epoch"] - r["start_wall_epoch"], 1), suspend_suspected=r["suspend_suspected"])
    json.dump(res, open(os.path.join(out, "smoke_result.json"), "w", encoding="utf-8"), indent=1)
    print(json.dumps(res))
    return 0 if ok else 3


def scan_state(plan, base, cpus, a, raw_root, log, dry):
    """Resume scan. dry=True: report what would be quarantined/pending; moves and writes nothing."""
    seeds = plan["seeds"]
    qlog = os.path.join(raw_root, f"{TAG}_quarantine.log")
    qdir = None
    would_quarantine = []
    state = collections.OrderedDict()
    for cell in plan["cells"]:
        raw_run = os.path.join(raw_root, cell["cell_id"])
        st = dict(cell=cell, raw_run=raw_run, pending=collections.deque(), running=0, done=False, results=[])
        state[cell["cell_id"]] = st
        if os.path.exists(os.path.join(raw_run, "CELL_DONE")):
            st["done"] = True
            continue
        cfg = cell_cfg(base, cell, seeds, plan["tau_s"], cpus=cpus)
        st["cfg"] = cfg
        runs = rc.expand_plan(cfg)
        odir = os.path.join(raw_run, f"sqlite3-{cell['buggy_jar']}", cell["oracle"])
        if os.path.isdir(odir):
            for name in sorted(os.listdir(odir)):
                d = os.path.join(odir, name)
                if os.path.isdir(d) and not os.path.exists(os.path.join(d, "DONE")):
                    if dry:
                        would_quarantine.append(os.path.relpath(d, raw_root).replace(os.sep, "/"))
                        continue
                    if qdir is None:
                        qdir = os.path.join(raw_root, f"_quarantine_{utc_stamp()}")
                    dest = os.path.join(qdir, cell["cell_id"], name)
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    shutil.move(d, dest)
                    msg = f"{rc.now_iso()} PARTIAL (no DONE at start-up) {os.path.relpath(d, raw_root)} -> " \
                          f"{os.path.relpath(dest, raw_root)}\n"
                    open(qlog, "a", encoding="utf-8", newline="\n").write(msg)
                    log("QUARANTINE " + msg.strip())
        for c in runs:
            d = rc.cell_dir(raw_run, c)
            if os.path.exists(os.path.join(d, "DONE")):
                dn = json.load(open(os.path.join(d, "DONE"), encoding="utf-8"))
                st["results"].append(dn)
                rr = dict(c, run_suffix="_rerun1")
                if dn.get("rerun_reason") and not os.path.exists(os.path.join(rc.cell_dir(raw_run, rr), "DONE")):
                    st["pending"].append(rr)
            else:
                st["pending"].append(c)
        for c in runs:  # rerun1 already DONE
            rd = rc.cell_dir(raw_run, dict(c, run_suffix="_rerun1"))
            if os.path.exists(os.path.join(rd, "DONE")):
                st["results"].append(json.load(open(os.path.join(rd, "DONE"), encoding="utf-8")))
        if not dry and not os.path.exists(os.path.join(raw_run, "plan.json")):
            os.makedirs(raw_run, exist_ok=True)
            json.dump(cell_env(cfg, cell), open(os.path.join(raw_run, "environment.json"), "w", encoding="utf-8"),
                      indent=1)
            json.dump(dict(full_cell=cell, runs=runs, config=cfg, max_parallel=a.max_parallel, affinity=cpus,
                           below_normal=True, queue="cells in FULL_DV4_plan.json order, seeds in index order, "
                           "rerun1 appended at the end of its cell"),
                      open(os.path.join(raw_run, "plan.json"), "w", encoding="utf-8"), indent=1)
    return state, would_quarantine


def resume_plan(a):
    """Dry resume report (no JVM, no moves, no writes)."""
    raw_root = os.path.join(EXP, "raw")
    plan = json.load(open(os.path.join(raw_root, f"{TAG}_plan.json"), encoding="utf-8"))
    state, wq = scan_state(plan, load_base(), rc.parse_cpus(a.affinity), a, raw_root, print, dry=True)
    cells = []
    for cid, st in state.items():
        n_done = sum(1 for r in st["results"] if not r.get("run_suffix"))
        n_rer_done = sum(1 for r in st["results"] if r.get("run_suffix"))
        p = list(st["pending"])
        cells.append(dict(cell=cid, cell_done=st["done"], base_runs_done=n_done, rerun1_done=n_rer_done,
                          pending_base=sum(1 for c in p if not c.get("run_suffix")),
                          pending_rerun1=[c["seed"] for c in p if c.get("run_suffix")]))
    out = dict(would_quarantine=wq, cells_done=sum(s["done"] for s in state.values()),
               pending_total=sum(len(s["pending"]) for s in state.values()),
               pending_base_total=sum(c["pending_base"] for c in cells),
               pending_rerun1_total=sum(len(c["pending_rerun1"]) for c in cells),
               base_runs_done_total=sum(c["base_runs_done"] for c in cells),
               cells=[c for c in cells if c["base_runs_done"] or c["rerun1_done"] or c["cell_done"]] +
               [dict(other_cells_untouched=sum(1 for c in cells if not (c["base_runs_done"] or c["rerun1_done"] or
                                                                         c["cell_done"])))])
    print(json.dumps(out, indent=1))
    return 0


def run(a):
    raw_root = os.path.join(EXP, "raw")
    _LOG["path"] = os.path.join(raw_root, f"{TAG}_driver.log")
    install_exit_hooks()
    log = dlog
    if not single_instance():
        log_exit(f"refused: another full_driver holds mutex {MUTEX_NAME} (single-driver guard)")
        return 4
    try:
        rcode = _run(a, raw_root, log)
    except BaseException as e:  # noqa: BLE001
        if not isinstance(e, SystemExit):
            log_exit(f"exception in run(): {type(e).__name__}: {e}", traceback.format_exc())
            ABORT.set()
            kill_campaign_jvms(TAG)
        raise
    return rcode


def heartbeat(raw_root, a):
    hb = os.path.join(raw_root, f"{TAG}_heartbeat.json")
    hbl = os.path.join(raw_root, f"{TAG}_heartbeat.log")
    while not ABORT.is_set():
        try:
            p = power()
            rec = dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(), pid=os.getpid(),
                       current_runs=sorted(CURRENT), n_current=len(CURRENT), free_ram_gb=round(free_ram_gb(), 2),
                       free_disk_gb=round(free_disk_gb(raw_root), 1), ac_line=p["ac_line"],
                       battery_pct=p["battery_pct"], interval_s=HEARTBEAT_S,
                       admission_hold=MEM.get("hold_reason"), preemptions=MEM.get("preemptions", 0),
                       jvm_private_gb={k: round(v, 2) for k, v in dict(MEM.get("jvm_priv") or {}).items()},
                       solo_waiting=sorted(MEM.get("solo_waiting") or ()),
                       drain=os.path.exists(os.path.join(raw_root, f"{TAG}_DRAIN")))
            atomic_write(hb, json.dumps(rec, indent=1))
            with open(hbl, "a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(rec) + "\n")
        except Exception as e:  # noqa: BLE001
            dlog(f"HEARTBEAT_ERROR {type(e).__name__}: {e}")
        ABORT.wait(HEARTBEAT_S)


def _run(a, raw_root, log):
    plan_path = os.path.join(raw_root, f"{TAG}_plan.json")
    plan = json.load(open(plan_path, encoding="utf-8"))
    base = load_base()
    cpus = rc.parse_cpus(a.affinity)
    atomic_write(os.path.join(raw_root, f"{TAG}_driver.pid"),
                 json.dumps(dict(pid=os.getpid(), started=rc.now_iso()), indent=1))
    log(f"start pid {os.getpid()} power {power()} free_ram_gb {free_ram_gb():.1f} free_disk_gb "
        f"{free_disk_gb(raw_root):.1f} affinity {cpus} max_parallel {a.max_parallel} heartbeat {HEARTBEAT_S}s "
        f"RAM control admit>={ADMIT_MIN_FREE_GB} reserve>={ADMIT_RESERVE_GB} peak {RUN_PEAK_GB} hard {HARD_FLOOR_GB} "
        f"emergency {EMERGENCY_FLOOR_GB} solo_after {SOLO_AFTER_ENV_ABORTS}")
    why = power_disk_reason(raw_root)
    if why:
        log("ABORT before start: " + why)
        log_exit("guard before start: " + why)
        return 2
    state, _ = scan_state(plan, base, cpus, a, raw_root, log, dry=False)
    n_left = sum(len(s["pending"]) for s in state.values())
    log(f"resume: cells done {sum(s['done'] for s in state.values())}/27, runs pending {n_left}")
    rc.ensure_gitattributes(EXP)
    qlog = os.path.join(raw_root, f"{TAG}_quarantine.log")
    drain_path = os.path.join(raw_root, f"{TAG}_DRAIN")
    envab = env_abort_counts(qlog)
    MEM.update(hold_reason=None, preemptions=0, jvm_priv={}, cell_max={}, cell_n={}, inflight={}, solo_waiting=set())
    cond = threading.Condition()
    admit_lock = threading.Lock()
    preempted = set()

    def is_solo(cid, c):
        return envab[(cid, f"seed_{c['seed']}{c.get('run_suffix', '')}")] >= SOLO_AFTER_ENV_ABORTS

    def reserve_for(cid):
        return run_reserve_gb(MEM["cell_max"].get(cid), MEM["cell_n"].get(cid, 0))

    def inflight_view():
        return [dict(label=l, priv_gb=MEM["jvm_priv"].get(l), reserve_gb=reserve_for(r["cid"]), solo=r["solo"],
                     start_ts=r["start_ts"]) for l, r in list(MEM["inflight"].items())]

    def sample_mem():
        try:
            m = campaign_jvm_mem()
        except Exception as e:  # noqa: BLE001
            dlog(f"MEM_SAMPLE_ERROR {type(e).__name__}: {e}")
            return
        MEM["jvm_priv"] = m
        for l, g in m.items():
            r = MEM["inflight"].get(l)
            if r:
                r["max_priv"] = max(r.get("max_priv", 0.0), g)

    threading.Thread(target=heartbeat, args=(raw_root, a), name="heartbeat", daemon=True).start()

    def guard():
        below, last_pre, last_mem = 0, None, 0.0
        while not ABORT.is_set():
            w = power_disk_reason(raw_root)
            if w:
                log(f"ABORT: {w} -> killing campaign JVMs")
                ABORT.set()
                kill_campaign_jvms(TAG)
                with cond:
                    cond.notify_all()
                return
            free = free_ram_gb()
            below = below + 1 if free < HARD_FLOOR_GB else 0
            now = time.time()
            if now - last_mem >= MEM_SAMPLE_S or below:
                sample_mem()
                last_mem = now
            live = [v for v in inflight_view() if v["label"] in MEM["jvm_priv"]]
            act, arg = memory_action(free, below, live, now, last_pre)
            if act == "abort_all":
                log(f"ABORT: {arg} -> killing campaign JVMs (emergency floor)")
                ABORT.set()
                kill_campaign_jvms(TAG)
                with cond:
                    cond.notify_all()
                return
            if act == "preempt":
                r = MEM["inflight"].get(arg)
                if r:
                    preempted.add(arg)
                    n = kill_run_jvm(r["cid"], r["seed"], r["suffix"])
                    last_pre = now
                    MEM["preemptions"] += 1
                    log(f"PREEMPT {arg}: free RAM {free:.2f} GB < hard floor {HARD_FLOOR_GB} GB on {below} samples; "
                        f"youngest non-solo run (age {now - r['start_ts']:.0f} s); JVMs stopped {n}; "
                        f"in flight {sorted(MEM['inflight'])}")
                    if n < 1:
                        preempted.discard(arg)
            time.sleep(GUARD_SAMPLE_S)

    threading.Thread(target=guard, name="guard", daemon=True).start()

    def next_job():
        with cond:
            while not ABORT.is_set():
                if os.path.exists(drain_path):
                    return None
                for cid, st in state.items():
                    if not st["done"] and st["pending"]:
                        st["running"] += 1
                        return cid, st["pending"].popleft()
                if all(st["done"] or (not st["pending"] and st["running"] == 0) for st in state.values()):
                    return None
                cond.wait(WAIT_S)
            return None

    def admit(cid, c, label):
        """Block until the run may start. Returns True when admitted (and registered in MEM['inflight'])."""
        solo = is_solo(cid, c)
        last_reason = None
        try:
            while not ABORT.is_set():
                draining = os.path.exists(drain_path)
                if draining:
                    return False
                with admit_lock:
                    if solo:
                        MEM["solo_waiting"].add(label)
                    n_ext = sqlancer_jvms()
                    view = inflight_view()
                    if n_ext > len(view):
                        view = view + [dict(label="(foreign sqlancer JVM)", priv_gb=None, reserve_gb=RUN_PEAK_GB,
                                            solo=False, start_ts=time.time())] * (n_ext - len(view))
                    ok, reason = admit_decision(free_ram_gb(), view, a.max_parallel, reserve_for(cid), solo,
                                                bool(MEM["solo_waiting"] - {label}), draining)
                    if ok:
                        MEM["solo_waiting"].discard(label)
                        MEM["inflight"][label] = dict(cid=cid, seed=c["seed"], suffix=c.get("run_suffix", ""),
                                                      solo=solo, start_ts=time.time(), n_at_start=len(view))
                        MEM["hold_reason"] = None
                        if last_reason:
                            log(f"ADMIT {label} after hold ({last_reason})")
                        if solo:
                            log(f"SOLO {label}: {envab[(cid, 'seed_' + str(c['seed']) + c.get('run_suffix', ''))]} "
                                f"environmental aborts -> runs alone")
                        return True
                if reason != last_reason and not reason.startswith("slots full"):
                    log(f"HOLD {label}: {reason}")
                last_reason = reason
                MEM["hold_reason"] = reason
                with cond:
                    cond.wait(WAIT_S)
            return False
        finally:
            MEM["solo_waiting"].discard(label)

    def finish_cell(st):
        raw_run = st["raw_run"]
        rc.write_readme(raw_run, st["cfg"], json.load(open(os.path.join(raw_run, "environment.json"),
                                                           encoding="utf-8")), st["results"])
        atomic_write(os.path.join(raw_run, "CELL_DONE"), rc.now_iso() + "\n")
        st["done"] = True
        cell = st["cell"]
        n_ev = sum(1 for r in st["results"] if r.get("stop_reason") == "matched_rediscovery")
        n_fl = sum(1 for r in st["results"] if r.get("flag") is True)
        log(f"CELL_DONE {cell['cell_id']} runs {len(st['results'])} matched_stops {n_ev} flagged {n_fl}")
        msg = (f"specs_learning/F41: DV4 full-study cell {cell['order']}/27 {cell['unit']} x {cell['oracle']} "
               f"(SUT B(P)={cell['parent_build'][:8]}, discriminator B(F)={cell['fix_build'][:8]}, 20 runs x tau "
               f"1800 s, {len(st['results'])} run folders, matched stops {n_ev}, throughput-flagged {n_fl}); "
               f"SHA256SUMS from staged index; DBs and -cur.log local-only\n\n{CO_AUTHOR}\n")
        commit_cell(raw_run, msg, log)

    def quarantine_preempted(cid, d, label):
        qdir = os.path.join(raw_root, f"_quarantine_{utc_stamp()}")
        dest = os.path.join(qdir, cid, os.path.basename(d))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.move(d, dest)
        msg = (f"{rc.now_iso()} PREEMPTED (free RAM under hard floor {HARD_FLOOR_GB} GB; youngest in-flight run) "
               f"{os.path.relpath(d, raw_root)} -> {os.path.relpath(dest, raw_root)}\n")
        with open(qlog, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(msg)
        envab[(cid, os.path.basename(d))] += 1
        log("QUARANTINE " + msg.strip())

    def worker():
        while True:
            j = next_job()
            if j is None:
                return
            cid, c = j
            st = state[cid]
            ok = False
            requeue = False
            label = run_label(cid, c["seed"], c.get("run_suffix", ""))
            try:
                if not admit(cid, c, label):
                    requeue = True
                    continue
                why = power_disk_reason(raw_root)
                if why:
                    if not ABORT.is_set():
                        log(f"ABORT at run start: {why}")
                        ABORT.set()
                        kill_campaign_jvms(TAG)
                if ABORT.is_set():
                    MEM["inflight"].pop(label, None)
                    requeue = True
                    continue
                log(f"START {label}")
                CURRENT[label] = rc.now_iso()
                try:
                    r, th, d = run_one(st["cfg"], st["raw_run"], c, cpus, log)
                finally:
                    CURRENT.pop(label, None)
                    info = MEM["inflight"].pop(label, None)
                if label in preempted and r["stop_reason"] != "matched_rediscovery":
                    preempted.discard(label)
                    log(f"PREEMPTED {label} (rc {r['exit_code']}; no DONE; quarantined now and re-queued at the front "
                        f"of its cell, same seed, from scratch)")
                    quarantine_preempted(cid, d, label)
                    requeue = True
                    continue
                preempted.discard(label)
                if ABORT.is_set():
                    log(f"ABORTED {label} (no DONE; quarantined at next start)")
                    continue
                reason = None
                if not c.get("run_suffix"):
                    if r["suspend_suspected"]:
                        reason = "host_sleep_gap"
                    elif th["flag"] is True:
                        reason = "throughput_flag"
                dn = dict(seed=c["seed"], run_suffix=c.get("run_suffix", ""), stop_reason=r["stop_reason"],
                          exit_code=r["exit_code"], run_wall_s=round(r["end_wall_epoch"] - r["start_wall_epoch"], 1),
                          wall_minus_monotonic_s=round(r["wall_minus_monotonic_s"], 3),
                          suspend_suspected=r["suspend_suspected"], flag=th["flag"], n_windows=th["n_windows"],
                          rerun_reason=reason, done_at=rc.now_iso(),
                          ops=dict(max_private_gb=round((info or {}).get("max_priv", 0.0), 3),
                                   solo=bool((info or {}).get("solo")),
                                   inflight_at_admission=(info or {}).get("n_at_start"),
                                   env_aborts_before=envab[(cid, os.path.basename(d))]))
                atomic_write(os.path.join(d, "DONE"), json.dumps(dn, indent=1))
                ok = True
                if info and info.get("max_priv"):
                    MEM["cell_max"][cid] = max(MEM["cell_max"].get(cid, 0.0), info["max_priv"])
                    MEM["cell_n"][cid] = MEM["cell_n"].get(cid, 0) + 1
                log(f"END   {label} reason {r['stop_reason']} rc {r['exit_code']} gap "
                    f"{r['wall_minus_monotonic_s']:.2f} windows {th['n_windows']} flag {th['flag']} max_private_gb "
                    f"{dn['ops']['max_private_gb']}" + (f" -> RERUN1 queued ({reason})" if reason else ""))
                with cond:
                    st["results"].append(dn)
                    if reason:
                        st["pending"].append(dict(c, run_suffix="_rerun1"))
            except Exception as e:  # noqa: BLE001
                MEM["inflight"].pop(label, None)
                log(f"RUN_ERROR {cid} seed {c['seed']}{c.get('run_suffix', '')}: {type(e).__name__}: {e}\n"
                    + traceback.format_exc().rstrip())
            finally:
                fin = False
                with cond:
                    if requeue:
                        st["pending"].appendleft(c)
                    st["running"] -= 1
                    if ok and not st["pending"] and st["running"] == 0 and not st["done"] and not ABORT.is_set():
                        fin = True
                    cond.notify_all()
                if fin:
                    try:
                        finish_cell(st)
                    except Exception as e:  # noqa: BLE001
                        log(f"FINISH_CELL_ERROR {cid}: {type(e).__name__}: {e}\n" + traceback.format_exc().rstrip())

    ts = [threading.Thread(target=worker, name=f"worker{i}") for i in range(a.max_parallel)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    n_done = sum(s["done"] for s in state.values())
    aborted = ABORT.is_set()
    drained = os.path.exists(drain_path) and not aborted
    log(f"driver finished cells done {n_done}/27" + (" (ABORTED)" if aborted else "") + (" (DRAINED)" if drained else ""))
    ABORT.set()
    log_exit(f"normal return: workers joined, cells done {n_done}/27" +
             (" (guard ABORT earlier in this log)" if aborted else "") +
             (f" (drain: {TAG}_DRAIN present, no run in flight)" if drained else ""))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["plan", "smoke", "run", "resume-plan"])
    ap.add_argument("--max-parallel", type=int, default=4)
    ap.add_argument("--affinity", default="8-11")
    ap.add_argument("--smoke-seconds", type=int, default=900)
    a = ap.parse_args()
    if a.max_parallel > 4:
        raise SystemExit("guard: at most 4 SQLancer JVMs")
    if a.cmd == "plan":
        p = build_plan()
        path = os.path.join(EXP, "raw", f"{TAG}_plan.json")
        if os.path.exists(path):
            old = json.load(open(path, encoding="utf-8"))
            assert old["cells"] == p["cells"] and old["seeds"] == p["seeds"], "existing plan differs"
            print("plan exists and matches")
        else:
            json.dump(p, open(path, "w", encoding="utf-8", newline="\n"), indent=1)
        print(json.dumps(p["asserts"]))
        for c in p["cells"]:
            print(c["order"], c["cell_id"], c["parent_build"], c["fix_build"])
        return 0
    if a.cmd == "smoke":
        return smoke(a)
    if a.cmd == "resume-plan":
        return resume_plan(a)
    return run(a)


if __name__ == "__main__":
    sys.exit(main())
