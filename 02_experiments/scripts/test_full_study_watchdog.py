# -*- coding: utf-8 -*-
"""Simulation tests for full_study_watchdog.decide() — fake facts only; never touches the real driver, state or log.
usage: tools/venv/Scripts/python.exe -I 02_experiments/scripts/test_full_study_watchdog.py"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import full_study_watchdog as w  # noqa: E402

T0 = 1_800_000_000.0


def facts(**kw):
    f = dict(utc="x", heartbeat_utc="2026-12-03T14:00:00+00:00", heartbeat_age_s=30.0, driver_pid=111,
             driver_alive=True, driver_cmd_ok=True, totals=dict(done=116, remaining=424, cells_done=5, running=4),
             jvms="4", free_ram_gb=10.5, free_disk_gb=550.0, driver_log_age_s=120.0, commit_error_lines_after_ack=0,
             staged_raw_paths=0, ac_line=1, keep_awake_running=True)
    f.update(kw)
    return f


def dead(**kw):
    d = dict(driver_alive=False, driver_cmd_ok=None, jvms="0", other_driver_procs=0, heartbeat_age_s=4000.0)
    d.update(kw)
    return facts(**d)


def names(actions):
    return [a[0] for a in actions]


class T(unittest.TestCase):
    def test_healthy(self):
        al, ac, _ = w.decide(facts(), {}, T0)
        self.assertEqual((al, ac), ([], []))

    def test_finished_no_action(self):
        al, ac, _ = w.decide(dead(totals=dict(cells_done=27, remaining=0)), {}, T0)
        self.assertEqual((al, ac), ([], []))

    def test_dead_relaunch(self):
        al, ac, st = w.decide(dead(), {}, T0)
        self.assertEqual(names(ac), ["notify", "relaunch"])
        self.assertEqual(st["streak"], 1)
        self.assertEqual(st["status"][0], "RELAUNCHED")

    def test_dead_orphan_jvms_killed_first(self):
        _, ac, _ = w.decide(dead(jvms="2"), {}, T0)
        self.assertEqual(names(ac), ["notify", "kill_orphan_jvms", "relaunch"])

    def test_low_ram_waits_no_relaunch(self):
        al, ac, st = w.decide(dead(free_ram_gb=6.0), {}, T0)
        self.assertNotIn("relaunch", names(ac))
        self.assertTrue(any("deferred" in a for a in al))
        self.assertEqual(st["streak"], 0)
        _, ac2, _ = w.decide(dead(free_ram_gb=8.1), st, T0 + 300)
        self.assertIn("relaunch", names(ac2))

    def test_on_battery_waits(self):
        _, ac, _ = w.decide(dead(ac_line=0), {}, T0)
        self.assertNotIn("relaunch", names(ac))

    def test_backoff_schedule_never_gives_up(self):
        """Driver dies right after every relaunch, ticks every 300 s for 24 h: relaunch times follow 0, 5, 15, 30,
        60, 60, ... min after the previous recovery, and relaunching never stops."""
        st, rel = {}, []
        for i in range(24 * 12 + 1):
            _, ac, st = w.decide(dead(), st, T0 + i * 300)
            if "relaunch" in names(ac):
                rel.append(i * 300)
        gaps = [b - a for a, b in zip(rel, rel[1:])]
        self.assertEqual(rel[0], 0)
        self.assertEqual(gaps[:4], [300, 900, 1800, 3600])
        self.assertTrue(all(g == 3600 for g in gaps[4:]))
        self.assertGreaterEqual(len(rel), 20)  # the old cap stopped after 3 per 6 h
        self.assertEqual(st["status"][0], "DEAD_WAITING")

    def test_every_death_and_relaunch_notified(self):
        st, notes = {}, []
        for i in range(8):
            _, ac, st = w.decide(dead(), st, T0 + i * 300)
            notes += [d for n, d in ac if n == "notify"]
        self.assertTrue(any("DRIVER DEAD" in n for n in notes))
        self.assertTrue(any("backoff" in n for n in notes))
        self.assertFalse(any(n == "needs_user" for n, _ in ac))

    def test_backoff_resets_after_healthy_hour(self):
        st = {}
        for i in range(3):  # 3 quick deaths: streak 2
            _, _, st = w.decide(dead(), st, T0 + i * 300)
        _, _, st = w.decide(dead(), st, T0 + 1500)
        self.assertGreaterEqual(st["streak"], 2)
        t = T0 + 1500
        for k in range(14):  # healthy for 70 min
            t += 300
            _, _, st = w.decide(facts(), st, t)
        self.assertEqual(st["streak"], 0)
        _, ac, st = w.decide(dead(), st, t + 300)
        self.assertIn("relaunch", names(ac))  # immediate again

    def test_drain_file_blocks_relaunch(self):
        al, ac, st = w.decide(dead(drain_file=True), {}, T0)
        self.assertNotIn("relaunch", names(ac))
        self.assertEqual(st["status"][0], "DRAINED")

    def test_holding_status(self):
        _, ac, st = w.decide(facts(admission_hold="projected free 5.1 GB < reserve 6.0 GB"), {}, T0)
        self.assertEqual(ac, [])
        self.assertEqual(st["status"][0], "HOLDING")

    def test_blocker_single_needs_user(self):
        st, all_ac = {}, []
        for i in range(5):
            _, ac, st = w.decide(dead(staged_raw_paths=2), st, T0 + i * 300)
            all_ac += names(ac)
        self.assertEqual(all_ac.count("needs_user"), 1)
        self.assertNotIn("relaunch", all_ac)
        self.assertEqual(st["status"][0], "BLOCKED_HUMAN")

    def test_blockers(self):
        for kw in (dict(staged_raw_paths=3), dict(commit_error_lines_after_ack=1), dict(other_driver_procs=1)):
            _, ac, _ = w.decide(dead(**kw), {}, T0)
            self.assertEqual(names(ac), ["notify", "needs_user"], kw)

    def test_pid_reuse_treated_dead(self):
        al, ac, _ = w.decide(facts(driver_cmd_ok=False, jvms="0", other_driver_procs=0), {}, T0)
        self.assertIn("relaunch", names(ac))
        self.assertTrue(any("PID reuse" in a for a in al))

    def test_hb_frozen_kill_needs_persistence(self):
        f = facts(heartbeat_age_s=1500.0)
        _, ac, st = w.decide(f, {}, T0)
        self.assertEqual(ac, [])
        _, ac, st = w.decide(facts(heartbeat_age_s=1800.0), st, T0 + 300)
        self.assertEqual(ac, [])
        _, ac, st = w.decide(facts(heartbeat_age_s=2100.0), st, T0 + 600)
        self.assertEqual(names(ac), ["kill_hung", "notify"])
        self.assertEqual(st["streak"], 1)

    def test_hb_refreshed_resets(self):
        _, _, st = w.decide(facts(heartbeat_age_s=1500.0), {}, T0)
        _, ac, st = w.decide(facts(heartbeat_age_s=1500.0, heartbeat_utc="2026-12-03T15:00:00+00:00"), st, T0 + 600)
        self.assertEqual(ac, [])

    def test_sleep_gap_resets_stall(self):
        _, _, st = w.decide(facts(heartbeat_age_s=1500.0), {}, T0)
        _, ac, st = w.decide(facts(heartbeat_age_s=5000.0), st, T0 + 3600)
        self.assertEqual(ac, [])

    def test_log_silent_kill(self):
        st = {}
        acts = []
        for i in range(10):
            _, ac, st = w.decide(facts(driver_log_age_s=14500.0 + i * 300), st, T0 + i * 300)
            acts.append(names(ac))
        first = next(i for i, a in enumerate(acts) if "kill_hung" in a)
        self.assertEqual(first, 8)

    def test_low_ram_alive_alert_only(self):
        al, ac, _ = w.decide(facts(free_ram_gb=4.5), {}, T0)
        self.assertEqual(ac, [])
        self.assertTrue(al)

    def test_keep_awake_ensured(self):
        _, ac, _ = w.decide(facts(keep_awake_running=False), {}, T0)
        self.assertEqual(names(ac), ["ensure_keep_awake"])

    def test_status_error(self):
        al, ac, _ = w.decide(dict(status_error="boom"), {}, T0)
        self.assertEqual(ac, [])
        self.assertTrue(al)


if __name__ == "__main__":
    unittest.main(verbosity=2)
