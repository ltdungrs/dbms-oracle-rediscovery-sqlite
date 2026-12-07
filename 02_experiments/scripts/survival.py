# -*- coding: utf-8 -*-
"""Right-censored survival analysis for F41 (numpy/scipy/pandas only; lifelines is not installed).

Conventions: `times` are observed times (event or censoring), `events` are 1 = event observed, 0 = right-censored.
In F41 an event is the first matched rediscovery of a known bug; censoring happens at the run budget.

Functions
  kaplan_meier(times, events, alpha=0.05, ci="log-log")  -> DataFrame (Greenwood variance)
  km_quantile(km, p)                                     -> smallest t with S(t) <= 1 - p (NaN if not reached)
  logrank(times, events, groups)                         -> dict(chi2, df, p, observed, expected)   (k >= 2 groups)
  rmst(times, events, tau)                               -> dict(rmst, se)   (Klein & Moeschberger variance)
  bootstrap_rmst_diff(a, b, tau, ...)                    -> dict(diff, lo, hi)
  ranking_flip_probability(a, b, tau, ...)               -> dict(flip, same, tie, reference, lo, hi)
"""
import numpy as np
import pandas as pd
from scipy import stats


def _arrays(times, events):
    t = np.asarray(times, dtype=float)
    e = np.asarray(events, dtype=int)
    if t.shape != e.shape or t.ndim != 1:
        raise ValueError("times and events must be 1-D arrays of equal length")
    if np.any(t < 0) or not np.all(np.isin(e, (0, 1))):
        raise ValueError("times must be >= 0 and events in {0,1}")
    return t, e


def _risk_table(t, e):
    ut = np.unique(t)
    n_risk = np.array([(t >= u).sum() for u in ut])
    d = np.array([((t == u) & (e == 1)).sum() for u in ut])
    c = np.array([((t == u) & (e == 0)).sum() for u in ut])
    return ut, n_risk, d, c


def kaplan_meier(times, events, alpha=0.05, ci="log-log"):
    t, e = _arrays(times, events)
    ut, n, d, c = _risk_table(t, e)
    surv = np.cumprod(1.0 - d / n)
    with np.errstate(divide="ignore", invalid="ignore"):
        term = np.where(d > 0, d / (n * (n - d)), 0.0)
    gsum = np.cumsum(term)
    with np.errstate(invalid="ignore"):
        se = np.where(surv > 0, surv * np.sqrt(gsum), 0.0)
    z = stats.norm.ppf(1 - alpha / 2)
    if ci == "plain":
        lo, hi = np.clip(surv - z * se, 0, 1), np.clip(surv + z * se, 0, 1)
    elif ci == "log-log":
        with np.errstate(divide="ignore", invalid="ignore"):
            se_theta = np.sqrt(gsum) / np.abs(np.log(surv))
            lo = surv ** np.exp(z * se_theta)
            hi = surv ** np.exp(-z * se_theta)
        undefined = (surv <= 0) | (surv >= 1) | ~np.isfinite(gsum)
        lo = np.where(undefined, np.nan, lo)
        hi = np.where(undefined, np.nan, hi)
    else:
        raise ValueError("ci must be 'log-log' or 'plain'")
    return pd.DataFrame(dict(time=ut, n_risk=n, n_event=d, n_censor=c, surv=surv, se=se, lo=lo, hi=hi))


def km_quantile(km, p):
    hit = km.loc[km["surv"] <= 1 - p + 1e-12, "time"]
    return float(hit.iloc[0]) if len(hit) else float("nan")


def logrank(times, events, groups):
    t, e = _arrays(times, events)
    g = np.asarray(groups)
    labels = list(pd.unique(g))
    k = len(labels)
    if k < 2:
        raise ValueError("need >= 2 groups")
    gi = np.array([labels.index(x) for x in g])
    obs = np.zeros(k)
    exp_ = np.zeros(k)
    V = np.zeros((k, k))
    for u in np.unique(t[e == 1]):
        at_risk = t >= u
        n = at_risk.sum()
        dead = (t == u) & (e == 1)
        dtot = dead.sum()
        ng = np.array([(at_risk & (gi == j)).sum() for j in range(k)], dtype=float)
        dg = np.array([(dead & (gi == j)).sum() for j in range(k)], dtype=float)
        obs += dg
        exp_ += dtot * ng / n
        if n > 1:
            f = dtot * (n - dtot) / (n * n * (n - 1))
            V += f * (np.diag(ng) * n - np.outer(ng, ng))
    u_vec = (obs - exp_)[:-1]
    chi2 = float(u_vec @ np.linalg.solve(V[:-1, :-1], u_vec))
    df = k - 1
    return dict(chi2=chi2, df=df, p=float(stats.chi2.sf(chi2, df)), labels=labels, observed=obs, expected=exp_,
                variance=V)


