# -*- coding: utf-8 -*-
"""Tests for survival.py.

statsmodels is NOT installed on this machine (checked 2026-12-01), so the cross-check uses the textbook 6-MP
leukemia remission data (Freireich et al., Blood 21:699-716, 1963) as tabulated in
  Klein, J.P. & Moeschberger, M.L., Survival Analysis: Techniques for Censored and Truncated Data, 2nd ed.,
  Springer, 2003 — Table 4.1A (KM + Greenwood SE, 6-MP arm) and Example 7.2 (log-rank 6-MP vs placebo, 16.79);
  the same log-rank value 16.79 appears in Kleinbaum, D.G. & Klein, M., Survival Analysis: A Self-Learning Text,
  3rd ed., Springer, 2012, Chapter 2.
The published values are quoted from memory of those texts (no copy fetched today: table/page numbers UNVERIFIED),
so every one of them is ALSO re-derived here independently with exact rational arithmetic (fractions.Fraction),
which is the hand-checkable part of the cross-check.
"""
from fractions import Fraction

import numpy as np
import pytest

import survival as sv

T_6MP = [6, 6, 6, 7, 10, 13, 16, 22, 23, 6, 9, 10, 11, 17, 19, 20, 25, 32, 32, 34, 35]
E_6MP = [1] * 9 + [0] * 12
T_PLA = [1, 1, 2, 2, 3, 4, 4, 5, 5, 8, 8, 8, 8, 11, 11, 12, 12, 15, 17, 22, 23]
E_PLA = [1] * 21

PUBLISHED_KM = {6: (0.857, 0.076), 7: (0.807, 0.087), 10: (0.753, 0.096), 13: (0.690, 0.107),
                16: (0.627, 0.114), 22: (0.538, 0.128), 23: (0.448, 0.135)}
PUBLISHED_LOGRANK = 16.79


def exact_km(times, events):
    out, s = {}, Fraction(1)
    for u in sorted(set(t for t, e in zip(times, events) if e)):
        n = sum(1 for t in times if t >= u)
        d = sum(1 for t, e in zip(times, events) if t == u and e)
        s *= Fraction(n - d, n)
        out[u] = s
    return out


def test_km_matches_exact_and_published():
    km = sv.kaplan_meier(T_6MP, E_6MP).set_index("time")
    ex = exact_km(T_6MP, E_6MP)
    for u, s in ex.items():
        assert km.loc[u, "surv"] == pytest.approx(float(s), abs=1e-12)
    assert float(ex[6]) == pytest.approx(18 / 21)
    for u, (s_pub, se_pub) in PUBLISHED_KM.items():
        assert round(km.loc[u, "surv"], 3) == pytest.approx(s_pub, abs=1e-3)
        assert round(km.loc[u, "se"], 3) == pytest.approx(se_pub, abs=1e-3)


def test_greenwood_exact():
    km = sv.kaplan_meier(T_6MP, E_6MP).set_index("time")
    ex = exact_km(T_6MP, E_6MP)
    acc = Fraction(0)
    for u in sorted(ex):
        n = sum(1 for t in T_6MP if t >= u)
        d = sum(1 for t, e in zip(T_6MP, E_6MP) if t == u and e)
        acc += Fraction(d, n * (n - d))
        var = ex[u] ** 2 * acc
        assert km.loc[u, "se"] ** 2 == pytest.approx(float(var), rel=1e-12)


def test_loglog_ci_brackets_and_plain_ci():
    km = sv.kaplan_meier(T_6MP, E_6MP)
    ev = km[km.n_event > 0]
    assert np.all(ev.lo < ev.surv) and np.all(ev.surv < ev.hi)
    plain = sv.kaplan_meier(T_6MP, E_6MP, ci="plain").set_index("time")
    assert plain.loc[6, "lo"] == pytest.approx(18 / 21 - 1.959963985 * plain.loc[6, "se"], rel=1e-9)


def test_logrank_two_groups_published():
    t = T_6MP + T_PLA
    e = E_6MP + E_PLA
    g = ["6mp"] * 21 + ["pla"] * 21
    r = sv.logrank(t, e, g)
    assert r["df"] == 1
    assert round(r["chi2"], 2) == pytest.approx(PUBLISHED_LOGRANK, abs=0.005)
    assert r["observed"].sum() == pytest.approx(r["expected"].sum())
    assert r["observed"][0] == 9 and r["observed"][1] == 21


