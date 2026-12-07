# -*- coding: utf-8 -*-
"""F41 DV3 item 1.3 validation gates V0 / V1 / V2 (rules fixed in DEVIATIONS.md DV3 before this script ran).

Phase "replay": each build in builds/build_results.jsonl replays the 19 distinct known SQLite tests (+ a source-id probe)
with scripts/ReplayAll.java, one JVM at a time, BELOW_NORMAL, the no-native copy of the run jar (so a DLL that fails to
load raises instead of silently falling back to the bundled library), -Dorg.sqlite.lib.path/-name -> the build's DLL.
Output builds/replay/<h16>_<tag>.jsonl.
Phase "gates":
  V0  release check-in builds (3.28.0, 3.30.1, 3.31.1) vs the release jars (ground_truth/replay/out/sqlite-jdbc-<v>.jsonl):
      per-statement outcome signature (stmt, kind, rows|msg) of all 19 tests must be identical.
  V1  t_u on B(P_u) vs B(F_u), verdict = classify() of scripts/direction_check.py UNCHANGED (its source is exec'd up to
      its main loop; only the outcome loader cache is filled with the build replays). Admitted iff CONFIRMED.
      0155/0156 (one test, two fix check-ins): admitted iff CONFIRMED on exactly one of the two pairs.
  V2  every admitted t_i on every admitted pair j != i; off-diagonal CONFIRMED = false match; rate = k / (n(n-1)),
      Wilson 95 % CI; units linked by any off-diagonal CONFIRMED merged (lowest id kept). Threshold 0.05.
  Also: the source-id probe of every replay must name the build's own check-in (proves the DLL was loaded).
usage: python -I dv3_validate.py replay|gates
"""
import collections, csv, json, math, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.dirname(HERE)
ROOT = os.path.dirname(EXP)
GT = os.path.join(EXP, "ground_truth")
B = os.path.join(EXP, "builds")
TOOLS = os.path.join(ROOT, "tools")
JAVA = os.path.join(TOOLS, "jdk", "jdk-21.0.13.1+2", "bin", "java.exe")
BELOW_NORMAL = 0x00004000


def builds():
    m = {}
    for ln in open(os.path.join(B, "build_results.jsonl"), encoding="utf-8"):
        d = json.loads(ln)
        if d.get("status") == "ok":
            m[(d["checkin"], d["tag"])] = d
    return m


def units():
    fd = {r["id"]: r for r in csv.DictReader(open(os.path.join(GT, "sqlite_fix_dates.csv"), encoding="utf-8"))}
    us = []
    for r in csv.DictReader(open(os.path.join(GT, "replay", "direction_check.csv"), encoding="utf-8")):
        if r["dbms"] == "SQLite" and r["verdict"] == "CONFIRMED" and r["oracle"] != "PQS":
            us.append(dict(id=r["id"], oracle=r["oracle"], tag=r["buggy_jar"], fixed_jar=r["fixed_jar"],
                           F=fd[r["id"]]["full_hash"], identical=r["identical_test_as"]))
    return us


def label(h, tag):
    return f"{h[:16]}_{tag}"


