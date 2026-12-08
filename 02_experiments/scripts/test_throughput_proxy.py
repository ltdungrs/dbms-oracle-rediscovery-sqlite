# -*- coding: utf-8 -*-
"""Unit tests for throughput_proxy.py on synthetic SQLancer stdout (python -I -m pytest or python test_throughput_proxy.py)."""
import datetime as dt
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import event_time  # noqa: E402
import throughput_proxy as tp  # noqa: E402


def synth(rates, start=None, period=5, noise_lines=True):
    """rates: queries/s per 60 s window; returns (path, run_start_epoch)."""
    start = start or dt.datetime(2026, 12, 2, 10, 0, 0, tzinfo=dt.timezone(dt.timedelta(
        hours=event_time.RECORDING_UTC_OFFSET_HOURS)))   # wall clock at the recording offset
    lines = ["Picked up JAVA_TOOL_OPTIONS: x"] if noise_lines else []
    total, t = 0.0, period
    while t <= len(rates) * 60:
        total += rates[int((t - 1) // 60)] * period
        ts = (start + dt.timedelta(seconds=t)).strftime("%Y/%m/%d %H:%M:%S")
        lines.append(f"[{ts}] Executed {int(round(total))} queries (1 queries/s; 0.10/s dbs, successful statements: "
                     f"55%). Threads shut down: 0.")
        t += period
    fd, path = tempfile.mkstemp(suffix=".log")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path, start.timestamp()


def test_constant():
    p, s = synth([100] * 30)
    w = tp.throughput_windows(p, s)
    assert len(w) == 30
    assert all(abs(x - 100) < 1e-6 for x in w)
    assert tp.flag(w) is False


def test_drop_flagged():
    p, s = synth([100] * 10 + [40] * 5 + [100] * 10)
    w = tp.throughput_windows(p, s)
    assert tp.flag(w) is True


def test_drop_four_not_flagged():
    p, s = synth([100] * 10 + [40] * 4 + [100] * 10)
    assert tp.flag(tp.throughput_windows(p, s)) is False


def test_half_exact_not_flagged():
    p, s = synth([100] * 10 + [50] * 8)
    assert tp.flag(tp.throughput_windows(p, s)) is False


def test_too_short():
    p, s = synth([100] * 9)
    w = tp.throughput_windows(p, s)
    assert len(w) == 9 and tp.flag(w) == "too_short"


def test_empty():
    fd, p = tempfile.mkstemp(suffix=".log")
    os.close(fd)
    assert tp.throughput_windows(p, 0) == [] and tp.flag([]) == "too_short"


def test_summary_fields():
    p, s = synth([200] * 15)
    r = tp.summary(p, s)
    assert r["n_windows"] == 15 and r["flag"] is False and r["n_progress_lines"] == 180


if __name__ == "__main__":
    n = 0
    for k, v in sorted(globals().items()):
        if k.startswith("test_"):
            v()
            n += 1
            print("PASS", k)
    print(f"{n} tests passed")
