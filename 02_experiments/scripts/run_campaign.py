# -*- coding: utf-8 -*-
"""F41 SQLancer campaign harness.

Status 2026-12-02: dry-run and one SMOKE cell executed (02_experiments/smoke/); NOT yet used for pilot data.
Checked against SQLancer a513c87781ed879e5aae6bc78f8b6c6056bd7a99 (tools/help/*.txt, src/sqlancer/MainOptions.java,
Main.java, duckdb/DuckDBOracleFactory.java); details under VERIFIED below.

One "cell" = (dbms, dbms_version, oracle, seed, timeout_s). Each run is one single-threaded JVM.

Raw layout (Pha W1; nothing outside raw/<run_id>/ is written):
  02_experiments/raw/<run_id>/
    README.txt                 written at the end: plan, host, jar hashes, full 64-hex SHA256 of every file
    SHA256SUMS.txt             recomputed later from the STAGED git index bytes, not from this working tree
    plan.json                  the expanded cell list (written before the first JVM starts)
    environment.json           java -version, host, CPU count, jar sha256s
    <dbms>-<version>/<oracle>/seed_<seed>/
      cmd.json                 argv, cwd, affinity, priority, start/end wall + monotonic clocks, exit code
      stdout.log  stderr.log   JVM output
      logs/                    SQLancer's own logs directory (cwd of the JVM)
      events.jsonl             poll-loop observations (new bug-log files, matcher verdicts, termination reason)

VERIFIED against the pinned commit (2026-12-02):
  - main options --random-seed, --timeout-seconds, --num-threads, --num-tries exist; --print-progress-information has
    arity 1 (takes true/false). Main options go BEFORE the sub-command, --oracle AFTER it.
  - sqlite3 --oracle values: PQS, NoREC, AGGREGATE, WHERE, DISTINCT, GROUP_BY, HAVING, FUZZER, QUERY_PARTITIONING, CODDTest;
    duckdb --oracle values (enum DuckDBOracleFactory): NOREC, HAVING, WHERE, GROUP_BY, AGGREGATE, DISTINCT, QUERY_PARTITIONING.
  - bug log: logs/<sqlite3|duckdb>/<databaseName>.log, written only when a bug/exception is logged; the dir is emptied once
    per JVM start. -cur.log (--log-each-select), -plan.log (--log-query-plan) and reduce/ reproduce/ subdirs are not bugs.
  - --log-each-select defaults to TRUE (arity 1) and wrote 36 MB of -cur.log per 100 s in the smoke cell. It CANNOT be
    turned off at a513c877: MainOptions.logExecutionTime() throws AssertionError whenever logEachSelect is false, even with
    --log-execution-time false, so every database "fails" (SMOKE2 5,374 and SMOKE3 5,774 false bug logs in 20 s; upstream
    defect). The harness therefore keeps it on, passes --log-execution-time false, and deletes every *-cur.log except the
    newest in each poll (config "prune_cur_logs", default true). Bug logs (<db>.log) are never deleted.
  - classpath: the bundled sqlite-jdbc / duckdb_jdbc jars are EXCLUDED from lib (exclude_lib_prefixes), so the historical
    jar is the only driver on the classpath; the version actually loaded is checked by JdbcVersion.java (smoke README).
"""
import argparse
import ctypes
import datetime as dt
import hashlib
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

ORACLE_ARGS = {  # verified against --help / DuckDBOracleFactory at a513c877
    ("sqlite3", "NoREC"): ["sqlite3", "--oracle", "NoREC"],
    ("sqlite3", "TLP-WHERE"): ["sqlite3", "--oracle", "WHERE"],
    ("sqlite3", "TLP-AGGREGATE"): ["sqlite3", "--oracle", "AGGREGATE"],
    ("sqlite3", "PQS"): ["sqlite3", "--oracle", "PQS"],
    ("duckdb", "NoREC"): ["duckdb", "--oracle", "NOREC"],
    ("duckdb", "TLP-WHERE"): ["duckdb", "--oracle", "WHERE"],
    ("duckdb", "TLP-HAVING"): ["duckdb", "--oracle", "HAVING"],
    ("duckdb", "TLP-AGGREGATE"): ["duckdb", "--oracle", "AGGREGATE"],
}
BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
PROCESS_SET_INFORMATION = 0x0200
PROCESS_QUERY_INFORMATION = 0x0400
MIN_FREE_GB = 20
SUSPEND_GAP_S = 30


