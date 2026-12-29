"""Import of every observational archive. Missing stays missing: sentinel values become NULL and are never filled with zero."""
import datetime as dt, gzip, hashlib, json, logging, re, shutil, sys
from pathlib import Path
import numpy as np, pandas as pd
from sqlalchemy import text, select, func, delete, Integer
from sqlalchemy.dialects.postgresql import insert
from .config import settings, ENGINE_VERSION
from .db import Session, engine
from . import models as m, astro, configs
from .sources import SOURCES, CYCLES, cycle_of, phase_of
log = logging.getLogger("ingest"); UTC = dt.timezone.utc
RAW = lambda: Path(settings.data_dir) / "raw"
FLARE_JOIN = dt.date(2017, 6, 29)      # NCEI reports end on 28 June 2017
GOES16_XRS = dt.datetime(2019, 12, 9, tzinfo=UTC)  # SWPC operational X-ray source moved to GOES-16
SCALE = 0.7                             # legacy operational factor (GOES 1-15 scale) in the 0.1-0.8 nm channel
START = dt.date(1964, 1, 1)
LET = {"A": 1e-8, "B": 1e-7, "C": 1e-6, "M": 1e-5, "X": 1e-4}
def letter_of(f): return next((k for k in "XMCB" if f >= LET[k] * (1 - 1e-9)), "A")
def archive(db, path: Path, source, url=""):
    """Keep an unchanged copy under its checksum and record it."""
    b = path.read_bytes(); h = hashlib.sha256(b).hexdigest(); d = Path(settings.data_dir) / "archive" / h[:2]; d.mkdir(parents=True, exist_ok=True); t = d / f"{h}_{path.name}"
    if not t.exists(): shutil.copy2(path, t)
    db.execute(insert(m.RawFile).values(source_id=source, url=url, filename=path.name, sha256=h, bytes=len(b), retrieved_at=dt.datetime.fromtimestamp(path.stat().st_mtime, UTC)).on_conflict_do_nothing())
class run:
    def __init__(s, job, source=None): s.job, s.source = job, source
    def __enter__(s):
        s.db = Session(); s.r = m.IngestionRun(job=s.job, source_id=s.source, engine_version=ENGINE_VERSION); s.db.add(s.r); s.db.commit(); return s
    def __exit__(s, et, ev, tb):
        if et: s.db.rollback()
        s.r = s.db.merge(s.r); s.r.status = "failed" if et else "ok"; s.r.message = f"{et.__name__}: {ev}"[:1000] if et else s.r.message; s.r.finished_at = m.now(); s.db.commit(); s.db.close()
        log.info("%s %s %s", s.job, s.r.status, s.r.rows); return False
def clean(v):
    if v is None or v is pd.NaT: return None
    if isinstance(v, (float, np.floating)): return None if not np.isfinite(v) else float(v)
    if isinstance(v, np.integer): return int(v)
    if isinstance(v, np.bool_): return bool(v)
    return v
def replace_table(db, model, df):
    """Swap the full content of a processed table inside one transaction, with COPY for speed."""
    t = model.__tablename__; cols = list(df.columns); isint = [isinstance(model.__table__.c[c].type, Integer) for c in cols]; db.execute(text(f'DELETE FROM {t}')); raw = db.connection().connection.driver_connection
    with raw.cursor() as c, c.copy(f"COPY {t} ({','.join(chr(34) + c + chr(34) for c in cols)}) FROM STDIN") as cp:
        for r in df.itertuples(index=False, name=None): cp.write_row([json.dumps(v) if isinstance(v, (dict, list)) else (int(x) if (x := clean(v)) is not None and k else x) for v, k in zip(r, isint)])
    return len(df)
# ---------- parsers (pure functions, unit tested) ----------
def parse_silso(text_, series):
    out = []
    for ln in text_.splitlines():
        p = [x.strip() for x in ln.split(";")]
        if len(p) < 4: continue
        if series == "daily": d = dt.date(int(p[0]), int(p[1]), int(p[2])); v, s, n, f = p[4:8]
        elif series in ("monthly", "smoothed"): d = dt.date(int(p[0]), int(p[1]), 1); v, s, n, f = p[3:7]
        else: d = dt.date(int(float(p[0])), 1, 1); v, s, n, f = p[1:5]
        v, s, n = float(v), float(s), int(float(n)); out.append((series, d, None if v < 0 else v, None if s < 0 else s, n if n > 0 else None, f.strip() == "0", "silso"))
    return out
