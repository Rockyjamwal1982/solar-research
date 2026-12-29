"""Statistical laboratory. Every test keeps three facts in view: solar data are strongly autocorrelated,
they follow an 11-year cycle, and many comparisons are made at once."""
import inspect, warnings
import numpy as np, pandas as pd
from scipy import stats as st
import statsmodels.api as sm
from statsmodels.tsa.stattools import acf, adfuller
_ADF = dict(result_object=False) if "result_object" in inspect.signature(adfuller).parameters else {}   # statsmodels 0.15 added a new return type
WINDOWS = {"same": (0, 0), "24h": (1, 1), "48h": (1, 2), "72h": (1, 3), "7d": (1, 7), "14d": (1, 14), "30d": (1, 30)}
WLABEL = {"same": "Same day", "24h": "Next 24 hours", "48h": "Next 48 hours", "72h": "Next 72 hours", "7d": "Next 7 days", "14d": "Next 14 days", "30d": "Next 30 days"}
MIN_EPISODES = 8; BLOCK = 81            # 81 days = three solar rotations
TRAIN = (20, 21, 22, 23); TEST = (24, 25)
def r(x, n=6): return None if x is None or not np.isfinite(x) else float(f"{x:.{n}g}")
def forward(y: pd.Series, w):
    """Mean outcome over the window that follows each day. Windows with over half the days missing are dropped."""
    a, b = WINDOWS[w]
    if (a, b) == (0, 0): return y
    v = y.to_numpy(float); n = len(v); ok = np.isfinite(v); c = np.concatenate([[0], np.cumsum(np.where(ok, v, 0))]); k = np.concatenate([[0], np.cumsum(ok)]); i = np.arange(n); lo, hi = np.minimum(i + a, n), np.minimum(i + b + 1, n); cnt = k[hi] - k[lo]
    with np.errstate(all="ignore"): out = (c[hi] - c[lo]) / cnt
    out[cnt < (b - a + 1) / 2] = np.nan; return pd.Series(out, y.index)
def residual(y, cycle, phase, control):
    """Remove the solar-cycle level. cycle_phase: a baseline through the mean of each tenth of each cycle. local: centred 365-day mean."""
    if control == "none": return y - y.mean()
    if control == "local": return y - y.rolling(365, center=True, min_periods=120).mean()
    if control != "cycle_phase": raise ValueError("Unknown control")
    g = cycle * 100 + np.minimum((phase * 10).fillna(-1).astype(int), 9); t = pd.Series(np.arange(len(y), dtype=float), y.index).where(y.notna()); k = pd.DataFrame(dict(t=t, y=y)).groupby(g).mean().dropna().sort_values("t")
    return y - np.interp(np.arange(len(y)), k.t, k.y) if len(k) else y * np.nan   # averages of each tenth, joined by straight lines so no steps remain
def _blocks(cycle, phase): c = (cycle.fillna(0) * 2 + (phase >= .5)).to_numpy(); return np.split(np.arange(len(c)), np.flatnonzero(np.diff(c)) + 1)
def _xs(a, b): return np.fft.irfft(np.fft.rfft(a) * np.conj(np.fft.rfft(b)), len(a))   # sum a[t] b[t-s] for every circular shift s
def _diff(S, N, R, V):
    with np.errstate(all="ignore"): return S / N - (R - S) / (V - N)
def shift_null(resid, mask, blocks, n=5000, seed=7):
    """Null distribution: the configuration dates are moved by an independent random amount inside every half solar cycle.
    This keeps the spacing of events and the persistence of the solar data."""
    rng = np.random.default_rng(seed); y = np.nan_to_num(resid); v = np.isfinite(resid).astype(float); m = mask.astype(float); S = np.zeros(n); N = np.zeros(n)
    for b in blocks:
        if len(b) < 60 or not m[b].any(): 
            S += (y[b] * m[b]).sum(); N += (v[b] * m[b]).sum(); continue
        s = rng.integers(0, len(b), n); S += _xs(y[b], m[b])[s]; N += np.round(_xs(v[b], m[b]))[s]
    return _diff(S, N, y.sum(), v.sum())
