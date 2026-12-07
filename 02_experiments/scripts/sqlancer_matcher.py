# -*- coding: utf-8 -*-
"""F41 rediscovery matcher (rule fixed in 02_experiments/DEVIATIONS.md DV1 before any pilot data).

Called by run_campaign.py as: matcher_cmd + [bug_log, dbms, version]. Prints exactly one verdict token on stdout:
  MATCHED         the logged oracle violation reproduces on the buggy-candidate jar and is gone on the fixing jar
  NOT_FIXED       it reproduces on both jars (a different, unfixed-by-this-bracket discrepancy)
  NOT_REPRODUCED  it does not reproduce on the buggy-candidate jar (or a check query errors there)
  OTHER_NONLOGIC  the log carries no oracle mismatch block (unexpected error / crash / reproducer of an error)
  MATCHER_ERROR   parse or JVM failure (logged, never counted as an event)
A JSON sidecar <bug_log>.match.json records the parsed queries and both replays.

Oracle comparison rules mirror SQLancer a513c877:
  NoREC          optimized count = sum of getInt(1) when the optimized query starts with SELECT COUNT(*) (aggregate
                 variant, extractCounts) else its row count (countRows); unoptimized = sum of getInt(1). Violation iff
                 the two counts differ (both queries must succeed).
  TLP-WHERE      original first-column values vs the UNION ALL query (or the 3 ORDER BY partitions concatenated); values
                 stripped of a trailing '.0+' (ComparatorHelper); violation iff sizes differ or the value sets differ.
  TLP-AGGREGATE  first value of the original vs the metamorphic query; violation iff not (both null or equal strings or
                 ComparatorHelper.isEqualDouble).
"""
import argparse
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
NOREC_HDR = "the row counts of the following queries mismatch"
TLP_HDR = "the result sets of the following queries mismatch"
ERR_HDR = "the following queries trigger an unexpected error"


def parse_log(path):
    lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
    setup = [ln for ln in lines if ln.strip() and not ln.startswith("--")]
    info = dict(time=None, kind=None, queries=[])
    for ln in lines:
        m = re.match(r"^-+ ?Time: (\d{4}/\d\d/\d\d \d\d:\d\d:\d\d)", ln)
        if m and info["time"] is None:
            info["time"] = m.group(1)
    hdr_idx = None
    for i, ln in enumerate(lines):
        if ln.startswith("--") and (NOREC_HDR in ln or TLP_HDR in ln or ERR_HDR in ln):
            hdr_idx = i
    if hdr_idx is not None:
        hdr = lines[hdr_idx]
        tail = [ln[3:].rstrip() for ln in lines[hdr_idx + 1:] if ln.startswith("-- ")]
        tail = [t[:-1] if t.endswith(";") else t for t in tail]
        if ERR_HDR in hdr:
            info["kind"] = "error"
        elif NOREC_HDR in hdr:
            opt = [t[len("optimized: "):] for t in tail if t.startswith("optimized: ")]
            unopt = [t[len("unoptimized: "):] for t in tail if t.startswith("unoptimized: ")]
            if opt and unopt:
                info.update(kind="norec", queries=[opt[-1], unopt[-1]])
        else:
            if len(tail) in (2, 4):
                info.update(kind="tlp_where", queries=tail)
        return setup, info
    for ln in lines:
        if ln.startswith("--SELECT") and "\\n--" in ln:
            parts = ln.split("\\n")
            if len(parts) >= 4:
                q1 = parts[0][2:].strip()
                q2 = parts[1][2:].strip()
                info.update(kind="aggregate", queries=[q1, q2])
    return setup, info


def _below_normal_pin(pid, cpus):
    if os.name != "nt":
        return
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x0200 | 0x0400, False, pid)
    if not h:
        return
    try:
        if cpus:
            k32.SetProcessAffinityMask(h, ctypes.c_size_t(sum(1 << c for c in cpus)))
        k32.SetPriorityClass(h, 0x00004000)
    finally:
        k32.CloseHandle(h)