def parse_gfz(text_):
    kp, day = [], []
    for ln in text_.splitlines():
        if ln.startswith("#") or not ln.strip(): continue
        p = ln.split(); d = dt.date(int(p[0]), int(p[1]), int(p[2])); K = [float(x) for x in p[7:15]]; a = [int(float(x)) for x in p[15:23]]; flag = int(p[27])
        for i in range(8): kp.append((dt.datetime(d.year, d.month, d.day, 3 * i, tzinfo=UTC), K[i] if K[i] >= 0 else None, a[i] if a[i] >= 0 else None, flag == 2))
        f = lambda x: float(x) if float(x) > 0 else None
        day.append((d, float(p[23]) if float(p[23]) >= 0 else None, f(p[25]), f(p[26])))
    return kp, day
def parse_ncei_flare(ln):
    """Fixed-width GOES XRS report. 'M 14' is M1.4; reports before mid-1980 give whole numbers, so 'M 1' is M1."""
    if len(ln) < 63 or ln[:2] != "31": return None
    ln = ln.rstrip("\n").ljust(80); ymd = ln[5:11]; let = ln[59].strip()
    if let not in LET or not ln[60:63].strip().isdigit(): return None
    y = int(ymd[:2]); y += 1900 if y >= 70 else 2000
    try: d = dt.datetime(y, int(ymd[2:4]), int(ymd[4:6]), tzinfo=UTC)
    except ValueError: return None
    def hm(s, ref=None):
        s = s.strip()
        if len(s) != 4 or not s.isdigit() or int(s[2:]) > 59 or int(s[:2]) > 24: return None
        t = d + dt.timedelta(hours=int(s[:2]), minutes=int(s[2:]))
        return t + dt.timedelta(days=1) if ref and t < ref else t
    st = hm(ln[13:17]); pk = hm(ln[23:27], st) or st; en = hm(ln[18:22], st)
    if pk is None: return None
    v = int(ln[60:63]); n = float(v) if v < 10 else v / 10; loc = ln[28:34].strip()
    rg = re.search(r"\s(\d{3,5})\s", ln[72:88].ljust(16) + " "); region = int(rg[1]) if rg else None
    if n == 0: n = 1.0   # early reports give only the letter; the lower bound of the class is stored and the raw line kept
    return dict(peak_time=pk, start_time=st, end_time=en, goes_class=f"{let}{n:.1f}", letter=let, flux=LET[let] * n, region=region, location=loc if re.fullmatch(r"[NS]\d\d[EW]\d\d", loc) else None, satellite=ln[67:71].strip() or None, source_id="ncei_xrs", raw=ln.rstrip())
def parse_hek(r):
    c = (r.get("fl_goescls") or "").strip(); mm = re.fullmatch(r"([ABCMX])(\d+(?:\.\d+)?)", c)
    if not mm or not r.get("event_peaktime"): return None
    t = lambda k: dt.datetime.fromisoformat(r[k]).replace(tzinfo=UTC) if r.get(k) else None
    x, y = r.get("hgs_x") or 0, r.get("hgs_y") or 0; reg = r.get("ar_noaanum") or None
    return dict(peak_time=t("event_peaktime"), start_time=t("event_starttime"), end_time=t("event_endtime"), goes_class=f"{mm[1]}{float(mm[2]):.1f}", letter=mm[1], flux=LET[mm[1]] * float(mm[2]), region=reg,
        location=None if not (x or y) else f"{'N' if y >= 0 else 'S'}{abs(round(y)):02d}{'W' if x >= 0 else 'E'}{abs(round(x)):02d}", satellite=None, source_id="hek_swpc", raw=json.dumps(r, sort_keys=True))