def block_boot(resid, mask, n=2000, L=BLOCK, seed=11):
    rng = np.random.default_rng(seed); y = np.nan_to_num(resid); v = np.isfinite(resid).astype(float); m = mask.astype(float); T = len(y); k = int(np.ceil(T / L)); st0 = rng.integers(0, T - L + 1, (n, k))
    q = lambda a: (lambda c: (c[st0 + L] - c[st0]).sum(1))(np.concatenate([[0], np.cumsum(a)]))
    Si, Ni, S, V = q(y * m), q(v * m), q(y), q(v); d = _diff(Si, Ni, S, V); return d[np.isfinite(d)]
def n_eff(x, y=None, maxlag=400):
    x = np.asarray(x, float); y = x if y is None else np.asarray(y, float); n = len(x); L = min(maxlag, n // 4)
    if n < 20 or x.std() == 0 or y.std() == 0: return float(n)
    a, b = acf(x, nlags=L, fft=True)[1:], acf(y, nlags=L, fft=True)[1:]; z = np.flatnonzero(a * b < 0.01); K = z[0] if len(z) else L; f = 1 + 2 * np.sum((1 - np.arange(1, K + 1) / n) * a[:K] * b[:K]); return float(min(n, max(3, n / max(f, 1e-9))))
def count_episodes(mask, valid):
    m = mask & valid; return int(m[0]) + int(((~m[:-1]) & m[1:]).sum()) if len(m) else 0
def event_test(df, var, mask, window="same", control="cycle_phase", binary=False, n_perm=5000, n_boot=2000, detail=True, episodes=None):
    """Compare configuration days with all other days for one outcome and one window."""
    d = df[df.cycle.notna()]; mask = np.asarray(mask, bool)[df.cycle.notna().to_numpy()]; y = forward(d[var], window); res = residual(y, d.cycle, d.phase, control); R = res.to_numpy(float); ok = np.isfinite(R); cy = d.cycle.to_numpy()
    first, last = (np.flatnonzero(ok)[[0, -1]] if ok.any() else (0, 0)); sl = slice(first, last + 1); d, mask, y, R, ok, cy = d.iloc[sl], mask[sl], y.iloc[sl], R[sl], ok[sl], cy[sl]; Y = y.to_numpy(float)
    ep = count_episodes(mask, ok); ni, no = int((mask & ok).sum()), int((~mask & ok).sum()); out = dict(variable=var, window=window, control=control, n_event_days=ni, n_other_days=no, episodes=ep, period=[str(d.index[0].date()), str(d.index[-1].date())], missing_days=int((~ok).sum()))
    if ni < 10 or no < 100 or ep < 2: return dict(out, status="insufficient", p=None, effect=None, reason="Too few configuration days with observations")
    blocks = _blocks(d.cycle, d.phase); obs = float(R[mask & ok].mean() - R[~mask & ok].mean()); null = shift_null(R, mask, blocks, n_perm); null = null[np.isfinite(null)]; c = null.mean(); p = (1 + np.sum(np.abs(null - c) >= abs(obs - c))) / (1 + len(null)); sd = float(np.nanstd(R)); mo = float(Y[~mask & ok].mean()); boot = block_boot(R, mask, n_boot)
    lo, hi = np.percentile(boot, [2.5, 97.5]) if len(boot) > 200 else (np.nan, np.nan)
    out.update(status="ok" if ep >= MIN_EPISODES else "few_episodes", effect=r(obs), ci=[r(lo), r(hi)], cohens_d=r(obs / sd) if sd else None, relative=r(obs / mo) if mo > 0 and var not in ("dst", "dst_min", "bz", "by") else None, mean_event=r(Y[mask & ok].mean()), mean_other=r(mo), p=r(p), null_sd=r(null.std()), min_detectable=r(2.8 * null.std()), n_eff=r(n_eff(R[ok])))
    if not detail: return out
    out["naive_p"] = r(st.ttest_ind(Y[mask & ok], Y[~mask & ok], equal_var=False).pvalue); per = []
    for k in sorted(set(cy)):
        q = cy == k; a = mask & ok & q; b = ~mask & ok & q
        if a.sum() >= 3 and b.sum() >= 50: per.append(dict(cycle=int(k), effect=r(R[a].mean() - R[b].mean()), n_days=int(a.sum()), episodes=count_episodes(mask & q, ok), mean_event=r(Y[a].mean()), mean_other=r(Y[b].mean())))
    out["per_cycle"] = per; sg = [x for x in per if x["effect"] is not None and x["episodes"] >= 1]; same = sum(np.sign(x["effect"]) == np.sign(obs) for x in sg); out["repeatability"] = dict(cycles=len(sg), same_sign=int(same), sign_test_p=r(st.binomtest(int(same), len(sg)).pvalue) if sg else None)
    def part(cs):
        q = np.isin(cy, cs); a, b = mask & ok & q, ~mask & ok & q
        if a.sum() < 10 or b.sum() < 100: return None
        i = np.flatnonzero(q); e = float(R[a].mean() - R[b].mean()); nl = shift_null(R[i], mask[i], _blocks(d.cycle.iloc[i], d.phase.iloc[i]), n_perm, 23); nl = nl[np.isfinite(nl)]; mc = nl.mean(); return dict(effect=r(e), p=r((1 + np.sum(np.abs(nl - mc) >= abs(e - mc))) / (1 + len(nl))), episodes=count_episodes(mask & q, ok), n_days=int(a.sum()))
    tr, te = part(TRAIN), part(TEST); out["out_of_sample"] = dict(train_cycles=list(TRAIN), test_cycles=list(TEST), train=tr, test=te, replicated=bool(tr and te and np.sign(tr["effect"]) == np.sign(te["effect"]) and tr["p"] < .05 and te["p"] < .05) if tr and te else None)
    h, e = np.histogram(null, 40); out["null_histogram"] = dict(counts=h.tolist(), edges=[r(x) for x in e]); return out
def verdict(t, p_adj=None):
    """Plain wording for a result. It never speaks of cause."""
    if t.get("p") is None: return "insufficient", "Not enough configuration days with observations to test."
    if t["episodes"] < MIN_EPISODES: return "insufficient", f"Only {t['episodes']} separate occurrences in the record. No conclusion can be drawn."
    pa = t["p"] if p_adj is None else p_adj; o = (t.get("out_of_sample") or {}).get("replicated"); rp = t.get("repeatability") or {}; steady = rp.get("cycles", 0) >= 3 and rp.get("same_sign", 0) >= rp["cycles"] - 1
    if pa < .05 and o and steady: return "supported", "A statistical association that survives correction and repeats in cycles 24–25. This is not evidence of cause."
    if t["p"] < .05: return "suggestive", "A difference appears, but it does not pass every check (multiple-testing correction, repeat in cycles 24–25, agreement between cycles)."
    return "not_supported", "No difference beyond what randomly shifted dates produce."
def adjust(ps, method="bh"):
    p = np.array([np.nan if x is None else x for x in ps], float); ok = np.isfinite(p); q = p[ok]; m = len(q); o = np.argsort(q); out = np.full(len(p), np.nan)
    if m == 0: return [None] * len(p)
    if method == "bh": a = np.minimum.accumulate((q[o] * m / np.arange(1, m + 1))[::-1])[::-1]
    elif method == "holm": a = np.maximum.accumulate(q[o] * (m - np.arange(m)))
    elif method == "bonferroni": a = q[o] * m
    else: raise ValueError("method")
    z = np.empty(m); z[o] = np.minimum(a, 1); out[ok] = z; return [None if not np.isfinite(x) else float(x) for x in out]
def _pair(x, y): d = pd.concat([x, y], axis=1).dropna(); return d.iloc[:, 0].to_numpy(float), d.iloc[:, 1].to_numpy(float)
def correlation(x, y, n_boot=1000, n_perm=2000, seed=5):
    a, b = _pair(x, y); n = len(a)
    if n < 30 or a.std() == 0 or b.std() == 0: raise ValueError("Not enough overlapping observations for a correlation")
    pr, sr = st.pearsonr(a, b), st.spearmanr(a, b); s = slice(None, None, max(1, n // 8000)); kt = st.kendalltau(a[s], b[s]); ne = n_eff(a, b); t = pr.statistic * np.sqrt(max(ne - 2, 1) / max(1 - pr.statistic ** 2, 1e-12)); rng = np.random.default_rng(seed); L = min(BLOCK, n // 5); bs = []
    k = int(np.ceil(n / L))
    for _ in range(n_boot): i = (rng.integers(0, n - L + 1, k)[:, None] + np.arange(L)).ravel()[:n]; bs.append(np.corrcoef(a[i], b[i])[0, 1])
    za, zb = (a - a.mean()) / a.std(), (b - b.mean()) / b.std(); R = _xs(za, zb) / n; nl = R[min(30, n // 10):n - min(30, n // 10)]
    return dict(n=n, n_effective=r(ne), pearson=dict(r=r(pr.statistic), p_naive=r(pr.pvalue), p_effective_n=r(2 * st.t.sf(abs(t), max(ne - 2, 1)))), spearman=dict(r=r(sr.statistic), p_naive=r(sr.pvalue)), kendall=dict(tau=r(kt.statistic), p_naive=r(kt.pvalue), sampled_every=s.step), ci95=[r(v) for v in np.nanpercentile(bs, [2.5, 97.5])], p_shift=r((1 + np.sum(np.abs(nl) >= abs(pr.statistic))) / (1 + len(nl))), r_squared=r(pr.statistic ** 2))
def cross_correlation(x, y, max_lag=60):
    """Positive lag: x leads y by that many days."""
    x, y = x.align(y, join="inner"); out = []
    for k in range(-max_lag, max_lag + 1):
        a, b = _pair(x, y.shift(-k)); out.append(dict(lag=k, r=r(np.corrcoef(a, b)[0, 1]) if len(a) > 30 and a.std() and b.std() else None, n=len(a)))
    a, b = _pair(x, y); ne = n_eff(a, b); best = max((o for o in out if o["r"] is not None), key=lambda o: abs(o["r"]), default=None); return dict(lags=out, peak=best, band95=r(1.96 / np.sqrt(ne)), n_effective=r(ne))
def _phase_design(d):
    p = d.phase.to_numpy(float); X = pd.DataFrame({"sin1": np.sin(2 * np.pi * p), "cos1": np.cos(2 * np.pi * p), "sin2": np.sin(4 * np.pi * p), "cos2": np.cos(4 * np.pi * p)}, index=d.index); C = pd.get_dummies(d.cycle.astype(int), prefix="cycle", drop_first=True, dtype=float)
    I = {f"{c}_{k}": C[c] * X[k] for c in C for k in ("sin1", "cos1")}; return pd.concat([X, C, pd.DataFrame(I, index=d.index)], axis=1)
def regression(df, var, predictor, name, window="same", family="ols", phase_control=True):
    """OLS, Poisson or negative binomial, with Newey-West errors (81 days) and a cycles 24-25 hold-out check."""
    d = df[df.cycle.notna()].copy(); d["_y"] = forward(d[var], window); d["_x"] = pd.Series(predictor, df.index).reindex(d.index).astype(float); d = d.dropna(subset=["_y", "_x"]); d = d[d.groupby("cycle")["_y"].transform("size") > 200]
    if len(d) < 300 or d._x.std() == 0: raise ValueError("Not enough varying data for a regression")
    B = _phase_design(d) if phase_control else pd.DataFrame(index=d.index); B = B.loc[:, B.std() > 0] if B.shape[1] else B; X = sm.add_constant(pd.concat([d[["_x"]], B], axis=1).rename(columns={"_x": name}))
    if family != "ols" and (d._y < 0).any(): raise ValueError("Poisson and negative binomial models need counts; choose a count variable")
    hac = dict(cov_type="HAC", cov_kwds=dict(maxlags=BLOCK)); disp = None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore"); po = sm.GLM(d._y, X, family=sm.families.Poisson()).fit() if family != "ols" else None
        if family == "ols": f = sm.OLS(d._y, X).fit(**hac)
        elif family == "poisson": f = sm.GLM(d._y, X, family=sm.families.Poisson()).fit(**hac); disp = po.pearson_chi2 / po.df_resid
        else:
            mu = po.mu; al = max(1e-6, float(np.sum((d._y - mu) ** 2 - d._y) / np.sum(mu ** 2))); f = sm.GLM(d._y, X, family=sm.families.NegativeBinomial(alpha=al)).fit(**hac); disp = al
    ci = f.conf_int().loc[name]; b = f.params[name]; out = dict(family=family, n=int(f.nobs), predictor=name, coefficient=r(b), std_error=r(f.bse[name]), ci=[r(ci[0]), r(ci[1])], p=r(f.pvalues[name]), aic=r(f.aic), dispersion=r(disp), r_squared=r(f.rsquared) if family == "ols" else None, rate_ratio=None if family == "ols" else dict(value=r(np.exp(b)), ci=[r(np.exp(ci[0])), r(np.exp(ci[1]))]), errors="Newey–West, 81-day lag", phase_control=phase_control)
    q = d.cycle.isin(TRAIN).to_numpy()   # hold-out: does the planetary term improve prediction of unseen cycles, given the smoothed sunspot level?
    base = sm.add_constant(d[["ssn_smoothed"]].assign(sq=d.ssn_smoothed ** 2)); good = base.notna().all(axis=1).to_numpy()
    if (q & good).sum() > 300 and (~q & good).sum() > 200 and d._x[q].std() > 0:
        fam = sm.families.Gaussian() if family == "ols" else sm.families.Poisson(); full = base.assign(x=d._x); D = []
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            for Z in (base, full): g = sm.GLM(d._y[q & good], Z[q & good], family=fam).fit(); D.append(fam.deviance(d._y[~q & good], g.predict(Z[~q & good])))
        out["holdout"] = dict(train="cycles 20–23", test="cycles 24–25", deviance_without=r(D[0]), deviance_with=r(D[1]), skill_percent=r(100 * (1 - D[1] / D[0]), 4), improves=bool(D[1] < D[0]))
    return out
def time_series(y, max_period=6000):
    s = y.dropna(); full = y.loc[s.index[0]:s.index[-1]]; f = full.interpolate(limit=30).dropna(); z = (f - f.mean()).to_numpy(); n = len(z); P = np.abs(np.fft.rfft(z * np.hanning(n), 4 * n)) ** 2; fr = np.fft.rfftfreq(4 * n); k = (fr > 1 / min(max_period, n / 2)) & (fr < 1 / 5); per, pw = 1 / fr[k], P[k] / P[1:].sum()
    pk = [i for i in range(1, len(pw) - 1) if pw[i] > pw[i - 1] and pw[i] > pw[i + 1]]; top = []
    for i in sorted(pk, key=lambda i: -pw[i]):
        if all(abs(np.log(per[i] / t["period_days"])) > .1 for t in top): top.append(dict(period_days=r(per[i], 5), power=r(pw[i], 4)))
        if len(top) == 8: break
    e = np.unique(np.round(np.logspace(np.log10(5), np.log10(per.max()), 400), 3)); ix = np.digitize(per, e); spec = [dict(period=r(per[ix == j].mean(), 5), power=r(pw[ix == j].max(), 4)) for j in np.unique(ix)]; ad = adfuller(z[:: max(1, n // 6000)], maxlag=30, autolag=None, **_ADF); A = acf(z, nlags=min(400, n // 4), fft=True)
    return dict(n=int(len(s)), missing=int(full.isna().sum()), mean=r(s.mean()), median=r(s.median()), sd=r(s.std()), min=r(s.min()), max=r(s.max()), first=str(s.index[0].date()), last=str(s.index[-1].date()), acf=[r(x, 4) for x in A], adf=dict(statistic=r(ad[0]), p=r(ad[1])), n_effective=r(n_eff(z)), spectrum=spec, periods=top)
def anomalies(y, window=365, z=4.0, limit=200):
    med = y.rolling(window, center=True, min_periods=60).median(); mad = (y - med).abs().rolling(window, center=True, min_periods=60).median() * 1.4826; s = (y - med) / mad.where(mad > 0); a = s[s.abs() >= z].dropna(); a = a.reindex(a.abs().sort_values(ascending=False).index)
    return dict(method=f"Robust z-score against a centred {window}-day median and MAD", threshold=z, total=int(len(a)), items=[dict(date=str(i.date()), value=r(y[i]), expected=r(med[i]), z=r(v, 4)) for i, v in a.head(limit).items()])
def circular(df, var, lon_deg, control="cycle_phase", n_perm=2000, seed=3):
    """Circular-linear association of an outcome with a planet's longitude (0-360 deg). Ordinary correlation on a longitude is meaningless,
    because 359 and 1 deg are neighbours. R runs from 0 to 1 and has no sign."""
    k = df.cycle.notna().to_numpy(); d = df[k]; L = np.radians(np.asarray(lon_deg, float)[k]); y = residual(d[var], d.cycle, d.phase, control).to_numpy(float); ok = np.isfinite(y); i0, i1 = np.flatnonzero(ok)[[0, -1]]; s = slice(i0, i1 + 1); d, L, y, ok = d.iloc[s], L[s], y[s], ok[s]; Y, v = np.nan_to_num(y), ok.astype(float); c, z = np.cos(L), np.sin(L); feats = [c, z, c * c, z * z, c * z]; rng = np.random.default_rng(seed); acc = np.zeros((7, n_perm + 1))
    for b in _blocks(d.cycle, d.phase):
        sh = np.concatenate([[0], rng.integers(0, len(b), n_perm)]); F = [_xs(v[b], f[b]) for f in feats] + [_xs(Y[b], c[b]), _xs(Y[b], z[b])]
        for i, f in enumerate(F): acc[i] += f[sh]
    n = v.sum(); my = Y.sum() / n; vy = (Y ** 2).sum() / n - my ** 2; mc, ms, cc, ss, cs, yc, ys = acc / n; vc, vs, cv = cc - mc ** 2, ss - ms ** 2, cs - mc * ms; sc, sy = yc - my * mc, ys - my * ms; det = vc * vs - cv ** 2; R2 = np.clip((sc ** 2 * vs - 2 * sc * sy * cv + sy ** 2 * vc) / np.where(det > 1e-12, det, np.nan) / vy, 0, 1); turns = abs(np.unwrap(L)[-1] - np.unwrap(L)[0]) / (2 * np.pi)
    b1 = (sc[0] * vs[0] - sy[0] * cv[0]) / det[0]; b2 = (sy[0] * vc[0] - sc[0] * cv[0]) / det[0]; nl = R2[1:][np.isfinite(R2[1:])]
    return dict(variable=var, R=r(np.sqrt(R2[0]), 4), r_squared=r(R2[0], 4), p=r((1 + np.sum(nl >= R2[0])) / (1 + len(nl)), 4), amplitude=r(np.hypot(b1, b2), 4), peak_longitude=r(np.degrees(np.arctan2(b2, b1)) % 360, 4), revolutions=r(turns, 3), n=int(n), status="ok" if turns >= 8 else "few_revolutions")
