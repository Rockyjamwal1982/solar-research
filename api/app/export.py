"""Writes the whole observatory as files, so that it can be read without a server.
python -m app.export <folder>. Every number comes from the same code the server uses."""
import csv, datetime as dt, gzip, hashlib, io, json, logging, math, os, pathlib, shutil, sys, time
import numpy as np, pandas as pd
from sqlalchemy import text, select, func
for k in ("RATE", "HEAVY"): os.environ.setdefault(f"VSO_{k}_LIMIT_PER_MINUTE", "1000000")
from .config import ENGINE_VERSION, ROOT
from .db import engine, Session
from . import browser as BR, configs as C, frame, history as HI, hypotheses as HY, lab as LB, models as m, reports as RP, stats as S
log = logging.getLogger("export")
SHIP = ["__init__", "astro", "configs", "frame", "history", "lab", "stats", "sources", "browser"]      # the modules that also run in the browser
def clean(v):
    if v is pd.NaT: return None
    if isinstance(v, (np.floating, float)): return float(f"{v:.9g}") if math.isfinite(v) else None
    if isinstance(v, np.integer): return int(v)
    if isinstance(v, np.bool_): return bool(v)
    if isinstance(v, (dt.datetime, dt.date, pd.Timestamp)): return v.isoformat()
    return v
