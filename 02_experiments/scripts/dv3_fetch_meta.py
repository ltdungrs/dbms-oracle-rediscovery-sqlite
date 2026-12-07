# -*- coding: utf-8 -*-
"""F41 DV3 step 0: resolve P_u (primary parent of each fix check-in F_u) and the 3 release check-ins from the
official sqlite.org fossil /info pages, and fetch the sqlite-jdbc JNI sources at the run-jar tags from the official
xerial/sqlite-jdbc GitHub repository. Every fetched byte is counted (name, url, size, sha256) for INSTALL_LOG.txt.

Output: 02_experiments/builds/checkins.csv, builds/fetch_meta_stdout.txt (via tee), tools/dl/dv3/... (gitignored).
"""
import csv, hashlib, json, os, re, subprocess, sys, time

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
GT = os.path.join(ROOT, "02_experiments", "ground_truth")
OUT = os.path.join(ROOT, "02_experiments", "builds")
DL = os.path.join(ROOT, "tools", "dl", "dv3")
UA = {"User-Agent": "f41-research-replay/1.0"}
JDBC_FILES = ["Makefile", "Makefile.common", "src/main/java/org/sqlite/core/NativeDB.c",
              "src/main/java/org/sqlite/core/NativeDB.java"]
RELEASE = {"3.28.0": "version-3.28.0", "3.30.1": "version-3.30.1", "3.31.1": "version-3.31.1"}
BRACKET_JAR = {"3.28.0": "3.28.0", "3.30.1": "3.30.1", "3.31.1": "3.31.1"}
log = []


def get(url, dest):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    # curl.exe (Windows schannel store); this Python's bundled CA store rejects the sqlite.org chain as expired
    subprocess.run(["curl.exe", "-sS", "-f", "-L", "-A", UA["User-Agent"], "-o", dest, url], check=True, timeout=300)
    data = open(dest, "rb").read()
    h = hashlib.sha256(data).hexdigest()
    log.append(dict(url=url, size=len(data), sha256=h, dest=os.path.relpath(dest, ROOT)))
    time.sleep(1.0)
    return data, h


def info(name):
    """Full hash from the SHA3-256 row; parent CANDIDATE from the Context graph (row whose up-arrow 'u' points at the
    check-in's row). The authoritative parent is the 'P' line of the check-in manifest inside its tarball (build step);
    the two are cross-checked there."""
    data, h = get(f"https://www.sqlite.org/src/info/{name}", os.path.join(DL, "info", f"{name}.html"))
    t = data.decode("utf-8", "replace")
    m = re.search(r'id="hash-ci">([0-9a-f]+)<wbr>([0-9a-f]+)<', t)
    full = m.group(1) + m.group(2)
    rows = [json.loads(x) for x in re.findall(r'(\{"id":\d+[^{}]*"h":"[0-9a-f]+"\})', t)]
    me = [x for x in rows if full.startswith(x["h"])]
    parents = [x["h"] for x in rows if me and x.get("u") == me[0]["id"]]
    return full, parents, h


def main():
    rows = []
    fd = {r["id"]: r for r in csv.DictReader(open(os.path.join(GT, "sqlite_fix_dates.csv"), encoding="utf-8"))}
    for r in csv.DictReader(open(os.path.join(GT, "replay", "direction_check.csv"), encoding="utf-8")):
        if r["dbms"] != "SQLite" or r["verdict"] != "CONFIRMED" or r["oracle"] == "PQS":
            continue
        F = fd[r["id"]]["full_hash"]
        full, parents, h = info(F[:16])
        assert full == F, (r["id"], full, F)
        rows.append(dict(kind="fix", id=r["id"], oracle=r["oracle"], bracket_jar=r["buggy_jar"], fixed_jar=r["fixed_jar"],
                         checkin=F, parent_short=(parents[0] if parents else ""), info_sha256=h, identical_test_as=r["identical_test_as"]))
        print(r["id"], "F", F[:16], "parents", parents, flush=True)
    for row in rows:
        row["parent"] = ""
        row["parent_info_sha256"] = ""
        row["parent_short"] = row["parent_short"] if row["parent_short"] else ""
    for jar, tag in RELEASE.items():
        full, parents, h = info(tag)
        rows.append(dict(kind="release", id=f"release-{jar}", oracle="", bracket_jar=jar, fixed_jar="", checkin=full,
                         parent_short="", info_sha256=h, identical_test_as="", parent="", parent_info_sha256=""))
        print("release", jar, full, flush=True)
    os.makedirs(OUT, exist_ok=True)
    keys = ["kind", "id", "oracle", "bracket_jar", "fixed_jar", "checkin", "parent", "parent_short", "info_sha256",
            "parent_info_sha256", "identical_test_as"]
    with open(os.path.join(OUT, "checkins.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    for tag in BRACKET_JAR:
        for p in JDBC_FILES:
            get(f"https://raw.githubusercontent.com/xerial/sqlite-jdbc/{tag}/{p}",
                os.path.join(DL, "sqlite-jdbc-src", tag, p.replace("/", "_")))
    with open(os.path.join(OUT, "fetch_meta_log.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(log, f, indent=1)
    print("fetched files", len(log), "bytes", sum(x["size"] for x in log))


if __name__ == "__main__":
    sys.exit(main())