def phase_replay():
    us = units()
    test_ids = sorted({u["id"] for u in us if not (u["identical"] and u["id"] > u["identical"])})
    assert len(test_ids) == 19, len(test_ids)
    inp = os.path.join(B, "v_inputs")
    os.makedirs(inp, exist_ok=True)
    open(os.path.join(inp, "_srcid.sql"), "w", encoding="utf-8", newline="\n").write(
        "SELECT sqlite_source_id(), sqlite_version();\n")
    for t in test_ids:
        src = open(os.path.join(GT, "replay", "inputs", "sqlite", t + ".sql"), "rb").read()
        open(os.path.join(inp, t + ".sql"), "wb").write(src)
    os.makedirs(os.path.join(B, "replay"), exist_ok=True)
    for (h, tag), d in sorted(builds().items(), key=lambda x: (x[0][1], x[0][0])):
        out = os.path.join(B, "replay", label(h, tag) + ".jsonl")
        if os.path.exists(out):
            continue
        dll_dir = os.path.join(TOOLS, "builds", label(h, tag)).replace("\\", "/")
        jar = os.path.join(TOOLS, "jdbc_nonative", f"sqlite-jdbc-{tag}-nonative.jar")
        argv = [JAVA, "-Xmx256m", "-XX:+UseSerialGC", f"-Dorg.sqlite.lib.path={dll_dir}", "-Dorg.sqlite.lib.name=sqlitejdbc.dll",
                "-cp", jar, os.path.join(HERE, "ReplayAll.java"), "sqlite", inp]
        p = subprocess.run(argv, capture_output=True, text=True, creationflags=BELOW_NORMAL, timeout=600)
        open(out, "w", encoding="utf-8", newline="\n").write(p.stdout)
        if p.returncode != 0:
            open(out + ".stderr.txt", "w", encoding="utf-8", newline="\n").write(p.stderr)
        print(label(h, tag), "rc", p.returncode, "lines", len(p.stdout.splitlines()), flush=True)


def load_outs(path):
    s = collections.defaultdict(list)
    for line in open(path, encoding="utf-8"):
        if line.startswith("{"):
            o = json.loads(line)
            if "id" in o:
                s[o["id"]].append(o["out"])
    return s


def sig(outs):
    return {k: tuple((o["kind"], o.get("rows", o.get("msg", "")) if o["kind"] != "ok" else "") for o in v)
            for k, v in outs.items()}


def wilson(k, n, z=1.959963984540054):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, c - h), min(1.0, c + h))