def rmst(times, events, tau):
    km = kaplan_meier(times, events, ci="plain")
    knots = np.concatenate(([0.0], km["time"].to_numpy()))
    s_left = np.concatenate(([1.0], km["surv"].to_numpy()))
    keep = knots < tau
    knots, s_left = knots[keep], s_left[keep]
    widths = np.diff(np.concatenate((knots, [tau])))
    area = float(np.sum(s_left * widths))
    # Klein & Moeschberger (2003) eq. 4.5.2-type variance: sum_j A_j^2 d_j / (n_j (n_j - d_j)), A_j = int_{t_j}^{tau} S
    var = 0.0
    tail = np.cumsum((s_left * widths)[::-1])[::-1]
    for i, row in enumerate(km.itertuples()):
        if row.time >= tau or row.n_event == 0:
            continue
        j = int(np.searchsorted(knots, row.time))
        A = tail[j]
        if row.n_risk > row.n_event:
            var += A * A * row.n_event / (row.n_risk * (row.n_risk - row.n_event))
    return dict(rmst=area, se=float(np.sqrt(var)), tau=float(tau))


def _restricted(t, e, tau):
    x = np.minimum(t, tau)
    decidable = (e == 1) | (t >= tau)
    return x, decidable


def bootstrap_rmst_diff(a, b, tau, n_boot=10000, seed=41, paired=False, alpha=0.05):
    ta, ea = _arrays(*a)
    tb, eb = _arrays(*b)
    if paired and len(ta) != len(tb):
        raise ValueError("paired bootstrap needs equal N")
    rng = np.random.default_rng(seed)
    diff = rmst(ta, ea, tau)["rmst"] - rmst(tb, eb, tau)["rmst"]
    out = np.empty(n_boot)
    for i in range(n_boot):
        ia = rng.integers(0, len(ta), len(ta))
        ib = ia if paired else rng.integers(0, len(tb), len(tb))
        out[i] = rmst(ta[ia], ea[ia], tau)["rmst"] - rmst(tb[ib], eb[ib], tau)["rmst"]
    lo, hi = np.quantile(out, [alpha / 2, 1 - alpha / 2])
    return dict(diff=float(diff), lo=float(lo), hi=float(hi), n_boot=n_boot, seed=seed)


def _flip_stats(ta, ea, tb, eb, tau, paired):
    ra, rb = rmst(ta, ea, tau)["rmst"], rmst(tb, eb, tau)["rmst"]
    ref = int(np.sign(rb - ra))  # +1: A better (smaller RMST = faster rediscovery), -1: B better, 0: tie
    xa, da = _restricted(ta, ea, tau)
    xb, db = _restricted(tb, eb, tau)
    if paired:
        pairs = [(i, i) for i in range(len(ta))]
    else:
        pairs = [(i, j) for i in range(len(ta)) for j in range(len(tb))]
    opp = same = tie = undec = 0
    for i, j in pairs:
        if not (da[i] and db[j]):
            undec += 1
            continue
        s = int(np.sign(xb[j] - xa[i]))
        if s == 0 or ref == 0:
            tie += 1
        elif s == ref:
            same += 1
        else:
            opp += 1
    m = len(pairs)
    return ref, opp / m, same / m, tie / m, undec / m


def ranking_flip_probability(a, b, tau, paired=True, n_boot=2000, seed=41, alpha=0.05):
    """Probability that ONE run per arm ranks two oracles opposite to the N-run RMST ranking.

    a, b: (times, events) over N seeds; paired=True compares seed i with seed i (paired design), else all N x N.
    A single-run comparison uses min(T, tau); a run censored before tau is undecidable and reported separately.
    The point estimate uses the full sample as reference; the bootstrap resamples seeds, recomputes both the
    reference ranking and the flip share, and gives a percentile interval.
    """
    ta, ea = _arrays(*a)
    tb, eb = _arrays(*b)
    if paired and len(ta) != len(tb):
        raise ValueError("paired comparison needs equal N")
    ref, flip, same, tie, undec = _flip_stats(ta, ea, tb, eb, tau, paired)
    rng = np.random.default_rng(seed)
    boots = np.empty(n_boot)
    for k in range(n_boot):
        ia = rng.integers(0, len(ta), len(ta))
        ib = ia if paired else rng.integers(0, len(tb), len(tb))
        boots[k] = _flip_stats(ta[ia], ea[ia], tb[ib], eb[ib], tau, paired)[1]
    lo, hi = np.quantile(boots, [alpha / 2, 1 - alpha / 2])
    return dict(reference=ref, flip=flip, same=same, tie=tie, undecidable=undec, lo=float(lo), hi=float(hi),
                n_boot=n_boot, seed=seed, paired=paired)
