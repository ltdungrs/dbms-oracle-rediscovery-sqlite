# -*- coding: utf-8 -*-
"""Unit + simulation tests for the full_driver.py RAM control (admission, preemption, solo, drain). Pure functions and
synthetic data only; no JVM, no real driver state touched.
usage: tools/venv/Scripts/python.exe -I 02_experiments/scripts/test_full_driver_ram.py"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import full_driver as fd  # noqa: E402

T0 = 1_800_000_000.0


def run(label, priv=None, reserve=fd.RUN_PEAK_GB, solo=False, age=600):
    return dict(label=label, priv_gb=priv, reserve_gb=reserve, solo=solo, start_ts=T0 - age)


class Admission(unittest.TestCase):
    def test_empty_host_ok(self):
        ok, _ = fd.admit_decision(15.8, [], 4, fd.RUN_PEAK_GB)
        self.assertTrue(ok)

    def test_below_admit_minimum_waits(self):
        ok, why = fd.admit_decision(7.9, [], 4, fd.RUN_PEAK_GB)
        self.assertFalse(ok)
        self.assertIn("admit minimum", why)

    def test_projection_counts_growth_of_inflight(self):
        # 12.6 GB free, 3 young JVMs at 1.1 GB each will still grow by 1.5 GB each -> 12.6 - 4.5 - 2.6 = 5.5 < 6
        infl = [run(f"r{i}", priv=1.1) for i in range(3)]
        ok, why = fd.admit_decision(12.6, infl, 4, fd.RUN_PEAK_GB)
        self.assertFalse(ok)
        self.assertIn("projected", why)
        # same host once those JVMs reached their peak (growth 0): 12.6 - 0 - 2.6 = 10 -> ok
        infl = [run(f"r{i}", priv=2.6) for i in range(3)]
        self.assertTrue(fd.admit_decision(12.6, infl, 4, fd.RUN_PEAK_GB)[0])

    def test_heavy_desktop_evening_caps_concurrency(self):
        # 2026-12-03 evening: 12.2 GB free with 0 JVMs and heavy (2 GB+) cells -> at most 2 admitted concurrently
        free0, admitted = 12.2, []
        for i in range(4):
            free_now = free0 - sum(fd.RUN_PEAK_GB for _ in admitted)  # each admitted JVM grows to its peak
            ok, _ = fd.admit_decision(free_now, [run(l, priv=fd.RUN_PEAK_GB) for l in admitted], 4, fd.RUN_PEAK_GB)
            if ok:
                admitted.append(f"r{i}")
        self.assertEqual(len(admitted), 2)
        self.assertGreaterEqual(free0 - 2 * fd.RUN_PEAK_GB, fd.ADMIT_RESERVE_GB)

    def test_light_cell_reserve_allows_four(self):
        res = fd.run_reserve_gb(0.45, 5)
        self.assertEqual(res, fd.RUN_MIN_RESERVE_GB)
        infl = [run(f"r{i}", priv=0.45, reserve=res) for i in range(3)]
        self.assertTrue(fd.admit_decision(12.2, infl, 4, res)[0])

    def test_reserve_rules(self):
        self.assertEqual(fd.run_reserve_gb(None, 0), fd.RUN_PEAK_GB)
        self.assertEqual(fd.run_reserve_gb(2.0, 1), fd.RUN_PEAK_GB)  # < 2 sampled runs -> conservative
        self.assertAlmostEqual(fd.run_reserve_gb(2.0, 2), 2.3)
        self.assertEqual(fd.run_reserve_gb(2.5, 9), fd.RUN_PEAK_GB)  # clamp

    def test_slots_full(self):
        infl = [run(f"r{i}", priv=0.5, reserve=1.0) for i in range(4)]
        self.assertFalse(fd.admit_decision(25.0, infl, 4, 1.0)[0])

    def test_solo_rules(self):
        self.assertFalse(fd.admit_decision(25.0, [run("a")], 4, 2.6, cand_solo=True)[0])
        self.assertTrue(fd.admit_decision(25.0, [], 4, 2.6, cand_solo=True)[0])
        self.assertFalse(fd.admit_decision(25.0, [run("s", solo=True)], 4, 2.6)[0])
        self.assertFalse(fd.admit_decision(25.0, [], 4, 2.6, solo_waiting_other=True)[0])

    def test_drain(self):
        ok, why = fd.admit_decision(25.0, [], 4, 2.6, draining=True)
        self.assertFalse(ok)
        self.assertIn("drain", why)


class Floors(unittest.TestCase):
    def test_no_action_above_hard_floor(self):
        self.assertEqual(fd.memory_action(4.5, 0, [run("a")], T0, None)[0], "none")

    def test_single_dip_not_enough(self):
        self.assertEqual(fd.memory_action(3.9, 1, [run("a")], T0, None)[0], "none")

    def test_preempt_youngest_non_solo(self):
        infl = [run("old", age=1500), run("young", age=60), run("solo", age=10, solo=True)]
        act, lab = fd.memory_action(3.8, 2, infl, T0, None)
        self.assertEqual((act, lab), ("preempt", "young"))

    def test_cooldown(self):
        self.assertEqual(fd.memory_action(3.8, 3, [run("a")], T0, T0 - 30)[0], "none")
        self.assertEqual(fd.memory_action(3.8, 3, [run("a")], T0, T0 - 91)[0], "preempt")

    def test_only_solo_waits(self):
        self.assertEqual(fd.memory_action(3.5, 5, [run("s", solo=True)], T0, None)[0], "none")

    def test_emergency_abort_all(self):
        self.assertEqual(fd.memory_action(2.4, 0, [run("a")], T0, None)[0], "abort_all")

    def test_simulated_23_45_episode(self):
        """Replay of the 2026-12-03 23:33-23:45 trajectory: 4 JVMs started together at 12.2 GB free on a heavy
        desktop. New rule: only 2 are admitted, so free RAM never reaches the hard floor."""
        free0, desktop_jitter = 12.2, 1.5
        admitted = []
        for i in range(4):
            free_now = free0 - len(admitted) * fd.RUN_PEAK_GB
            if fd.admit_decision(free_now, [run(l, priv=fd.RUN_PEAK_GB) for l in admitted], 4, fd.RUN_PEAK_GB)[0]:
                admitted.append(f"r{i}")
        worst = free0 - len(admitted) * fd.RUN_PEAK_GB - desktop_jitter
        self.assertGreaterEqual(worst, fd.HARD_FLOOR_GB)


class QuarantineCounts(unittest.TestCase):
    def test_counts_partial_and_preempted(self):
        lines = [
            "2026-12-03T22:23:03+00:00 PARTIAL (no DONE at start-up) FULL_DV4_sqlb-0308_TLP-WHERE\\sqlite3-3.31.1\\"
            "TLP-WHERE\\seed_1025870353 -> _quarantine_X\\FULL_DV4_sqlb-0308_TLP-WHERE\\seed_1025870353",
            "2026-12-04T12:00:00+00:00 PREEMPTED (free RAM under hard floor 4.0 GB; youngest in-flight run) "
            "FULL_DV4_sqlb-0308_TLP-WHERE\\sqlite3-3.31.1\\TLP-WHERE\\seed_1025870353 -> _quarantine_Y\\"
            "FULL_DV4_sqlb-0308_TLP-WHERE\\seed_1025870353",
            "2026-12-04T12:00:00+00:00 PARTIAL (no DONE at start-up) FULL_DV4_sqlb-0309_TLP-WHERE\\sqlite3-3.31.1\\"
            "TLP-WHERE\\seed_604413400_rerun1 -> _quarantine_Z\\FULL_DV4_sqlb-0309_TLP-WHERE\\seed_604413400_rerun1",
        ]
        fdh, p = tempfile.mkstemp(suffix=".log")
        with os.fdopen(fdh, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        try:
            c = fd.env_abort_counts(p)
        finally:
            os.remove(p)
        self.assertEqual(c[("FULL_DV4_sqlb-0308_TLP-WHERE", "seed_1025870353")], 2)
        self.assertEqual(c[("FULL_DV4_sqlb-0309_TLP-WHERE", "seed_604413400_rerun1")], 1)
        self.assertGreaterEqual(c[("FULL_DV4_sqlb-0308_TLP-WHERE", "seed_1025870353")], fd.SOLO_AFTER_ENV_ABORTS)

    def test_real_log_parses(self):
        p = os.path.join(fd.EXP, "raw", "FULL_DV4_quarantine.log")
        if os.path.exists(p):
            c = fd.env_abort_counts(p)
            n_lines = sum(1 for ln in open(p, encoding="utf-8") if ln.strip())
            self.assertEqual(sum(c.values()), n_lines)


class Labels(unittest.TestCase):
    def test_label_and_kill_pattern_match_argfile_path(self):
        import fnmatch
        cmd = ('"java.exe" -Xmx2g -XX:+UseSerialGC @<CODE_DIR>\\x\\02_experiments\\raw\\FULL_DV4_sqlb-0309_TLP-WHERE\\'
               'sqlite3-3.31.1\\TLP-WHERE\\seed_272451034_rerun1\\classpath.argfile sqlancer.Main --random-seed 1')
        pat = f"*\\FULL_DV4_sqlb-0309_TLP-WHERE\\*\\seed_272451034_rerun1\\classpath.argfile*"
        self.assertTrue(fnmatch.fnmatchcase(cmd, pat))
        self.assertFalse(fnmatch.fnmatchcase(cmd, pat.replace("_rerun1", "")))
        self.assertEqual(fd.run_label("FULL_DV4_sqlb-0309_TLP-WHERE", 272451034, "_rerun1"),
                         "FULL_DV4_sqlb-0309_TLP-WHERE seed 272451034_rerun1")


class DriverSimulation(unittest.TestCase):
    """Runs the real _run() worker/guard/admission threads against a fake host: fake runs (0.4 s), fake RAM model,
    fake JVM kill. No JVM, no git, temp raw folder."""

    def setUp(self):
        import collections
        import shutil
        import threading
        import time
        self.tmp = tempfile.mkdtemp(prefix="f41_sim_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.saved = {k: getattr(fd, k) for k in ("load_base", "scan_state", "run_one", "free_ram_gb", "power",
                                                   "free_disk_gb", "sqlancer_jvms", "campaign_jvm_mem", "kill_run_jvm",
                                                   "kill_campaign_jvms", "commit_cell", "GUARD_SAMPLE_S", "WAIT_S",
                                                   "MEM_SAMPLE_S", "HEARTBEAT_S", "PREEMPT_COOLDOWN_S")}
        self.saved_rc = {k: getattr(fd.rc, k) for k in ("ensure_gitattributes", "write_readme", "parse_cpus")}
        self.addCleanup(self.restore)
        fd.ABORT.clear()
        self.lock = threading.Lock()
        self.running = {}  # label -> dict(stop=Event)
        self.max_concurrent = 0
        self.desktop_gb = 0.0
        self.time = time
        self.collections = collections
        raw = self.tmp
        open(os.path.join(raw, f"{fd.TAG}_plan.json"), "w").write('{"cells": [], "seeds": [], "tau_s": 1}')
        cid = "FULL_DV4_sqlb-test_NoREC"
        self.cid = cid
        rr = os.path.join(raw, cid)
        os.makedirs(rr)
        open(os.path.join(rr, "environment.json"), "w").write("{}")
        seeds = [11, 12, 13, 14, 15, 16]
        self.state = collections.OrderedDict()
        self.state[cid] = dict(cell=dict(cell_id=cid, order=1, unit="sqlb-test", oracle="NoREC",
                                         parent_build="p" * 16, fix_build="f" * 16),
                               raw_run=rr, pending=collections.deque(dict(seed=s, dbms="sqlite3", version="v",
                                                                          oracle="NoREC") for s in seeds),
                               running=0, done=False, results=[], cfg={})
        fd.load_base = lambda: {}
        fd.scan_state = lambda *a, **k: (self.state, [])
        fd.rc.ensure_gitattributes = lambda *a: None
        fd.rc.write_readme = lambda *a: None
        fd.rc.parse_cpus = lambda s: [8, 9, 10, 11]
        fd.power = lambda: dict(ac_line=1, battery_pct=100)
        fd.free_disk_gb = lambda p: 500.0
        fd.free_ram_gb = self.free
        fd.sqlancer_jvms = lambda: len(self.running)
        fd.campaign_jvm_mem = lambda: {l: 2.5 for l in list(self.running)}
        fd.kill_run_jvm = self.kill
        fd.kill_campaign_jvms = lambda tag: [r["stop"].set() for r in list(self.running.values())]
        fd.commit_cell = lambda *a: "abc1234"
        fd.run_one = self.fake_run
        fd.GUARD_SAMPLE_S, fd.WAIT_S, fd.MEM_SAMPLE_S, fd.HEARTBEAT_S, fd.PREEMPT_COOLDOWN_S = 0.02, 0.05, 0.02, 0.05, 0
        self.logs = []

    def restore(self):
        fd.ABORT.set()
        self.time.sleep(0.15)
        for k, v in self.saved.items():
            setattr(fd, k, v)
        for k, v in self.saved_rc.items():
            setattr(fd.rc, k, v)
        fd.ABORT.clear()

    def free(self):
        return 16.0 - 2.5 * len(self.running) - self.desktop_gb

    def kill(self, cid, seed, suffix):
        r = self.running.get(fd.run_label(cid, seed, suffix))
        if r:
            r["stop"].set()
            return 1
        return 0

    def fake_run(self, cfg, raw_run, c, cpus, log):
        import threading
        label = fd.run_label(self.cid, c["seed"], c.get("run_suffix", ""))
        d = os.path.join(raw_run, "sqlite3-v", "NoREC", f"seed_{c['seed']}{c.get('run_suffix', '')}")
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, "stdout.log"), "w").write("x")
        ev = threading.Event()
        with self.lock:
            self.running[label] = dict(stop=ev)
            self.max_concurrent = max(self.max_concurrent, len(self.running))
        t0 = self.time.time()
        killed = ev.wait(0.4)
        with self.lock:
            self.running.pop(label, None)
        r = dict(stop_reason="timeout_or_exit", exit_code=1 if killed else 0, start_wall_epoch=t0,
                 end_wall_epoch=self.time.time(), wall_minus_monotonic_s=0.0, suspend_suspected=False)
        return r, dict(flag=False, n_windows=30), d

    def log(self, m):
        self.logs.append(m)

    def go(self, max_parallel=4):
        import argparse
        a = argparse.Namespace(max_parallel=max_parallel, affinity="8-11")
        return fd._run(a, self.tmp, self.log)

    def done_seeds(self):
        out = []
        for root, _, files in os.walk(os.path.join(self.tmp, self.cid)):
            if "DONE" in files:
                out.append(os.path.basename(root))
        return sorted(out)

    def test_all_runs_complete_concurrency_limited_by_ram(self):
        self.desktop_gb = 2.0  # 14 GB free with 0 JVMs -> (14 - 6) / 2.6 -> 3 admitted
        self.assertEqual(self.go(), 0)
        self.assertEqual(self.done_seeds(), [f"seed_{s}" for s in (11, 12, 13, 14, 15, 16)])
        self.assertEqual(self.max_concurrent, 3)
        self.assertTrue(os.path.exists(os.path.join(self.tmp, self.cid, "CELL_DONE")))
        self.assertFalse(any("ABORT" in m for m in self.logs))

    def test_preempt_requeues_and_completes(self):
        import threading

        def spike():  # desktop suddenly takes 5 GB while 4 runs are in flight
            for _ in range(200):
                if len(self.running) >= 3:
                    break
                self.time.sleep(0.01)
            self.desktop_gb = 5.5
            self.time.sleep(0.3)
            self.desktop_gb = 0.0

        threading.Thread(target=spike, daemon=True).start()
        self.assertEqual(self.go(), 0)
        pre = [m for m in self.logs if m.startswith("PREEMPT ")]
        self.assertGreaterEqual(len(pre), 1, self.logs)
        self.assertFalse(any(m.startswith("ABORT") for m in self.logs), self.logs)
        self.assertEqual(self.done_seeds(), [f"seed_{s}" for s in (11, 12, 13, 14, 15, 16)])
        q = open(os.path.join(self.tmp, f"{fd.TAG}_quarantine.log"), encoding="utf-8").read()
        self.assertIn("PREEMPTED", q)
        qd = [d for d in os.listdir(self.tmp) if d.startswith("_quarantine_")]
        self.assertTrue(qd)

    def test_emergency_aborts_all(self):
        import threading

        def crash():
            self.time.sleep(0.1)
            self.desktop_gb = 12.0

        threading.Thread(target=crash, daemon=True).start()
        self.go()
        self.assertTrue(any("emergency floor" in m for m in self.logs), self.logs)

    def test_drain_stops_admission_and_exits(self):
        import threading
        dp = os.path.join(self.tmp, f"{fd.TAG}_DRAIN")

        def drain():
            for _ in range(200):
                if self.running:
                    break
                self.time.sleep(0.01)
            open(dp, "w").write("test")

        threading.Thread(target=drain, daemon=True).start()
        self.assertEqual(self.go(), 0)
        n = len(self.done_seeds())
        self.assertGreaterEqual(n, 1)
        self.assertLess(n, 6)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, self.cid, "CELL_DONE")))
        self.assertEqual(len(self.state[self.cid]["pending"]) + n, 6)

    def test_solo_run_runs_alone(self):
        ql = os.path.join(self.tmp, f"{fd.TAG}_quarantine.log")
        with open(ql, "w", encoding="utf-8") as f:
            for _ in range(2):
                f.write(f"t PARTIAL (no DONE at start-up) {self.cid}\\sqlite3-v\\NoREC\\seed_13 -> _q\\{self.cid}\\seed_13\n")
        seen = []
        orig = self.fake_run

        def spy(cfg, raw_run, c, cpus, log):
            if c["seed"] == 13:
                seen.append(len(self.running))
                res = orig(cfg, raw_run, c, cpus, log)
                return res
            return orig(cfg, raw_run, c, cpus, log)

        fd.run_one = spy
        self.assertEqual(self.go(), 0)
        self.assertEqual(seen, [0])
        self.assertTrue(any(m.startswith("SOLO ") for m in self.logs))
        self.assertEqual(len(self.done_seeds()), 6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