def phase_gates():
    ns = {"__name__": "direction_check_lib"}
    src = open(os.path.join(HERE, "direction_check.py"), encoding="utf-8").read()
    lib = src[:src.index("\nrows = []")]
    saved = sys.argv
    sys.argv = ["direction_check.py", GT, os.path.join(TOOLS, "bugs", "bugs.json")]
    exec(compile(lib, "direction_check.py", "exec"), ns)
    sys.argv = saved
    bd = builds()
    rp = {}
    for (h, tag) in bd:
        rp[label(h, tag)] = load_outs(os.path.join(B, "replay", label(h, tag) + ".jsonl"))
        ns["JARS"]["B:" + label(h, tag)] = rp[label(h, tag)]
    report = dict(source_id_check={}, V0={}, V1={}, V2={})
    # source-id probe
    bad = []
    for lab, o in rp.items():
        probe = o.get("_srcid", [{}])[0]
        ok = probe.get("kind") == "rows" and lab[:16] in probe.get("rows", "")
        report["source_id_check"][lab] = ok
        if not ok:
            bad.append(lab)
    print("source-id probe: builds", len(rp), "own check-in loaded", len(rp) - len(bad), "failed", bad)
    us = units()
    test_ids = sorted({u["id"] for u in us if not (u["identical"] and u["id"] > u["identical"])})
    # V0
    rel = {r["bracket_jar"]: r["checkin"] for r in csv.DictReader(open(os.path.join(B, "checkins.csv"), encoding="utf-8"))
           if r["kind"] == "release"}
    v0_pass = True
    for tag, h in sorted(rel.items()):
        sb = sig(rp[label(h, tag)])
        sj = sig(load_outs(os.path.join(GT, "replay", "out", f"sqlite-jdbc-{tag}.jsonl")))
        mism = [t for t in test_ids if sb.get(t) != sj.get(t)]
        report["V0"][tag] = dict(checkin=h, tests=len(test_ids), mismatched=mism)
        v0_pass &= not mism
        print(f"V0 {tag} release check-in {h[:16]}: {len(test_ids) - len(mism)}/{len(test_ids)} tests identical; mismatched {mism}")
    report["V0"]["pass"] = v0_pass
    print("V0", "PASS" if v0_pass else "FAIL")
    # pairs: P from the manifest of F
    parent = {(d["checkin"], d["tag"]): d["manifest_parent"] for d in bd.values() if d["role"] in ("fix",) or d.get("manifest_parent")}
    pairs = {}
    for u in us:
        pairs[u["id"]] = ("B:" + label(parent[(u["F"], u["tag"])], u["tag"]), "B:" + label(u["F"], u["tag"]))
    test_of = {u["id"]: (u["identical"] if (u["identical"] and u["id"] > u["identical"]) else u["id"]) for u in us}

    def verdict(test_id, pair_id):
        pb, pf = pairs[pair_id]
        return ns["classify"](test_id, None, pb, pf)
    # V1
    v1 = {}
    for u in us:
        x = verdict(test_of[u["id"]], u["id"])
        v1[u["id"]] = x
        print(f"V1 pair {u['id']} ({u['oracle']}, {u['tag']}) test {test_of[u['id']]}: {x['verdict']} - {x['reason']}")
    admitted = []
    for u in us:
        if u["identical"]:
            a, b_ = sorted([u["id"], u["identical"]])
            if u["id"] != a:
                continue
            conf = [i for i in (a, b_) if v1[i]["verdict"] == "CONFIRMED"]
            if len(conf) == 1:
                admitted.append(dict(unit=a, pair=conf[0]))
            print(f"V1 unit {a} (one test, pairs {a}/{b_}): CONFIRMED on {conf} -> {'admitted' if len(conf) == 1 else 'excluded (unidentifiable)'}")
        elif v1[u["id"]]["verdict"] == "CONFIRMED":
            admitted.append(dict(unit=u["id"], pair=u["id"]))
    report["V1"] = dict(per_pair={k: dict(verdict=v["verdict"], reason=v["reason"], evidence=v["evidence"]) for k, v in v1.items()},
                        admitted=admitted)
    print("V1 admitted units", len(admitted), [a["unit"] for a in admitted])
    # V2
    n = len(admitted)
    fm, cells = [], []
    for ai in admitted:
        for aj in admitted:
            if ai["unit"] == aj["unit"]:
                continue
            x = verdict(test_of[ai["unit"]], aj["pair"])
            cells.append(dict(test=ai["unit"], pair=aj["pair"], verdict=x["verdict"]))
            if x["verdict"] == "CONFIRMED":
                fm.append((ai["unit"], aj["unit"]))
    k, N = len(fm), n * (n - 1)
    lo, hi = wilson(k, N)
    rate = k / N if N else float("nan")
    # merge linked units (union-find, lowest id kept)
    par = {a["unit"]: a["unit"] for a in admitted}

    def find(x):
        while par[x] != x:
            x = par[x]
        return x
    for a, b_ in fm:
        ra, rb = find(a), find(b_)
        if ra != rb:
            par[max(ra, rb)] = min(ra, rb)
    merged = sorted({find(a["unit"]) for a in admitted})
    report["V2"] = dict(n_admitted=n, off_diagonal=N, false_matches=k, false_match_list=fm, rate=rate, wilson95=[lo, hi],
                        threshold=0.05, pass_=(rate <= 0.05) if N else None, units_after_merge=merged,
                        verdict_counts=dict(collections.Counter(c["verdict"] for c in cells)))
    print(f"V2 off-diagonal checks {N}, false matches {k} {fm}, rate {rate:.4f}, Wilson95 [{lo:.4f}, {hi:.4f}], "
          f"threshold 0.05 -> {'PASS' if N and rate <= 0.05 else 'FAIL'}")
    print("V2 verdict counts", report["V2"]["verdict_counts"])
    print("units after V2 merges", len(merged), merged)
    report["admitted_after_merge"] = merged
    report["pairs"] = {a["unit"]: dict(pair=a["pair"], parent_build=pairs[a["pair"]][0], fix_build=pairs[a["pair"]][1])
                       for a in admitted}
    json.dump(report, open(os.path.join(B, "validation_gates.json"), "w", encoding="utf-8", newline="\n"), indent=1)
    json.dump(cells, open(os.path.join(B, "v2_matrix.json"), "w", encoding="utf-8", newline="\n"), indent=0)


if __name__ == "__main__":
    {"replay": phase_replay, "gates": phase_gates}[sys.argv[1]]()