def sha256_file(path, buf=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(buf), b""):
            h.update(chunk)
    return h.hexdigest()


def now_iso():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def parse_cpus(spec):
    if not spec:
        return None
    cpus = set()
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-")
            cpus.update(range(int(a), int(b) + 1))
        else:
            cpus.add(int(part))
    return sorted(cpus)


def set_affinity_and_priority(pid, cpus, below_normal):
    """Applied right after spawn (the JVM is already running for a few ms; acceptable for 30-60 min runs)."""
    if os.name == "nt":
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(PROCESS_SET_INFORMATION | PROCESS_QUERY_INFORMATION, False, pid)
        if not h:
            raise OSError(f"OpenProcess failed for pid {pid}")
        try:
            if cpus:
                mask = sum(1 << c for c in cpus)
                if not k32.SetProcessAffinityMask(h, ctypes.c_size_t(mask)):
                    raise OSError("SetProcessAffinityMask failed")
            if below_normal and not k32.SetPriorityClass(h, BELOW_NORMAL_PRIORITY_CLASS):
                raise OSError("SetPriorityClass failed")
        finally:
            k32.CloseHandle(h)
    else:
        if cpus:
            os.sched_setaffinity(pid, cpus)
        if below_normal:
            os.setpriority(os.PRIO_PROCESS, pid, 10)


def build_classpath(sqlancer_jar, lib_dir, jdbc_jar, exclude_prefixes):
    parts = [jdbc_jar] if jdbc_jar else []
    if lib_dir:
        for name in sorted(os.listdir(lib_dir)):
            if name.endswith(".jar") and not any(name.startswith(p) for p in exclude_prefixes):
                parts.append(os.path.join(lib_dir, name))
    parts.append(sqlancer_jar)
    return os.pathsep.join(parts)


def expand_plan(cfg):
    cells = []
    for target in cfg["targets"]:
        for oracle in target["oracles"]:
            if (target["dbms"], oracle) not in ORACLE_ARGS:
                raise ValueError(f"no oracle mapping for {(target['dbms'], oracle)}")
            for seed in cfg["seeds"]:
                cells.append(dict(dbms=target["dbms"], version=target["version"], jdbc_jar=target["jdbc_jar"],
                                  exclude_lib_prefixes=target.get("exclude_lib_prefixes", []), oracle=oracle,
                                  jvm_props=target.get("jvm_props", []),
                                  seed=int(seed), timeout_s=int(cfg["timeout_s"])))
    return cells


def cell_dir(raw_run, c):
    return os.path.join(raw_run, f"{c['dbms']}-{c['version']}", c["oracle"], f"seed_{c['seed']}{c.get('run_suffix', '')}")


def write_cp_argfile(cfg, c, d):
    """The full classpath (~370 jars) exceeds the Windows 32,767-char command line, so it goes into a java @argfile
    (forward slashes; java treats backslash as an escape inside argfiles)."""
    cp = build_classpath(cfg["sqlancer_jar"], cfg.get("lib_dir"), c["jdbc_jar"], c["exclude_lib_prefixes"])
    path = os.path.join(d, "classpath.argfile")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write('-cp "' + cp.replace(os.sep, "/") + '"\n')
    return path


def jvm_argv(cfg, c, argfile="<classpath.argfile>"):
    return [cfg.get("java", "java"), f"-Xmx{cfg.get('xmx', '2g')}", "-XX:+UseSerialGC", "-XX:ActiveProcessorCount=1",
            "-XX:StartFlightRecording=filename=recording.jfr,settings=default" if cfg.get("jfr") else None,
            *c.get("jvm_props", []), "@" + argfile, "sqlancer.Main",
            "--random-seed", str(c["seed"]), "--timeout-seconds", str(c["timeout_s"]), "--num-threads", "1",
            "--num-tries", str(cfg.get("num_tries", 1000000)), "--print-progress-information",
            "true" if cfg.get("print_progress") else "false",
            "--log-execution-time", "false",
            *ORACLE_ARGS[(c["dbms"], c["oracle"])]]


def bug_files(logs_dir):
    found = []
    for root, _, files in os.walk(logs_dir):
        for f in files:
            if os.path.basename(root) in ("reduce", "reproduce"):
                continue
            if f.endswith(".log") and not f.endswith(("-cur.log", "-plan.log")):
                found.append(os.path.join(root, f))
    return sorted(found)