def test_logrank_k_groups_reduced_equals_pseudoinverse():
    rng = np.random.default_rng(7)
    t = np.round(rng.exponential(10, 60), 0)
    e = (rng.random(60) < 0.7).astype(int)
    g = np.repeat(["a", "b", "c"], 20)
    r = sv.logrank(t, e, g)
    u = r["observed"] - r["expected"]
    full = float(u @ np.linalg.pinv(r["variance"]) @ u)
    assert r["chi2"] == pytest.approx(full, rel=1e-8)
    assert r["df"] == 2
    r2 = sv.logrank(t, e, g[::-1])
    assert r2["chi2"] == pytest.approx(sv.logrank(t, e, g[::-1])["chi2"])


def test_logrank_null_calibration():
    rng = np.random.default_rng(41)
    ps = []
    for _ in range(300):
        t = rng.exponential(5, 40)
        e = (t < 8).astype(int)
        t = np.minimum(t, 8)
        ps.append(sv.logrank(t, e, np.repeat([0, 1], 20))["p"])
    assert 0.02 <= np.mean(np.array(ps) < 0.05) <= 0.09


def test_rmst_exact_6mp_and_uncensored_identity():
    tau = 23
    ex = exact_km(T_6MP, E_6MP)
    knots = [0] + sorted(ex)
    s_prev, area = Fraction(1), Fraction(0)
    for a, b in zip(knots, knots[1:] + [tau]):
        if a >= tau:
            break
        area += s_prev * (min(b, tau) - a)
        s_prev = ex.get(b, s_prev)
    assert sv.rmst(T_6MP, E_6MP, tau)["rmst"] == pytest.approx(float(area), rel=1e-12)
    x = np.array([3.0, 5, 8, 12, 30])
    assert sv.rmst(x, np.ones(5, int), 10)["rmst"] == pytest.approx(np.minimum(x, 10).mean())


def test_rmst_se_close_to_bootstrap():
    rng = np.random.default_rng(3)
    t = rng.exponential(10, 80)
    e = (t < 25).astype(int)
    t = np.minimum(t, 25)
    r = sv.rmst(t, e, 20)
    boots = [sv.rmst(t[i], e[i], 20)["rmst"] for i in (rng.integers(0, 80, 80) for _ in range(800))]
    assert r["se"] == pytest.approx(np.std(boots, ddof=1), rel=0.2)


def test_bootstrap_rmst_diff_contains_point():
    r = sv.bootstrap_rmst_diff((T_6MP, E_6MP), (T_PLA, E_PLA), 23, n_boot=500)
    assert r["lo"] <= r["diff"] <= r["hi"]
    assert r["diff"] > 0


def test_flip_probability_hand_example():
    a = ([1.0, 1.0, 9.0], [1, 1, 1])
    b = ([3.0, 3.0, 3.0], [1, 1, 1])
    r = sv.ranking_flip_probability(a, b, tau=10, paired=True, n_boot=200)
    assert r["reference"] == -1
    assert r["flip"] == pytest.approx(2 / 3)
    assert r["same"] == pytest.approx(1 / 3)
    ru = sv.ranking_flip_probability(a, b, tau=10, paired=False, n_boot=200)
    assert ru["flip"] == pytest.approx(6 / 9)


def test_flip_probability_dominance_and_censoring():
    a = ([1.0, 2.0, 3.0], [1, 1, 1])
    b = ([30.0, 30.0, 30.0], [0, 0, 0])
    r = sv.ranking_flip_probability(a, b, tau=30, n_boot=200)
    assert r["reference"] == 1 and r["flip"] == 0 and r["same"] == 1 and r["hi"] == 0
    c = ([5.0, 2.0, 3.0], [0, 1, 1])
    r2 = sv.ranking_flip_probability(c, b, tau=30, n_boot=50)
    assert r2["undecidable"] == pytest.approx(1 / 3)


def test_km_quantile():
    km = sv.kaplan_meier(T_PLA, E_PLA)
    assert sv.km_quantile(km, 0.5) == 8.0
    assert np.isnan(sv.km_quantile(sv.kaplan_meier(T_6MP, E_6MP), 0.75))