def latest_revisions(recs):
    """HEK keeps superseded entries. The same peak minute, or the same start and class, is one flare: the newest archive entry wins."""
    rev = lambda r: (re.search(r"FL_SWPC_(\d{8}_\d{6})", r.get("kb_archivid") or "") or [0, ""])[1]; out = []; by = {}; peaks = set()
    for r in sorted(recs, key=rev, reverse=True):
        k = by.setdefault(r.get("event_starttime"), [])
        if r["event_peaktime"] in peaks or any(q["fl_goescls"] == r["fl_goescls"] for q in k): continue
        if r["event_peaktime"]: peaks.add(r["event_peaktime"])
        k.append(r); out.append(r)
    return out
def harmonise(rows):
    """Bring GOES-16+ flares to the older operational scale so counts can be compared across cycles."""
    for r in rows: r["flux_h"] = r["flux"] * (SCALE if r["peak_time"] >= GOES16_XRS else 1.0); r["letter_h"] = letter_of(r["flux_h"])
    return rows
def parse_cdaw(ln):
    if not re.match(r"\d{4}/\d\d/\d\d", ln): return None
    p = ln.split(None, 11); num = lambda s: float(re.sub(r"[*]", "", s)) if re.fullmatch(r"-?\d+(\.\d+)?([eE][+-]?\d+)?\*?", s) else None
    w = num(p[3]); halo = p[2] == "Halo"
    return dict(time=dt.datetime.strptime(p[0] + p[1], "%Y/%m/%d%H:%M:%S").replace(tzinfo=UTC), catalogue="CDAW", speed=num(p[4]), width=w, central_pa=p[2], halo=halo, accel=num(p[8]), mass_g=num(p[9]) if len(p) > 9 else None, energy_erg=num(p[10]) if len(p) > 10 else None,
        source_location=None, region=None, longitude=None, half_angle=None, earth_directed=None, linked=None, remarks=(p[11].split(None, 1)[1].strip() if len(p) > 11 and len(p[11].split(None, 1)) > 1 else None), source_id="cdaw", raw=ln.rstrip())
def parse_donki(r):
    if not r.get("startTime"): return None
    an = [a for a in (r.get("cmeAnalyses") or [])]; a = next((x for x in an if x.get("isMostAccurate")), an[0] if an else {})
    earth = None
    if a.get("enlilList"): earth = any(e.get("estimatedShockArrivalTime") for e in a["enlilList"])
    ha = a.get("halfAngle"); slim = {k: r.get(k) for k in ("activityID", "startTime", "sourceLocation", "activeRegionNum", "note", "link", "linkedEvents")}; slim["analysis"] = {k: a.get(k) for k in ("latitude", "longitude", "halfAngle", "speed", "type", "time21_5", "link")}
    return dict(time=dt.datetime.fromisoformat(r["startTime"].replace("Z", "+00:00")), catalogue="DONKI", speed=a.get("speed"), width=2 * ha if ha is not None else None, central_pa=None, halo=False, accel=None, mass_g=None, energy_erg=None, source_location=(r.get("sourceLocation") or "")[:12] or None, region=r.get("activeRegionNum") or None,
        longitude=a.get("longitude"), half_angle=ha, earth_directed=earth, linked=[x["activityID"] for x in r.get("linkedEvents") or []] or None, remarks=r.get("note"), source_id="donki", raw=json.dumps(slim))
OMNI = {"bt": (9, 999.9), "bx": (13, 999.9), "by_gsm": (16, 999.9), "bz_gsm": (17, 999.9), "temperature": (23, 9999999.), "density": (24, 999.9), "speed": (25, 9999.), "pressure": (29, 99.99), "dst": (41, 99999), "ae": (42, 9999)}
def parse_omni(path):
    d = pd.read_csv(path, sep=r"\s+", header=None); t = pd.to_datetime(d[0].astype(str) + d[1].astype(str).str.zfill(3), format="%Y%j", utc=True) + pd.to_timedelta(d[2], unit="h")
    o = pd.DataFrame({"time": t})
    for k, (c, fill) in OMNI.items(): x = d[c - 1].astype(float); o[k] = x.where((x - fill).abs() > 1e-6)
    return o
def g_level(kp):
    """NOAA scale from Kp in thirds: 5- to 5+ is G1, 6 is G2, 7 is G3, 8- to 9- is G4, 9o is G5."""
    if kp is None or not np.isfinite(kp): return None
    return 5 if kp >= 8.99 else 4 if kp >= 7.6 else 3 if kp >= 6.6 else 2 if kp >= 5.6 else 1 if kp >= 4.6 else 0
