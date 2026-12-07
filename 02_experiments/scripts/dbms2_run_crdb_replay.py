# -*- coding: utf-8 -*-
"""F41 DV2 (ground-truth validation only, NOT campaign data): replay each CockroachDB bug test on its pre-stated buggy and fixed
release (ground_truth/dbms2/crdb_pairs_prestated.csv). One server at a time, FRESH store per (bug, release): the official
linux-amd64 binary is started under WSL2 (start-single-node --insecure, 127.0.0.1 only, --cache 128MiB, --max-sql-memory 256MiB,
taskset 2 CPUs), scripts/ReplayServer.java runs the statements over pgjdbc (Java BELOW_NORMAL, 1 active processor), then the
node is stopped with 'cockroach quit' (SIGTERM fallback) and the store deleted. Aborts if Windows free RAM < 4 GB, and does not
start a server with < 6 GB free while the SQLite pilot (PID given) is still running.
usage: python -I dbms2_run_crdb_replay.py JAVA PGJDBC_JAR REPLAY_JAVA INPUT_DIR PAIRS_CSV CRDB_TOOLS_WSL OUT_DIR PILOT_PID"""
import csv, json, os, shutil, socket, subprocess, sys, tempfile, time
java, jar, src, inp, pairs, tools_wsl, out, pilot = sys.argv[1:9]
BELOW = 0x00004000
WSL = ["wsl", "-d", "Ubuntu-24.04", "-e", "bash", "-c"]
STORE = "/tmp/f41_crdb/store"
env = dict(os.environ, MSYS_NO_PATHCONV="1")
def free_gb():
    r = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory"],
                       capture_output=True, text=True)
    return int(r.stdout.strip()) / 1024 / 1024
def pilot_alive():
    r = subprocess.run(["tasklist", "/FI", f"PID eq {pilot}", "/NH"], capture_output=True, text=True)
    return pilot in r.stdout
def wsl(cmd, timeout=180):
    return subprocess.run(WSL + [cmd], capture_output=True, text=True, timeout=timeout, env=env)
def port_open():
    try:
        socket.create_connection(("127.0.0.1", 26257), 2).close(); return True
    except OSError:
        return False
jobs = []
for r in csv.DictReader(open(pairs, encoding="utf-8")):
    for role in ("buggy", "fixed"):
        jobs.append((r[role + "_release"], f"cockroachdb-{int(r['source_index']):04d}", role))
order = ["v20.1.0-alpha.20200123", "v20.1.0-beta.1", "v20.1.0-beta.2", "v20.1.0-beta.4", "v20.1.0-rc.1", "v20.1.1"]
jobs.sort(key=lambda j: (order.index(j[0]), j[1]))
os.makedirs(out, exist_ok=True)
log = open(os.path.join(out, "run_log.txt"), "a", encoding="utf-8", newline="\n")
def say(*a):
    s = " ".join(str(x) for x in a); print(s, flush=True); log.write(s + "\n"); log.flush()
keep = subprocess.Popen(["wsl", "-d", "Ubuntu-24.04", "-e", "sleep", "7200"], env=env)  # keeps the WSL instance up between calls
time.sleep(3)
say("start", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "jobs", len(jobs))
for rel, bid, role in jobs:
    fg = free_gb(); alive = pilot_alive()
    if fg < 4 or (alive and fg < 6):
        say("ABORT free RAM", f"{fg:.1f} GB", "pilot alive", alive); keep.kill(); sys.exit(2)
    if port_open():
        say("ABORT port 26257 already in use before", rel, bid); keep.kill(); sys.exit(3)
    binp = f"{tools_wsl}/{rel}/cockroach-{rel}.linux-amd64/cockroach"
    st = wsl(f"rm -rf {STORE} && mkdir -p {STORE} && cd /tmp/f41_crdb && setsid nohup taskset -c 0,1 {binp} start-single-node "
             f"--insecure --listen-addr=127.0.0.1:26257 --http-addr=127.0.0.1:8089 --store=path={STORE} --cache=128MiB "
             f"--max-sql-memory=256MiB --pid-file=/tmp/f41_crdb/pid > /tmp/f41_crdb/server.out 2>&1 < /dev/null & "
             f"for i in $(seq 1 120); do [ -s /tmp/f41_crdb/pid ] && break; sleep 1; done; cat /tmp/f41_crdb/pid")
    t0 = time.time(); ready = False
    while time.time() - t0 < 120:
        if port_open():
            ready = True; break
        time.sleep(1)
    time.sleep(2)
    d = tempfile.mkdtemp(prefix="f41crdb_")
    shutil.copy(os.path.join(inp, bid + ".sql"), d)
    os.makedirs(os.path.join(out, rel), exist_ok=True)
    t1 = time.time()
    with open(os.path.join(out, rel, bid + ".jsonl"), "w", encoding="utf-8", newline="\n") as f:
        r = subprocess.run([java, "-XX:ActiveProcessorCount=1", "-cp", jar, src,
                            "jdbc:postgresql://127.0.0.1:26257/defaultdb?sslmode=disable", d],
                           stdout=f, stderr=subprocess.PIPE, text=True, creationflags=BELOW)
        f.write(f"[lowprio] rc={r.returncode} wall_s={time.time() - t1:.1f} ready={ready} release={rel} role={role}\n")
    shutil.rmtree(d, ignore_errors=True)
    q = wsl(f"{binp} quit --insecure --host=127.0.0.1:26257 >/tmp/f41_crdb/quit.out 2>&1; rc=$?; "
            f"P=$(cat /tmp/f41_crdb/pid 2>/dev/null); for i in $(seq 1 30); do kill -0 $P 2>/dev/null || break; sleep 1; done; "
            f"if kill -0 $P 2>/dev/null; then kill -TERM $P; sleep 5; echo SIGTERM_FALLBACK; fi; "
            f"kill -0 $P 2>/dev/null && echo STILL_ALIVE; echo quit_rc=$rc; rm -rf {STORE} /tmp/f41_crdb/pid")
    say(rel, bid, role, "pid", st.stdout.strip()[-12:], "ready", ready, "java_rc", r.returncode, f"free_gb {fg:.1f}",
        "pilot_alive", alive, "|", q.stdout.strip().replace("\n", " "), (r.stderr or "")[-200:].replace("\n", " "))
    if "STILL_ALIVE" in q.stdout or port_open():
        say("ABORT server did not stop", rel, bid); keep.kill(); sys.exit(4)
say("end", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
keep.kill()