def prune_cur_logs(logs_dir):
    cur = []
    for root, _, files in os.walk(logs_dir):
        cur += [os.path.join(root, f) for f in files if f.endswith("-cur.log")]
    cur.sort(key=lambda f: os.path.getmtime(f) if os.path.exists(f) else 0)
    for f in cur[:-1]:
        try:
            os.remove(f)
        except OSError:
            pass


def run_cell(cfg, raw_run, c, cpus, below_normal, dry_run):
    d = cell_dir(raw_run, c)
    if dry_run:
        cp = build_classpath(cfg["sqlancer_jar"], cfg.get("lib_dir"), c["jdbc_jar"], c["exclude_lib_prefixes"])
        return dict(cell=c, dir=d, argv=[a for a in jvm_argv(cfg, c) if a is not None], classpath=cp.split(os.pathsep),
                    dry_run=True)
    os.makedirs(os.path.join(d, "logs"), exist_ok=True)
    argv = [a for a in jvm_argv(cfg, c, write_cp_argfile(cfg, c, d)) if a is not None]
    rec = dict(cell=c, argv=argv, cwd=d, affinity=cpus, below_normal=below_normal, host=socket.gethostname(),
               start_wall=now_iso(), start_wall_epoch=time.time(), start_monotonic=time.monotonic())
    seen, reason = set(), "timeout_or_exit"
    with open(os.path.join(d, "stdout.log"), "wb") as so, open(os.path.join(d, "stderr.log"), "wb") as se, \
            open(os.path.join(d, "events.jsonl"), "a", encoding="utf-8") as ev:
        flags = BELOW_NORMAL_PRIORITY_CLASS if (os.name == "nt" and below_normal) else 0
        p = subprocess.Popen(argv, cwd=d, stdout=so, stderr=se, creationflags=flags)
        set_affinity_and_priority(p.pid, cpus, below_normal)
        hard_deadline = time.monotonic() + c["timeout_s"] + 120
        while p.poll() is None:
            time.sleep(5)
            if cfg.get("prune_cur_logs", True):
                prune_cur_logs(os.path.join(d, "logs"))
            for f in bug_files(os.path.join(d, "logs")):
                if f in seen:
                    continue
                seen.add(f)
                verdict = None
                if cfg.get("matcher_cmd"):
                    r = subprocess.run(cfg["matcher_cmd"] + [f, c["dbms"], c["version"]], capture_output=True,
                                       text=True, timeout=600)
                    verdict = r.stdout.strip()
                ev.write(json.dumps(dict(t_monotonic=time.monotonic() - rec["start_monotonic"], wall=now_iso(),
                                         bug_log=os.path.relpath(f, d), matcher=verdict)) + "\n")
                ev.flush()
                if verdict == "MATCHED":
                    reason = "matched_rediscovery"
                    p.terminate()
            if time.monotonic() > hard_deadline:
                reason = "hard_deadline_kill"
                p.kill()
        rc = p.wait()
    rec.update(end_wall=now_iso(), end_wall_epoch=time.time(), end_monotonic=time.monotonic(), exit_code=rc,
               stop_reason=reason)
    gap = (rec["end_wall_epoch"] - rec["start_wall_epoch"]) - (rec["end_monotonic"] - rec["start_monotonic"])
    rec["wall_minus_monotonic_s"] = gap
    rec["suspend_suspected"] = abs(gap) > SUSPEND_GAP_S
    json.dump(rec, open(os.path.join(d, "cmd.json"), "w", encoding="utf-8"), indent=1)
    return rec


def check_disk(path):
    free_gb = shutil.disk_usage(path).free / 1e9
    if free_gb < MIN_FREE_GB:
        raise SystemExit(f"ABORT: free disk {free_gb:.1f} GB < {MIN_FREE_GB} GB (prereg section 5)")
    return free_gb


def environment(cfg):
    env = dict(host=socket.gethostname(), platform=platform.platform(), python=sys.version,
               cpu_count=os.cpu_count(), started=now_iso(), jar_sha256={})
    try:
        r = subprocess.run([cfg.get("java", "java"), "-version"], capture_output=True, text=True, timeout=60)
        env["java_version"] = (r.stderr or r.stdout).strip()
    except OSError as e:
        env["java_version"] = f"UNAVAILABLE: {e}"
    jars = [cfg["sqlancer_jar"]] + sorted({t["jdbc_jar"] for t in cfg["targets"]})
    for j in jars:
        env["jar_sha256"][j] = sha256_file(j) if os.path.exists(j) else "MISSING"
    return env


