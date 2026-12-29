"""Runs the server's own test code inside a web browser (Python compiled to WebAssembly). Nothing here is a second version of the method."""
import datetime as dt, gzip, io, json
import numpy as np, pandas as pd
from . import astro as A, configs as C, frame, history as HI, lab as LB, stats as S
from .config import ENGINE_VERSION
LON = [*A.BODIES]; HEL = A.HELIO
def pack(df, T, storms):
    """Server side: writes the tables the browser needs. Angles are whole millionths of a degree."""
    q = lambda a: np.round(np.asarray(a, float) * 1e6).astype("<i4"); P = np.stack([*(q(T["lon"][b]) for b in LON), *(q(T["speed"][b]) for b in LON), *(q(T["hlon"][b]) for b in HEL)])
    D = np.diff(P, axis=1, prepend=0).astype("<i4"); st = storms.sort_values("start").copy()
    for c in ("start", "peak_time"): st[c] = st[c].map(lambda x: x.isoformat())
    return dict(table=gzip.compress(df.to_csv().encode(), 9, mtime=0), positions=gzip.compress(D.tobytes(), 9, mtime=0), storms=st.to_dict("records"), first=str(T["dates"][0]))
def setup(table, positions, meta):
    m = json.loads(meta); df = pd.read_csv(io.BytesIO(gzip.decompress(bytes(table))), index_col=0, parse_dates=[0], float_precision="round_trip"); df.index = pd.DatetimeIndex(df.index).as_unit("us"); df = df.astype(float).asfreq("D"); df.index.name = "date"
    P = np.cumsum(np.frombuffer(gzip.decompress(bytes(positions)), "<i4").reshape(len(LON) * 2 + len(HEL), -1), axis=1, dtype="i8") / 1e6; n = P.shape[1]; d0 = dt.date.fromisoformat(m["first"])
    lon = {b: P[i] for i, b in enumerate(LON)}; lon["Ketu"] = (lon["Rahu"] + 180) % 360
    T = dict(dates=[d0 + dt.timedelta(days=i) for i in range(n)], lon=lon, speed={b: P[len(LON) + i] for i, b in enumerate(LON)}, hlon={b: P[2 * len(LON) + i] for i, b in enumerate(HEL)})
    st = pd.DataFrame(m["storms"]); st["start"], st["peak_time"] = pd.to_datetime(st.start, utc=True), pd.to_datetime(st.peak_time, utc=True); frame.load(df, T, st, m["signature"])
    return n
DEF = dict(variable2=None, config=None, body=None, window="same", control="cycle_phase", family="ols", max_lag=60, threshold=4, start=None, end=None)
def answer(path, body):
    """The same three calculations the server offers."""
    b = json.loads(body)
    if path == "/lab":
        p = {**DEF, **{k: v for k, v in b.items() if k != "save"}}; p["config"] = C.validate(p["config"]) if p["config"] else None; r = LB.run(p)
        return dict(params=p, result=r, engine=ENGINE_VERSION, data_signature=frame.signature(), caution="A statistical association is not evidence of cause.")
    c = C.validate(b["config"])
    if path == "/configurations/search": return search(c)
    if path == "/history/compare": return HI.compare(c, int(b.get("pad_days", 0)))
    raise ValueError("Unknown calculation")
def search(c, start=dt.date(1964, 1, 1), end=dt.date(2032, 12, 31)):
    a, z = max(start, dt.date(1964, 1, 1)), min(end, dt.date(2032, 12, 31)); e = [x for x in frame.cached_episodes(c) if x["end"].date() >= a and x["start"].date() <= z]
    return dict(config=c, label=C.label(c), total=len(e), episodes=[dict(start=x["start"].isoformat(), peak=x["peak"].isoformat(), end=x["end"].isoformat(), days=round((x["end"] - x["start"]).total_seconds() / 86400, 2), separation=S.r(x["separation"]), detail=x["detail"]) for x in e[:2000]])
def reply(path, body):
    try: return json.dumps(dict(ok=answer(path, body)), allow_nan=False)
    except ValueError as e: return json.dumps(dict(error=str(e)))