def find_storms(kp: pd.DataFrame, gap_h=24):
    """Storm = run of 3-hour intervals with Kp of 5- or more; runs less than 24 h apart are one storm."""
    s = kp[kp.kp >= 4.6].sort_values("time"); out = []
    if s.empty: return []
    g = (s.time.diff() > pd.Timedelta(hours=gap_h + 3)).cumsum()
    for _, x in s.groupby(g): i = x.kp.idxmax(); out.append(dict(start=x.time.iloc[0], end=x.time.iloc[-1] + pd.Timedelta(hours=3), peak_time=x.loc[i, "time"], kp_max=float(x.kp.max()), ap_max=int(x.ap.max()), g_level=g_level(x.kp.max())))
    return out
# ---------- jobs ----------
def seed_sources():
    with run("sources") as r:
        for s in SOURCES: r.db.execute(insert(m.DataSource).values(**s).on_conflict_do_update(index_elements=["id"], set_=s))
        r.r.rows = len(SOURCES)
def job_sunspots():
    with run("sunspots", "silso") as r:
        rows = []
        for s, f in (("daily", "silso_daily.csv"), ("monthly", "silso_monthly.csv"), ("smoothed", "silso_smoothed.csv"), ("yearly", "silso_yearly.csv")):
            p = RAW() / f; archive(r.db, p, "silso", "https://www.sidc.be/SILSO/datafiles"); rows += parse_silso(p.read_text(), s)
        r.r.rows = replace_table(r.db, m.SunspotRecord, pd.DataFrame(rows, columns=["series", "date", "value", "std", "n_obs", "provisional", "source_id"]))
def job_flares():
    with run("flares", "ncei_xrs") as r:
        rows = []; bad = 0
        for p in sorted(RAW().glob("flare_*.txt")):
            archive(r.db, p, "ncei_xrs", "https://www.ngdc.noaa.gov/stp/space-weather/solar-data/solar-features/solar-flares/x-rays/goes/xrs/")
            for ln in p.read_text(errors="replace").splitlines():
                x = parse_ncei_flare(ln)
                if x and x["peak_time"].date() < FLARE_JOIN: rows.append(x)
                elif ln.strip() and not x: bad += 1
        p = RAW() / "hek_swpc_flares.json.gz"; archive(r.db, p, "hek_swpc", "https://www.lmsal.com/hek/her")
        hk = json.loads(gzip.open(p, "rt").read()); hl = latest_revisions(hk); rows += [x for x in map(parse_hek, hl) if x and x["peak_time"].date() >= FLARE_JOIN]
        seen = {}; 
        for x in harmonise(rows): seen[(x["peak_time"], x["goes_class"])] = x   # the archives repeat some lines
        df = pd.DataFrame(sorted(seen.values(), key=lambda x: x["peak_time"])); df["region"] = df["region"].astype(object).where(df["region"].notna(), None)
        r.r.rows = replace_table(r.db, m.SolarFlareEvent, df); r.r.message = f"{bad} source lines without a usable class or time were left out; {len(rows) - len(seen)} repeats and {len(hk) - len(hl)} superseded entries removed"
def job_cmes():
    with run("cmes", "cdaw") as r:
        p = RAW() / "cdaw_cme.txt"; archive(r.db, p, "cdaw", "https://cdaw.gsfc.nasa.gov/CME_list/"); rows = [x for x in map(parse_cdaw, p.read_text(errors="replace").splitlines()) if x]
        p = RAW() / "donki_cme.json.gz"; archive(r.db, p, "donki", "https://ccmc.gsfc.nasa.gov/DONKI/"); rows += [x for x in map(parse_donki, json.loads(gzip.open(p, "rt").read())) if x]
        r.r.rows = replace_table(r.db, m.CMEEvent, pd.DataFrame(rows).astype(object).where(lambda d: d.notna(), None))
def job_geomag():
    with run("kp", "gfz") as r:
        p = RAW() / "gfz_kp.txt"; archive(r.db, p, "gfz", "https://kp.gfz.de/en/data"); kp, _ = parse_gfz(p.read_text()); r.r.rows = replace_table(r.db, m.KpInterval, pd.DataFrame(kp, columns=["time", "kp", "ap", "definitive"]))