def replay(java, classes, jar, setup, queries, cpus, timeout_s, lib_dir=None):
    d = tempfile.mkdtemp(prefix="f41m_")
    try:
        sp, qp = os.path.join(d, "setup.sql"), os.path.join(d, "queries.sql")
        open(sp, "w", encoding="utf-8", newline="\n").write("\n".join(setup) + "\n")
        open(qp, "w", encoding="utf-8", newline="\n").write("\n".join(queries) + "\n")
        argv = [java, "-Xmx512m", "-XX:+UseSerialGC", "-XX:ActiveProcessorCount=1", "-XX:TieredStopAtLevel=1",
                f"-Djava.io.tmpdir={d}"] + (
                   [f"-Dorg.sqlite.lib.path={lib_dir}", "-Dorg.sqlite.lib.name=sqlitejdbc.dll"] if lib_dir else []) + [
                "-cp", os.pathsep.join([jar, classes]), "MatchReplay",
                os.path.join(d, "m.db"), sp, qp]
        p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=d,
                             creationflags=0x00004000 if os.name == "nt" else 0)
        _below_normal_pin(p.pid, cpus)
        try:
            out, err = p.communicate(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            p.kill()
            p.communicate()
            return dict(fatal="timeout")
        txt = out.decode("utf-8", "replace").strip().splitlines()
        if p.returncode != 0 or not txt:
            return dict(fatal=f"rc={p.returncode} {err.decode('utf-8', 'replace')[-300:]}")
        return json.loads(txt[-1])
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _strip0(v):
    return None if v is None else re.sub(r"[\.]0+$", "", v)


def _eq_double(a, b):
    try:
        x, y = float(a), float(b)
    except (TypeError, ValueError):
        return False
    return x == y or abs(x - y) < 0.001 * max(abs(x), abs(y)) + 0.001


def violates(kind, rep):
    """True = violation reproduced, False = consistent, None = a check query failed (not reproduced)."""
    if "fatal" in rep:
        return None
    qs = rep["queries"]
    if not qs or not all(q["ok"] for q in qs):
        return None
    if kind == "norec":
        opt_q = rep["_q"][0]
        opt = qs[0]["intsum"] if re.match(r"(?i)^\s*SELECT\s+COUNT\(\*\)", opt_q) else qs[0]["rows"]
        return opt != qs[1]["intsum"]
    if kind == "tlp_where":
        first = [_strip0(v) for v in qs[0]["values"]]
        second = []
        for q in qs[1:]:
            second += [_strip0(v) for v in q["values"]]
        return len(first) != len(second) or set(first) != set(second)
    if kind == "aggregate":
        a = qs[0]["values"][0] if qs[0]["values"] else None
        b = qs[1]["values"][0] if qs[1]["values"] else None
        if a is None and b is None:
            return False
        if a is not None and b is not None and (a == b or _eq_double(a, b)):
            return False
        return True
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--java", required=True)
    ap.add_argument("--classes", required=True)
    ap.add_argument("--buggy-jar", required=True)
    ap.add_argument("--fixed-jar", required=True)
    ap.add_argument("--buggy-lib", default=None, help="DV3: dir holding sqlitejdbc.dll of B(P_u) (no-native jar)")
    ap.add_argument("--fixed-lib", default=None, help="DV3: dir holding sqlitejdbc.dll of B(F_u) (no-native jar)")
    ap.add_argument("--cpus", default="")
    ap.add_argument("--timeout", type=int, default=120)
    ap.add_argument("bug_log")
    ap.add_argument("dbms")
    ap.add_argument("version")
    a = ap.parse_args(argv)
    cpus = [int(x) for x in a.cpus.split(",") if x != ""]
    side = dict(bug_log=os.path.basename(a.bug_log), buggy_jar=a.buggy_jar, fixed_jar=a.fixed_jar,
                buggy_lib=a.buggy_lib, fixed_lib=a.fixed_lib)
    verdict = "MATCHER_ERROR"
    try:
        setup, info = parse_log(a.bug_log)
        side.update(log_time=info["time"], kind=info["kind"], queries=info["queries"], setup_n=len(setup))
        if info["kind"] in (None, "error"):
            verdict = "OTHER_NONLOGIC"
        else:
            rb = replay(a.java, a.classes, a.buggy_jar, setup, info["queries"], cpus, a.timeout, a.buggy_lib)
            rb["_q"] = info["queries"]
            vb = violates(info["kind"], rb)
            side["buggy"] = dict(rb, violation=vb)
            if not vb:
                verdict = "NOT_REPRODUCED"
            else:
                rf = replay(a.java, a.classes, a.fixed_jar, setup, info["queries"], cpus, a.timeout, a.fixed_lib)
                rf["_q"] = info["queries"]
                vf = violates(info["kind"], rf)
                side["fixed"] = dict(rf, violation=vf)
                if vf is False:
                    verdict = "MATCHED"
                elif vf is True:
                    verdict = "NOT_FIXED"
                else:
                    verdict = "MATCHER_ERROR" if "fatal" in rf else "NOT_FIXED_QUERY_ERROR"
    except Exception as e:  # never crash the harness poll loop
        side["exception"] = repr(e)[:500]
    side["verdict"] = verdict
    for k in ("buggy", "fixed"):
        if k in side:
            for q in side[k].get("queries", []):
                if len(q.get("values", [])) > 50:
                    q["values_truncated"] = len(q["values"])
                    q["values"] = q["values"][:50]
    try:
        json.dump(side, open(a.bug_log + ".match.json", "w", encoding="utf-8"), indent=1)
    except OSError:
        pass
    print(verdict)
    return 0


if __name__ == "__main__":
    sys.exit(main())
