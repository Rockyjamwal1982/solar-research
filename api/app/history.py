"""Historical comparison across Solar Cycles 20-25."""
import datetime as dt
import numpy as np, pandas as pd
from . import frame, configs as C, stats as S
from .sources import CYCLES, phase_of, cycle_of
V = ["ssn", "f107_adj", "flares_mx", "cme", "kp", "dst"]
def _r(x, n=4): return S.r(x, n)
def compare(cfg, pad=0, today=None):
    """Every occurrence of a configuration since 1964, with what was measured during it and what is usual at that point of the cycle."""
    df = frame.get(); eps = frame.cached_episodes(cfg); today = today or dt.datetime.now(dt.timezone.utc); d = df[df.cycle.notna()]
    base = {v: d[v] - S.residual(d[v], d.cycle, d.phase, "cycle_phase") for v in V}
    st = frame.storms()
    out = []; now = [e for e in eps if e["start"] <= today <= e["end"]]; nxt = next((e for e in eps if e["start"] > today), None); ref = now[0] if now else nxt; rp = phase_of(ref["peak"].date()) if ref else None
    for e in eps:
        if e["start"] > today: continue
        a, b = (pd.Timestamp((e["start"] - dt.timedelta(days=pad)).date()), pd.Timestamp((e["end"] + dt.timedelta(days=pad)).date())); w = df.loc[a:b]; n = (b - a).days + 1; row = dict(start=e["start"].isoformat(), peak=e["peak"].isoformat(), end=e["end"].isoformat(), days=n, separation=_r(e["separation"]), detail=e["detail"], cycle=cycle_of(e["peak"].date()), phase=_r(phase_of(e["peak"].date()), 3), ongoing=e["end"] > today, values={}, usual={}, coverage={})
        for v in V:
            x = w[v].dropna(); row["coverage"][v] = round(len(x) / n, 2); row["values"][v] = _r(x.mean()) if len(x) >= n / 2 else None; u = base[v].reindex(w.index).dropna(); row["usual"][v] = _r(u.mean()) if len(u) else None
        t = st[(st.peak_time >= a.tz_localize("UTC")) & (st.peak_time < b.tz_localize("UTC") + pd.Timedelta(days=1))]; row["storms"] = int(len(t)); row["max_g"] = int(t.g_level.max()) if len(t) else 0; row["min_dst"] = _r(t.dst_min.min()) if len(t) else None
        row["phase_gap"] = _r(abs(row["phase"] - rp), 3) if rp is not None and row["phase"] is not None else None; out.append(row)
    mask = C.mask([e for e in eps if e["start"] <= today], [x.date() for x in df.index]); tests = []
    for v in V + ["storm"]: t = S.event_test(df, v, mask); t["verdict"], t["verdict_text"] = S.verdict(t); t.pop("null_histogram", None); tests.append(t)
    for t, q in zip(tests, S.adjust([t.get("p") for t in tests])): t["p_adjusted"] = S.r(q); t["verdict"], t["verdict_text"] = S.verdict(t, q)
    return dict(config=cfg, label=C.label(cfg), active=[dict(start=e["start"].isoformat(), peak=e["peak"].isoformat(), end=e["end"].isoformat()) for e in now], next=dict(start=nxt["start"].isoformat(), peak=nxt["peak"].isoformat(), end=nxt["end"].isoformat()) if nxt else None, matches=out[::-1], tests=tests,
        note="“Usual” is a baseline drawn through the averages of each tenth of the same solar cycle. Blank cells mean over half the days had no observation. Flares before September 1975 and CMEs before 1996 were not catalogued.")
def cycles():
    from sqlalchemy import text; from .db import engine
    df = frame.get(); out = []
    with engine.connect() as c:
        sm = pd.read_sql(text("select date,value from sunspot_records where series='smoothed' and value is not null and date>='1964-01-01' order by date"), c); mo = pd.read_sql(text("select date,value from sunspot_records where series='monthly' and value is not null and date>='1964-01-01' order by date"), c)
        st = pd.read_sql(text("select cycle,g_level,count(*) n,min(dst_min) dst from geomagnetic_storms where cycle is not null group by 1,2"), c)
    for n, (a, b) in CYCLES.items():
        d = df[df.cycle == n]; s = sm[(sm.date >= a) & ((sm.date < b) if b else True)]; i = s.value.idxmax(); y = (d.index[-1].date() - a).days / 365.25; mm = mo[(mo.date >= a) & ((mo.date < b) if b else True)]; j = mm.value.idxmax(); z = st[st.cycle == n]; tot = lambda c: int(d[c].sum()) if d[c].notna().any() else None
        out.append(dict(cycle=n, start=str(a), end=str(b) if b else None, length_years=round(((b or d.index[-1].date()) - a).days / 365.25, 1), elapsed_years=round(y, 1), smoothed_max=_r(s.value[i]), smoothed_max_date=str(s.date[i]), smoothed_min=_r(s.value.iloc[0]), monthly_max=_r(mm.value[j]), monthly_max_date=str(mm.date[j]), daily_max=_r(d.ssn.max()), spotless_days=int((d.ssn == 0).sum()), f107_max=_r(d.f107_adj.max()),
            flares_c=tot("f_c"), flares_m=tot("f_m"), flares_x=tot("f_x"), flares_mx_h=tot("flares_mx"), flares_x_h=tot("flares_x"), cmes=tot("cme"), cmes_fast=tot("cme_fast"), storms={f"G{g}": int(z[z.g_level == g].n.sum()) for g in range(1, 6)}, min_dst=_r(z.dst.min()), mean_kp=_r(d.kp.mean(), 3),
            coverage={v: round(float(d[v].notna().mean()), 2) for v in ("ssn", "f107", "flares", "cme", "speed", "kp", "dst", "ae")}))
    return out
def cycle_curves():
    from sqlalchemy import text; from .db import engine
    with engine.connect() as c: q = pd.read_sql(text("select series,date,value from sunspot_records where series in ('smoothed','monthly') and value is not null and date>='1964-10-01' order by date"), c)
    o = {}
    for n, (a, b) in CYCLES.items():
        o[n] = {s: [[round((x.year - a.year) + (x.month - a.month) / 12, 3), v] for x, v in zip(z.date, z.value) if x >= a and (b is None or x < b)] for s, z in q.groupby("series")}
    return o