def job_solar_wind():
    with run("solar_wind", "omni") as r:
        parts = []
        for p in sorted(RAW().glob("omni2_*.dat")): archive(r.db, p, "omni", "https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni/"); parts.append(parse_omni(p))
        o = pd.concat(parts, ignore_index=True); W = ["speed", "density", "temperature", "pressure", "bt", "bx", "by_gsm", "bz_gsm"]
        w = o[o[W].notna().any(axis=1)][["time", *W]]; g = o[o[["dst", "ae"]].notna().any(axis=1)][["time", "dst", "ae"]]
        r.r.rows = replace_table(r.db, m.SolarWindMeasurement, w) + replace_table(r.db, m.GeomagneticHourly, g)
def job_daily():
    """Build the processed daily tables, the storm list and coverage-aware event counts."""
    with run("daily") as r:
        e = r.db.connection(); q = lambda sql, **k: pd.read_sql(text(sql), e, params=k)
        sn = q("select date,value,provisional from sunspot_records where series='daily'"); sm = q("select date,value from sunspot_records where series='smoothed'").dropna()
        last = max(sn.date.max(), q("select max(time) t from kp_intervals").t[0].date()); D = pd.DataFrame({"date": pd.date_range(START, last, freq="D").date}).set_index("date")
        D["ssn"] = sn.set_index("date").value; D["provisional"] = sn.set_index("date").provisional; D["provisional"] = D.provisional.astype(object).where(D.provisional.notna(), True).astype(bool)
        mid = pd.Series(sm.value.values, index=pd.to_datetime(sm.date) + pd.Timedelta(days=14)); D["ssn_smoothed"] = np.interp(pd.to_datetime(D.index).astype("int64"), mid.index.astype("int64"), mid.values, right=np.nan)
        _, gd = parse_gfz((RAW() / "gfz_kp.txt").read_text()); gd = pd.DataFrame(gd, columns=["date", "ap", "o", "a"]).set_index("date"); D["f107_obs"], D["f107_adj"] = gd.o, gd.a
        fl = q("select peak_time,letter,letter_h from solar_flare_events"); fl["date"] = fl.peak_time.dt.date; cov = (D.index >= fl.date.min()) & (D.index <= fl.date.max())
        for col, let, src in (("flares_c", "C", "letter"), ("flares_m", "M", "letter"), ("flares_x", "X", "letter"), ("flares_m_h", "M", "letter_h"), ("flares_x_h", "X", "letter_h")):
            D[col] = fl[fl[src] == let].groupby("date").size().reindex(D.index).fillna(0).where(cov)
        cm = q("select time,speed from cme_events where catalogue='CDAW'"); cm["date"] = cm.time.dt.date; days = sorted(cm.date.unique()); ok = (D.index >= days[0]) & (D.index <= days[-1]); ok = pd.Series(ok, index=D.index); gaps = []
        for a, b in zip(days, days[1:]):      # LASCO outages: a catalogue silence over 14 days is missing data, not "no CMEs"
            if (b - a).days > 14: ok[(ok.index > a) & (ok.index < b)] = False; gaps.append(f"{a}..{b}")
        D["cme_count"] = cm.groupby("date").size().reindex(D.index).fillna(0).where(ok); D["cme_fast"] = cm[cm.speed >= 1000].groupby("date").size().reindex(D.index).fillna(0).where(ok)
        D["cycle"] = [cycle_of(d) for d in D.index]; D["cycle_phase"] = [phase_of(d) for d in D.index]
        ints = ["flares_c", "flares_m", "flares_x", "flares_m_h", "flares_x_h", "cme_count", "cme_fast", "cycle"]; O = D.reset_index()
        for c in ints: O[c] = [None if pd.isna(v) else int(v) for v in O[c]]
        n = replace_table(r.db, m.SolarObservation, O)
        kp = q("select time,kp,ap from kp_intervals where time>=:s", s=dt.datetime(1964, 1, 1, tzinfo=UTC)); kp["date"] = kp.time.dt.date; k = kp.groupby("date").agg(kp_mean=("kp", "mean"), kp_max=("kp", "max"), n=("kp", "count")); k.loc[k.n < 8, ["kp_mean", "kp_max"]] = np.nan
        G = pd.DataFrame(index=D.index); G["kp_mean"], G["kp_max"], G["ap"] = k.kp_mean, k.kp_max, gd.ap
        h = q("select time,dst,ae from geomagnetic_hourly where time>=:s", s=dt.datetime(1964, 1, 1, tzinfo=UTC)); h["date"] = h.time.dt.date; a = h.groupby("date").agg(dst_mean=("dst", "mean"), dst_min=("dst", "min"), nd=("dst", "count"), ae_mean=("ae", "mean"), ae_max=("ae", "max"), na=("ae", "count"))
        a.loc[a.nd < 18, ["dst_mean", "dst_min"]] = np.nan; a.loc[a.na < 18, ["ae_mean", "ae_max"]] = np.nan; G = G.join(a[["dst_mean", "dst_min", "ae_mean", "ae_max"]])
        w = q("select time,speed,density,bz_gsm,by_gsm,bt from solar_wind_measurements where time>=:s", s=dt.datetime(1964, 1, 1, tzinfo=UTC)); w["date"] = w.time.dt.date
        s = w.groupby("date").agg(sw_speed=("speed", "mean"), sw_density=("density", "mean"), bz_mean=("bz_gsm", "mean"), bz_min=("bz_gsm", "min"), by_mean=("by_gsm", "mean"), bt_mean=("bt", "mean"), sw_hours=("speed", "count"), nb=("bz_gsm", "count"))
        s.loc[s.sw_hours < 8, ["sw_speed", "sw_density"]] = np.nan; s.loc[s.nb < 8, ["bz_mean", "bz_min", "by_mean", "bt_mean"]] = np.nan; G = G.join(s.drop(columns="nb")); G["sw_hours"] = G.sw_hours.fillna(0).astype(int)
        G = G.reset_index(); G["g_level"] = pd.Series([g_level(v) for v in G.kp_max], dtype=object); n += replace_table(r.db, m.GeomagneticIndex, G)
        st = find_storms(kp); hi = h.set_index("time").sort_index(); wi = w.set_index("time").sort_index()
        for x in st:
            z = hi.loc[x["start"]:x["end"] + pd.Timedelta(hours=12)]; y = wi.loc[x["start"] - pd.Timedelta(hours=6):x["end"]]
            x.update(dst_min=clean(z.dst.min()), ae_max=clean(z.ae.max()), speed_max=clean(y.speed.max()), bz_min=clean(y.bz_gsm.min()), cycle=cycle_of(x["start"].date()))
        n += replace_table(r.db, m.GeomagneticStorm, pd.DataFrame(st)); r.r.rows = n; r.r.message = "CME catalogue gaps set to missing: " + (", ".join(gaps) or "none")
