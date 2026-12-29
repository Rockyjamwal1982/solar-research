"""The statistical laboratory's request handler, shared by the server and the browser version."""
from types import SimpleNamespace
import pandas as pd
from . import frame, configs as C, stats as S
def run(p):
    """One analysis. p holds the same fields as the request, with the configuration already validated."""
    b = SimpleNamespace(**p)
    if b.variable not in frame.VARS or (b.variable2 and b.variable2 not in frame.VARS): raise ValueError("Unknown variable")
    if b.window not in S.WINDOWS: raise ValueError("Unknown window")
    df = frame.get(); D = [x.date() for x in df.index]; full = df; df = df.loc[str(b.start or D[0]):str(b.end or D[-1])]
    if len(df) < 365: raise ValueError("Choose a period of at least one year")
    i0 = full.index.get_loc(df.index[0]); sl = slice(i0, i0 + len(df)); mk = None
    if b.config: c = b.config; mk = C.mask([e for e in frame.cached_episodes(c) if e["start"].date() <= D[-1]], D)[sl]
    if b.method == "event":
        if mk is None: raise ValueError("Choose a configuration")
        o = S.event_test(df, b.variable, mk, b.window, b.control); o["verdict"], o["verdict_text"] = S.verdict(o); return o
    if b.method == "regression":
        if mk is None: raise ValueError("Choose a configuration")
        return S.regression(df, b.variable, mk.astype(float), "configuration", b.window, b.family, b.control != "none")
    if b.method == "circular":
        T = frame.positions()
        if b.body not in T["lon"]: raise ValueError("Choose a body")
        return S.circular(df, b.variable, T["lon"][b.body][:len(D)][sl], b.control)
    dd = df[df.cycle.notna()]; res = lambda v: S.residual(dd[v], dd.cycle, dd.phase, b.control) if b.control != "none" else dd[v]
    if b.method == "series": return S.time_series(res(b.variable))
    if b.method == "anomaly": return S.anomalies(dd[b.variable], z=b.threshold)
    if not b.variable2 or b.variable2 == b.variable: raise ValueError("Choose two different variables")
    x, y = res(b.variable), res(b.variable2)
    if b.method == "cross": return S.cross_correlation(x, y, b.max_lag)
    o = S.correlation(x, y); q = pd.concat([x, y], axis=1).dropna(); q = q.iloc[:: max(1, len(q) // 1200)]; o["scatter"] = [[S.r(u, 4), S.r(v, 4)] for u, v in q.to_numpy()]; return o