class Out:
    def __init__(s, root): s.root = root; s.files = {}
    def raw(s, name, b): p = s.root / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b); s.files[name] = [len(b), hashlib.sha256(b).hexdigest()[:16]]
    def json(s, name, o): s.raw(name, json.dumps(o, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode())
    def cols(s, name, d):
        """Column layout: a list of names and one array for each, far smaller than repeating the names on every row."""
        s.json(name, dict(n=len(d), columns=list(d.columns), data=[[clean(v) for v in d[c].astype(object)] for c in d.columns]))
def q(sql, **p):
    with engine.connect() as c: return pd.read_sql(text(sql), c, params=p or None)
def website(db, o):
    """One small file for the introduction page on vedicsiddhanta.in: only finished results, nothing new is calculated here."""
    from . import astro as A
    ov, cy, H, mx, ho = (json.loads((o.root / f"get/{n}.json").read_text()) for n in ("overview", "cycles", "hypotheses", "matrix", "live")); now = m.now(); d0 = now.date() - dt.timedelta(days=1); sky = {b: [] for b in [*A.GRAHAS[:7], "Rahu"]}; ay = []
    for i in range(12):      # one position a day with its speed; the page works out the moment in between
        j = A.jd(dt.datetime.combine(d0 + dt.timedelta(days=i), dt.time(), dt.timezone.utc)); ay.append(round(A.ayanamsa(j), 6))
        for b in sky: sky[b].append([round(v, 6) for v in A.lon(j, b)])
    F = db.scalars(select(m.SolarFlareEvent).where(m.SolarFlareEvent.letter.in_(["M", "X"])).order_by(m.SolarFlareEvent.peak_time.desc()).limit(5)); X = m.PlanetaryConfiguration
    C_ = [*db.scalars(select(X).where(X.end >= now - dt.timedelta(days=30), X.end < now).order_by(X.end.desc()).limit(2)), *db.scalars(select(X).where(X.end >= now).order_by(X.start).limit(12))]
    pick = ["sun_mercury_conj", "sun_venus_conj", "mars_saturn_conj", "sun_jupiter_opp", "helio_align_vej", "solar_ingress", "eclipse_window", "equinox"]; sm = {c["config"] + "|" + c["variable"]: [c["cohens_d"], c["status"]] for c in mx["cells"] if c["window"] == "same" and c["config"] in pick}; rs = [h for h in H if h["role"] == "research"]
    o.json("get/website.json", dict(generated_at=now.isoformat(timespec="seconds"), latest=ov["latest"], events=ov["events"][:6], cycles=[{k: c[k] for k in ("cycle", "start", "end", "length_years", "elapsed_years", "smoothed_max", "smoothed_max_date", "flares_x_h", "min_dst")} for c in cy["cycles"]], curves={k: v["smoothed"] for k, v in cy["curves"].items() if int(k) >= 22}, monthly=[[c["start"], [round(y, 1) for _, y in cy["curves"][str(c["cycle"])]["monthly"]]] for c in cy["cycles"]],
        flares=[dict(t=f.peak_time.isoformat(), cls=f.goes_class, region=f.region) for f in F], configurations=[dict(key=c.key, label=c.label, start=c.start.isoformat(), end=c.end.isoformat(), peak=c.peak.isoformat()) for c in C_], sky=dict(first=str(d0), ayanamsa=ay, bodies=sky), matrix=dict(summary=mx["summary"], variables=[v["key"] for v in mx["variables"]], configs=[[c["key"], c["label"]] for c in mx["configs"] if c["key"] in pick], d=sm),
        hypotheses=dict(total=len(rs), control=next((h["verdict"] for h in H if h["role"] != "research"), None), **{v: sum(h["verdict"] == v for h in rs) for v in ("supported", "suggestive", "not_supported", "insufficient")}), live={k: (ho.get(k) or {}).get("data") for k in ("cmes",)} | dict(kp=((ho.get("kp") or {}).get("data") or [])[-56:], eisn=((ho.get("eisn") or {}).get("data") or [])[-2:], fetched_at=(ho.get("cmes") or {}).get("fetched_at"))))
def standard_reports(db, o):
    from .sources import CYCLES
    y = frame.get().index[-1].date(); J = []
    for n, (a, b) in CYCLES.items(): J.append((f"VS-SR-C{n}", f"Solar Cycle {n}: solar and geomagnetic activity", a, (b - dt.timedelta(days=1)) if b else y))
    J += [("VS-SR-ALL", "Solar Cycles 20 to 25: solar, geomagnetic and planetary record", dt.date(1964, 10, 1), y), ("VS-SR-365", "The last twelve months: solar and geomagnetic activity", y - dt.timedelta(days=364), y)]; out = []
    for i, (code, title, a, b) in enumerate(J, 1):
        c = RP.build(db, title, "", a, b)
        for f, fn in (("pdf", RP.to_pdf), ("xlsx", RP.to_xlsx), ("csv", RP.to_csv), ("json", RP.to_json)): o.raw(f"reports/{code}.{f}", fn(c))
        out.append(dict(id=code, code=code, title=title, period=c["meta"]["period"], created_at=c["meta"]["generated_at"], published=True))
    o.json("get/reports.json", out[::-1])
def main(folder):
    t0 = time.time(); root = pathlib.Path(folder); shutil.rmtree(root, ignore_errors=True); root.mkdir(parents=True); o = Out(root); step = lambda s: log.info("%5.0f s  %s", time.time() - t0, s)
    df, T, st = frame.get(), frame.positions(), frame.storms(); P = BR.pack(df, T, st)
    sig = hashlib.sha256(gzip.decompress(P["table"]) + gzip.decompress(P["positions"]) + ENGINE_VERSION.encode()).hexdigest()      # the same data always give the same signature
    BR.setup(P["table"], P["positions"], json.dumps(dict(storms=P["storms"], first=P["first"], signature=sig)))      # from here on, every result is calculated from exactly the files that readers receive
    for n in ("table", "positions"): o.raw(f"calc/{n}.bin", P[n])
    o.json("calc/meta.json", dict(storms=P["storms"], first=P["first"], signature=sig))
    from fastapi.testclient import TestClient; from .main import app, TABLES, whole
    HY.evaluate_all(); step("hypotheses and matrix")
    with TestClient(app) as cl:
        for name, path in dict(meta="meta", health="health", overview="overview", cycles="cycles", matrix="matrix", hypotheses="hypotheses", classical="classical", sources="sources", repository="repository", live="live", flares_stats="flares/stats", flares_cme="flares/cme-association", cmes_stats="cmes/stats").items():
            r = cl.get("/api/" + path); r.raise_for_status(); o.json(f"get/{name}.json", r.json())
    F = q("select id,peak_time,start_time,end_time,goes_class,letter,flux,flux_h,letter_h,region,location,satellite,source_id from solar_flare_events order by peak_time,id")
    o.cols("rows/flares_mx.json", F[F.letter.isin(["M", "X"])]); o.cols("rows/flares.json", F)
    X = q("select id,time,catalogue,speed,width,central_pa,halo,accel,source_location,region,half_angle,earth_directed,remarks from cme_events order by time,id")
    for c in ("CDAW", "DONKI"): o.cols(f"rows/cmes_{c.lower()}.json", X[X.catalogue == c].drop(columns="catalogue"))
    o.cols("rows/storms.json", q('select id,start,"end",peak_time,kp_max,ap_max,g_level,dst_min,ae_max,speed_max,bz_min,cycle from geomagnetic_storms order by start'))
    o.cols("rows/configurations.json", q('select id,key,label,kind,start,"end",peak,orb,separation,detail from planetary_configurations order by peak,id')); o.cols("rows/timeline.json", q("select id,time,type,title,magnitude,detail,source_id from historical_events order by time,id"))
    for s in ("daily", "monthly", "smoothed", "yearly"): o.cols(f"rows/sunspots_{s}.json", q("select date,value,std,n_obs,provisional from sunspot_records where series=:s order by date", s=s))
    for v in [*frame.VARS, "f_c", "f_m", "f_x"]: o.json(f"series/{v}.json", dict(first=str(df.index[0].date()), values=[clean(x) for x in df[v]]))
    step("tables"); W = q('select time,speed,density,bz_gsm bz,by_gsm "by",bt from solar_wind_measurements').set_index("time"); G = q("select time,dst,ae from geomagnetic_hourly").set_index("time"); H = pd.concat([W, G], axis=1).sort_index(); K = q("select time,kp from kp_intervals order by time")
    for y in range(H.index[0].year, H.index[-1].year + 1):
        ix = pd.date_range(f"{y}-01-01", f"{y}-12-31 23:00", freq="h", tz="UTC"); h = H.reindex(ix); k = K[K.time.dt.year == y]; o.json(f"hourly/{y}.json", dict(first=ix[0].isoformat(), **{c: [clean(v) for v in h[c]] for c in h}, kp=[[t.isoformat(), clean(v)] for t, v in zip(k.time, k.kp)]))
    index = {}
    for key, (label, col, model) in TABLES.items():      # full download files, one for each year, opened by the Repository page
        cs = [c.name for c in model.__table__.columns if c.name != "raw"]; d = q(f"select {','.join(chr(34) + c + chr(34) for c in cs)} from {key} order by {col}")
        whole(d, model); y = d[col].map(lambda x: x.year); index[key] = dict(column=col, years=[])
        for n, g in d.groupby(y): o.raw(f"tables/{key}/{n}.csv.gz.bin", gzip.compress(g.to_csv(index=False).encode(), 6, mtime=0)); index[key]["years"].append(int(n))
    o.json("tables/index.json", index); step("hourly data and downloads")
    for k, (lab, c) in C.STANDARD.items():
        o.json(f"standard/{k}.search.json", BR.search(c)); o.json(f"standard/{k}.history.json", HI.compare(c)); E = {}
        for v in frame.MATRIX_VARS:
            for w in S.WINDOWS: E[f"{v}|{w}"] = BR.answer("/lab", json.dumps(dict(method="event", variable=v, config=c, window=w)))["result"]
        o.json(f"standard/{k}.tests.json", E)
    step("tests behind every matrix cell")
    with Session() as db: website(db, o); standard_reports(db, o)
    step("reports")
    for n in SHIP: o.raw(f"py/app/{n}.py.txt", (ROOT / "app" / f"{n}.py").read_bytes())
    o.raw("py/app/config.py.txt", (ROOT / "browser_shim/config.py").read_text().replace("@ENGINE@", ENGINE_VERSION).encode()); o.raw("py/swisseph.py.txt", (ROOT / "browser_shim/swisseph.py").read_bytes())
    last = lambda v: str(df[v].dropna().index[-1].date()); H_ = HY.table(Session()); M_ = json.loads((root / "get/matrix.json").read_text())["summary"]
    man = dict(build=sig[:10] + format(int(time.time()), "x"), generated_at=m.now().isoformat(timespec="seconds"), engine=ENGINE_VERSION, data_signature=sig, commit=os.environ.get("GITHUB_SHA"), python=SHIP, latest={v: last(v) for v in ("ssn", "f107", "flares", "cme", "speed", "kp", "dst")},
        counts={k: x["rows"] for k, x in ((t["key"], t) for t in json.loads((root / "get/repository.json").read_text())["tables"])}, matrix=M_, hypotheses={h["code"]: dict(verdict=h["verdict"], p=(h["result"] or {}).get("p"), p_adjusted=h["p_adjusted"]) for h in H_}, bytes=sum(v[0] for v in o.files.values()), files=len(o.files))
    (root / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1)); step(f"done: {man['files']} files, {man['bytes'] / 1e6:.0f} MB")
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s"); logging.getLogger("httpx").setLevel(logging.WARNING); main(sys.argv[1])