def job_planets(start=dt.date(1964, 1, 1), end=dt.date(2032, 12, 31)):
    with run("planets", "swisseph") as r:
        cols = ["date", "body", "lon", "lat", "dist", "speed", "ra", "dec", "helio_lon", "helio_lat", "helio_dist", "ayanamsa"]; r.r.rows = replace_table(r.db, m.PlanetaryPosition, pd.DataFrame(astro.daily_table(start, end), columns=cols))
def position_table(conn):
    p = pd.read_sql(text("select date,body,lon,speed,helio_lon from planetary_positions order by date"), conn); L = p.pivot(index="date", columns="body", values="lon"); S = p.pivot(index="date", columns="body", values="speed"); H = p.pivot(index="date", columns="body", values="helio_lon")
    lo = {b: L[b].values for b in L if b != "Earth"}; lo["Ketu"] = (lo["Rahu"] + 180) % 360
    return dict(dates=list(L.index), lon=lo, speed={b: S[b].values for b in S}, hlon={b: H[b].values for b in H if H[b].notna().all()})
def job_configs():
    with run("configurations", "swisseph") as r:
        T = position_table(r.db.connection()); rows = []
        for k, (lab, c) in configs.STANDARD.items():
            for e in configs.episodes(c, T["dates"][0], T["dates"][-1], T): rows.append(dict(key=k, label=lab, kind=c["kind"], start=e["start"], end=e["end"], peak=e["peak"], orb=c["orb"], separation=e["separation"], detail=e["detail"]))
        r.r.rows = replace_table(r.db, m.PlanetaryConfiguration, pd.DataFrame(rows))