def verify_jar_manifest(cfg, env):
    expected = cfg.get("jar_manifest", {})
    bad = {j: (env["jar_sha256"].get(j), h) for j, h in expected.items() if env["jar_sha256"].get(j) != h}
    if bad:
        raise SystemExit(f"ABORT: jar SHA256 mismatch (prereg section 7): {bad}")


def write_readme(raw_run, cfg, env, results):
    lines = [f"F41 campaign raw output — run_id {os.path.basename(raw_run)}",
             "Produced by scripts/run_campaign.py (see its header for the verified CLI facts).",
             f"host {env['host']}  started {env['started']}  finished {now_iso()}",
             f"cells {len(results)}  timeout_s {cfg['timeout_s']}  java {env.get('java_version', '')[:80]!r}",
             "jar sha256:"] + [f"  {h}  {j}" for j, h in env["jar_sha256"].items()] + ["", "file sha256 (working tree; "
             "the authoritative SHA256SUMS.txt is recomputed from staged git-index bytes):"]
    for root, _, files in os.walk(raw_run):
        for f in sorted(files):
            p = os.path.join(root, f)
            if os.path.basename(p) in ("README.txt", "SHA256SUMS.txt"):
                continue
            lines.append(f"  {sha256_file(p)}  {os.path.relpath(p, raw_run).replace(os.sep, '/')}")
    open(os.path.join(raw_run, "README.txt"), "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")


def ensure_gitattributes(exp_dir):
    p = os.path.join(exp_dir, ".gitattributes")
    if not os.path.exists(p):
        open(p, "w", encoding="ascii", newline="\n").write("* -text\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description="F41 SQLancer campaign harness")
    ap.add_argument("--config", required=True, help="JSON: sqlancer_jar, lib_dir, java, xmx, timeout_s, seeds, "
                                                    "targets[{dbms,version,jdbc_jar,oracles,exclude_lib_prefixes}], "
                                                    "jar_manifest, matcher_cmd, jfr")
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--raw-root", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "raw"))
    ap.add_argument("--max-parallel", type=int, default=4, help="prereg: 4 until GPU job ends, then up to 8")
    ap.add_argument("--affinity", default="0-3", help="logical CPUs shared by all JVMs, e.g. 0-3")
    ap.add_argument("--no-below-normal", action="store_true")
    ap.add_argument("--shuffle-seed", type=int, default=41, help="randomised cell order (thermal/cache effects)")
    ap.add_argument("--dry-run", action="store_true", help="print argv per cell, write nothing")
    a = ap.parse_args(argv)
    cfg = json.load(open(a.config, encoding="utf-8"))
    cells = expand_plan(cfg)
    import random
    random.Random(a.shuffle_seed).shuffle(cells)
    raw_run = os.path.abspath(os.path.join(a.raw_root, a.run_id))
    cpus = parse_cpus(a.affinity)
    below = not a.no_below_normal
    if a.dry_run:
        for c in cells:
            print(json.dumps(run_cell(cfg, raw_run, c, cpus, below, True)))
        return 0
    if os.path.exists(raw_run):
        raise SystemExit(f"refusing to reuse existing raw dir {raw_run}")
    ensure_gitattributes(os.path.dirname(os.path.abspath(a.raw_root)))
    os.makedirs(raw_run)
    check_disk(raw_run)
    env = environment(cfg)
    verify_jar_manifest(cfg, env)
    json.dump(env, open(os.path.join(raw_run, "environment.json"), "w", encoding="utf-8"), indent=1)
    json.dump(dict(cells=cells, shuffle_seed=a.shuffle_seed, max_parallel=a.max_parallel, affinity=cpus,
                   below_normal=below), open(os.path.join(raw_run, "plan.json"), "w", encoding="utf-8"), indent=1)

    def job(c):
        check_disk(raw_run)
        return run_cell(cfg, raw_run, c, cpus, below, False)

    with ThreadPoolExecutor(max_workers=a.max_parallel) as pool:
        results = list(pool.map(job, cells))
    write_readme(raw_run, cfg, env, results)
    print(f"done: {len(results)} cells -> {raw_run}")
    print("NEXT (manual, per worker Pha W1): git add -f the raw dir, compute SHA256SUMS.txt from staged index bytes, "
          "commit once, then sha256sum -c on a post-commit detached worktree.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
