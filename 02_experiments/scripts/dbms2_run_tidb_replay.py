# -*- coding: utf-8 -*-
"""F41 dbms2 (ground-truth validation only): for each official pingcap/tidb image, start ONE container (--cpus=1, --memory=1g,
127.0.0.1 only, default standalone store), wait for the MySQL port, run ReplayServer.java (BELOW_NORMAL, 1 active processor),
then remove the container. One container at a time.
usage: python -I dbms2_run_tidb_replay.py JAVA JDBC_JAR REPLAY_JAVA INPUT_DIR OUT_DIR TAG [TAG ...]"""
import os, socket, subprocess, sys, time
java, jar, src, inp, out = sys.argv[1:6]; tags = sys.argv[6:]
os.makedirs(out, exist_ok=True)
BELOW = 0x00004000 if os.name == "nt" else 0
for t in tags:
    name = "f41_dbms2_tidb"
    subprocess.run(["docker", "rm", "-f", name], capture_output=True)
    subprocess.run(["docker", "run", "-d", "--name", name, "--cpus=1", "--memory=1g", "-p", "127.0.0.1:4000:4000",
                    "pingcap/tidb:" + t], check=True, capture_output=True)
    t0 = time.time(); ready = False
    while time.time() - t0 < 120:
        try:
            socket.create_connection(("127.0.0.1", 4000), 2).close(); ready = True; break
        except OSError:
            time.sleep(1)
    time.sleep(3)
    t1 = time.time()
    with open(os.path.join(out, f"tidb-{t}.jsonl"), "w", encoding="utf-8", newline="\n") as f:
        r = subprocess.run([java, "-XX:ActiveProcessorCount=1", "-cp", jar, src,
                            "jdbc:mysql://127.0.0.1:4000/?useSSL=false&allowPublicKeyRetrieval=true", inp],
                           stdout=f, stderr=subprocess.PIPE, text=True, creationflags=BELOW)
        f.write(f"[lowprio] rc={r.returncode} wall_s={time.time() - t1:.1f} ready={ready}\n")
    print(t, "rc", r.returncode, "ready", ready, "wall_s %.1f" % (time.time() - t1), (r.stderr or "")[-300:].replace("\n", " "))
    subprocess.run(["docker", "rm", "-f", name], capture_output=True)