def job_timeline():
    with run("timeline") as r:
        db = r.db; db.execute(delete(m.HistoricalEvent)); add = lambda **k: rows.append(k); rows = []
        for f in db.scalars(select(m.SolarFlareEvent).where(m.SolarFlareEvent.letter.in_(["X", "M"]), m.SolarFlareEvent.flux >= 5e-5)): add(time=f.peak_time, type="solar_flare", title=f"{f.goes_class} solar flare" + (f", region {f.region}" if f.region else ""), magnitude=f.flux, detail=dict(goes_class=f.goes_class), source_id=f.source_id)
        for c in db.scalars(select(m.CMEEvent).where(m.CMEEvent.catalogue == "CDAW", m.CMEEvent.speed >= 1500)): add(time=c.time, type="cme", title=f"{'Halo ' if c.halo else ''}CME, {c.speed:.0f} km/s", magnitude=c.speed, detail=dict(width=c.width), source_id="cdaw")
        for s in db.scalars(select(m.GeomagneticStorm).where(m.GeomagneticStorm.g_level >= 3)): add(time=s.peak_time, type="geomagnetic_storm", title=f"G{s.g_level} geomagnetic storm" + (f", Dst {s.dst_min:.0f} nT" if s.dst_min is not None else ""), magnitude=s.kp_max, detail=dict(kp=s.kp_max, dst=s.dst_min), source_id="gfz")
        sm = [(x.date, x.value) for x in db.scalars(select(m.SunspotRecord).where(m.SunspotRecord.series == "smoothed", m.SunspotRecord.value.is_not(None), m.SunspotRecord.date >= dt.date(1964, 1, 1)).order_by(m.SunspotRecord.date))]
        for n, (a, b) in CYCLES.items():
            z = [x for x in sm if x[0] >= a and (b is None or x[0] < b)]
            if z: d, v = max(z, key=lambda x: x[1]); add(time=dt.datetime(d.year, d.month, 15, tzinfo=UTC), type="sunspot_peak", title=f"Cycle {n} maximum{' (so far)' if b is None else ''}, smoothed sunspot number {v:.1f}", magnitude=v, detail=dict(cycle=n), source_id="silso")
        T = position_table(db.connection()); P = lambda c: configs.episodes(configs.validate(c), T["dates"][0], T["dates"][-1], T)
        prs = [("Sun", "Mercury"), ("Sun", "Venus"), ("Sun", "Mars"), ("Mars", "Jupiter"), ("Mars", "Saturn"), ("Jupiter", "Saturn"), ("Venus", "Mars")]
        for a, b in prs:
            for e in P(dict(kind="aspect", bodies=[a, b], aspect="conjunction", orb=1)):
                add(time=e["peak"], type="conjunction", title=f"{a}–{b} conjunction", magnitude=e["separation"], detail=dict(bodies=[a, b]), source_id="swisseph")
        for b in ("Sun", "Mars", "Jupiter", "Saturn", "Rahu"):
            for e in P(dict(kind="ingress", bodies=[b], orb=1)): add(time=e["peak"], type="ingress", title=f"{b} enters {e['detail']['rashi']}", magnitude=None, detail=e["detail"], source_id="swisseph")
        for b in ("Mercury", "Venus", "Mars", "Jupiter", "Saturn"):
            for e in P(dict(kind="station", bodies=[b], orb=1)): add(time=e["peak"], type="station", title=f"{b} turns {e['detail']['type']}", magnitude=None, detail=e["detail"], source_id="swisseph")
        for e in P(dict(kind="eclipse", bodies=["Sun", "Moon"], orb=1)): add(time=e["peak"], type="eclipse", title=f"{e['detail']['type']} {e['detail']['body']} eclipse", magnitude=None, detail=e["detail"], source_id="swisseph")
        db.execute(insert(m.HistoricalEvent), rows); r.r.rows = len(rows)
JOBS = dict(sources=seed_sources, sunspots=job_sunspots, flares=job_flares, cmes=job_cmes, geomag=job_geomag, solar_wind=job_solar_wind, daily=job_daily, planets=job_planets, configs=job_configs, timeline=job_timeline)
def run_all(names=None):
    for n in names or JOBS: JOBS[n]()
