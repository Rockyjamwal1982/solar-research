import numpy as np, pandas as pd, pytest
from scipy import stats as st
from scipy.signal import lfilter
from app import stats as S, ingest
def frame(seed=0, rho=.9, n0="1976-03-01", n1="2024-12-31"):
    i = pd.date_range(n0, n1); r = np.random.default_rng(seed); d = [x.date() for x in i]; f = pd.DataFrame(index=i); f["cycle"] = [ingest.cycle_of(x) for x in d]; f["phase"] = [ingest.phase_of(x) for x in d]; f["ssn_smoothed"] = 80 * np.sin(np.pi * f.phase) ** 2; f["y"] = f.ssn_smoothed + lfilter([1], [1, -rho], r.standard_normal(len(i))); return f
def every(n, per, w, off=0): m = np.zeros(n, bool); [m.__setitem__(slice(s, s + w), True) for s in range(off, n, per)]; return m
def test_adjustments_match_textbook():
    p = [.01, .02, .03, .04, .05]; assert np.allclose(S.adjust(p), [.05] * 5) and np.allclose(S.adjust(p, "holm"), [.05, .08, .09, .09, .09]) and np.allclose(S.adjust(p, "bonferroni"), [.05, .1, .15, .2, .25]) and S.adjust([None, .5]) == [None, .5]
    from statsmodels.stats.multitest import multipletests; q = np.random.default_rng(1).random(50) ** 2; assert np.allclose(S.adjust(q), multipletests(q, method="fdr_bh")[1]) and np.allclose(S.adjust(q, "holm"), multipletests(q, method="holm")[1])
def test_windows():
    y = pd.Series([1., 2, 3, 4, np.nan, np.nan, 7, 8]); assert S.forward(y, "same").equals(y) and S.forward(y, "24h").tolist()[:3] == [2, 3, 4]; w = S.forward(y, "48h"); assert w[0] == 2.5 and np.isnan(w[3]) and w[2] == 4
def test_shift_null_equals_brute_force():
    r = np.random.default_rng(3); y = r.standard_normal(90); y[5] = np.nan; m = every(90, 30, 4); v = np.isfinite(y); s = np.random.default_rng(9).integers(0, 90, 50); fast = S.shift_null(y, m, [np.arange(90)], 50, 9); slow = [y[np.roll(m, k) & v].mean() - y[~np.roll(m, k) & v].mean() for k in s]; assert np.allclose(fast, slow)
def test_false_alarm_rate():
    f = frame(); m = [every(len(f), int(p), 15, int(p) // 3) for p in np.random.default_rng(2).integers(80, 700, 120)]; ps = [S.event_test(frame(k), "y", m[k], n_perm=400, n_boot=10, detail=False)["p"] for k in range(120)]; assert np.mean(np.array(ps) < .05) < .11
def test_finds_a_planted_effect():
    f = frame(5, .5); m = every(len(f), 200, 20, 50); f["y"] += 1.2 * m; t = S.event_test(f, "y", m); assert t["p"] < .001 and t["ci"][0] > 0 and .8 < t["effect"] < 1.5 and t["out_of_sample"]["replicated"] and S.verdict(t)[0] == "supported"
def test_solar_cycle_does_not_leak(): f = frame(8, .5); m = ((f.phase > .4) & (f.phase < .5)).to_numpy(); t = S.event_test(f, "y", m); assert t["naive_p"] < 1e-20 and (t["p"] is None or t["p"] > .01 or t["episodes"] < 8) and S.verdict(t)[0] == "insufficient"
def test_too_few_cases(): f = frame(); m = np.zeros(len(f), bool); m[100:200] = True; t = S.event_test(f, "y", m); assert t["status"] == "insufficient" and t["p"] is None and S.verdict(t)[0] == "insufficient"
def test_correlation_matches_scipy():
    r = np.random.default_rng(1); a = pd.Series(r.standard_normal(500)); b = .5 * a + pd.Series(r.standard_normal(500)); c = S.correlation(a, b, 200); assert abs(c["pearson"]["r"] - st.pearsonr(a, b)[0]) < 1e-5 and abs(c["kendall"]["tau"] - st.kendalltau(a, b)[0]) < 1e-5 and c["ci95"][0] < c["pearson"]["r"] < c["ci95"][1] and c["n_effective"] > 350
def test_autocorrelation_shrinks_sample(): f = frame(1, .98); assert S.n_eff(S.residual(f.y, f.cycle, f.phase, "cycle_phase").to_numpy()) < len(f) / 15
def test_cross_correlation_finds_lag(): r = np.random.default_rng(2); x = pd.Series(r.standard_normal(1000)); assert S.cross_correlation(x, x.shift(5), 20)["peak"]["lag"] == 5
def test_regression_recovers_rate_ratio():
    f = frame(3); m = every(len(f), 100, 20).astype(float); r = np.random.default_rng(6); mu = np.exp(.3 + .01 * f.ssn_smoothed + .4 * m)
    f["cnt"] = r.poisson(mu); a = S.regression(f, "cnt", m, "configuration", family="poisson"); assert abs(a["rate_ratio"]["value"] - np.exp(.4)) < .06 and .9 < a["dispersion"] < 1.1 and a["holdout"]["improves"]
    f["cnt"] = r.negative_binomial(2, 2 / (2 + mu)); b = S.regression(f, "cnt", m, "configuration", family="nbinom"); assert abs(b["rate_ratio"]["value"] - np.exp(.4)) < .12 and .35 < b["dispersion"] < .65
def test_poisson_refuses_negative_values():
    f = frame(); f["y"] -= 200
    with pytest.raises(ValueError): S.regression(f, "y", every(len(f), 100, 9).astype(float), "c", family="poisson")
def test_period_found(): i = pd.date_range("2000-01-01", periods=4000); y = pd.Series(np.sin(2 * np.pi * np.arange(4000) / 27) + np.random.default_rng(0).normal(0, .5, 4000), i); assert abs(S.time_series(y)["periods"][0]["period_days"] - 27) < .2
def test_anomaly(): y = pd.Series(np.random.default_rng(0).standard_normal(1000), pd.date_range("2000-01-01", periods=1000)); y.iloc[500] = 25; assert S.anomalies(y, z=6)["items"][0]["date"] == str(y.index[500].date())
def test_circular_association():
    f = frame(2, .3); L = np.arange(len(f)) * 360 / 365.2564 % 360; f["z"] = np.random.default_rng(1).standard_normal(len(f)) + .5 * np.cos(np.radians(L - 40)); c = S.circular(f, "z", L); assert c["p"] < .01 and abs(c["peak_longitude"] - 40) < 6 and abs(c["amplitude"] - .5) < .06; f["w"] = np.random.default_rng(7).standard_normal(len(f)); assert S.circular(f, "w", L)["p"] > .02 and S.circular(f, "w", L / 30)["status"] == "few_revolutions"
