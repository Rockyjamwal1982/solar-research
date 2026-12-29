import datetime as dt, logging, math, re
from typing import Literal
import jwt, numpy as np, pandas as pd
from fastapi import FastAPI, Depends, HTTPException, Request, Response, Query, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, func, text, desc
from sqlalchemy.exc import IntegrityError
from .config import settings, PROJECT, ENGINE_VERSION
from .db import get_db, engine, Session
from . import models as m, astro as A, configs as C, frame, stats as S, history as HI, hypotheses as HY, reports as RP, lab as LB, browser as BR
from .security import (COOKIE, RANK, PERMS, audit, can, check_password, client_ip, current_user, heavy, limiter, login, need, ph, reader, sha, start_session)
app = FastAPI(title="VedicSiddhanta Solar Cycle & Geomagnetic Research API", version=ENGINE_VERSION, docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None, description="Project VS-PR-2026-002. Reading is open unless VSO_PUBLIC_READ=false. Every change needs a signed-in user and the header X-VSO: 1.")
app.add_middleware(GZipMiddleware, minimum_size=1500)
app.add_middleware(CORSMiddleware, allow_origins=[x.strip() for x in settings.allowed_origins.split(",") if x.strip()], allow_credentials=True, allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Content-Type", "X-VSO"])
UTC = dt.timezone.utc; log = logging.getLogger("api"); COUNT = {"requests": 0, "errors": 0}
@app.middleware("http")
async def guard(req: Request, nxt):
    COUNT["requests"] += 1
    if req.url.path not in ("/api/health", "/metrics") and not limiter.hit("a:" + client_ip(req), settings.rate_limit_per_minute): return JSONResponse({"detail": "Too many requests. Please slow down."}, 429, {"Retry-After": "30"})
    if req.method not in ("GET", "HEAD", "OPTIONS") and req.headers.get("x-vso") != "1": return JSONResponse({"detail": "Missing X-VSO header."}, 403)   # blocks cross-site form posts
    r = await nxt(req); COUNT["errors"] += r.status_code >= 500
    r.headers.update({"X-Content-Type-Options": "nosniff", "Referrer-Policy": "strict-origin-when-cross-origin", "X-Frame-Options": "DENY"}); return r
@app.exception_handler(ValueError)
async def bad(req, e): return JSONResponse({"detail": str(e)}, 422)
def ser(o, drop=()): return {c.name: (v.isoformat() if isinstance(v := getattr(o, c.name), (dt.date, dt.datetime)) else v) for c in o.__table__.columns if c.name not in drop}
def nn(v): return None if v is None or (isinstance(v, float) and not math.isfinite(v)) else v
def when(t: str | None):
    if not t: return dt.datetime.now(UTC)
    try: x = dt.datetime.fromisoformat(t.replace("Z", "+00:00"))
    except ValueError: raise HTTPException(422, "Time must look like 2026-12-29T18:00:00Z")
    x = x if x.tzinfo else x.replace(tzinfo=UTC)
    if not 1800 <= x.year <= 2399: raise HTTPException(422, "The ephemeris covers the years 1800 to 2399")
    return x
def rng(start: dt.date | None, end: dt.date | None, days=365):
    end = end or dt.datetime.now(UTC).date(); start = start or end - dt.timedelta(days=days)
    if start > end: raise HTTPException(422, "The start date is after the end date")
    return start, end
def page(db, q, model, order, limit, offset): return dict(total=db.scalar(select(func.count()).select_from(q.subquery())), items=[ser(x) for x in db.scalars(q.order_by(*order).limit(limit).offset(offset))])
R = [Depends(reader)]
# ---- system ----
@app.get("/api/health", tags=["system"])
def health(db=Depends(get_db)):
    try: r = db.execute(text("select job,max(finished_at) from ingestion_runs where status='ok' group by job")).all()
    except Exception: raise HTTPException(503, "Database is not reachable")
    f = db.execute(text("select job,message,started_at from ingestion_runs where status='failed' and started_at>now()-interval '3 days' and not exists(select 1 from ingestion_runs b where b.job=ingestion_runs.job and b.status='ok' and b.id>ingestion_runs.id)")).all()
    return dict(status="ok" if not f else "degraded", version=ENGINE_VERSION, project=PROJECT, last_import={j: t.isoformat() for j, t in r}, failing=[dict(job=x.job, at=x.started_at.isoformat()) for x in f])
@app.get("/metrics", include_in_schema=False)
def metrics(req: Request, db=Depends(get_db)):
    if not settings.metrics_token or req.headers.get("authorization") != f"Bearer {settings.metrics_token}": raise HTTPException(404)
    L = [f"vso_requests_total {COUNT['requests']}", f"vso_errors_total {COUNT['errors']}"]
    for j, a in db.execute(text("select job,extract(epoch from now()-max(finished_at)) from ingestion_runs where status='ok' group by job")): L.append(f'vso_import_age_seconds{{job="{j}"}} {a:.0f}')
    for f, ok in db.execute(text("select feed,ok from live_snapshots")): L.append(f'vso_live_feed_ok{{feed="{f}"}} {int(ok)}')
    return PlainTextResponse("\n".join(L) + "\n")
@app.get("/api/meta", tags=["system"], dependencies=R)
def meta(): return dict(project=PROJECT, engine=ENGINE_VERSION, variables=[dict(key=k, label=v[0], unit=v[1], type=v[2], sources=v[3]) for k, v in frame.VARS.items()], windows=[dict(key=k, label=S.WLABEL[k]) for k in S.WINDOWS], configurations=[dict(key=k, label=l, config=c) for k, (l, c) in C.STANDARD.items()], bodies=list(A.BODIES) + ["Ketu"], helio_bodies=A.HELIO, aspects=A.ASPECTS, permissions=PERMS, roles=RANK)
# ---- sign-in ----
class LoginIn(BaseModel): email: str = Field(max_length=200); password: str = Field(max_length=200)
class PasswordIn(BaseModel): current: str = Field(max_length=200); new: str = Field(max_length=200)
def me(u): return dict(id=u.id, email=u.email, name=u.name, role=u.role, must_change_password=u.must_change_password, permissions=[p for p in PERMS if can(u, p)]) if u else None
def set_cookie(res, t): res.set_cookie(COOKIE, t, max_age=settings.session_hours * 3600, httponly=True, secure=settings.cookie_secure, samesite="lax", path="/")
@app.post("/api/auth/login", tags=["sign-in"])
def do_login(b: LoginIn, req: Request, res: Response, db=Depends(get_db)): u, t = login(db, b.email, b.password, client_ip(req)); set_cookie(res, t); return me(u)
@app.post("/api/auth/logout", tags=["sign-in"])
def logout(req: Request, res: Response, db=Depends(get_db), u=Depends(current_user)):
    if t := req.cookies.get(COOKIE): db.execute(text("delete from user_sessions where token_hash=:h"), dict(h=sha(t)))
    if u: audit(db, "logout", u, ip=client_ip(req))
    db.commit(); res.delete_cookie(COOKIE, path="/"); return dict(ok=True)
@app.get("/api/auth/me", tags=["sign-in"])
def who(u=Depends(current_user)): return dict(user=me(u))
@app.post("/api/auth/password", tags=["sign-in"])
def change_pw(b: PasswordIn, req: Request, db=Depends(get_db), u=Depends(current_user)):
    if not u: raise HTTPException(401, "Please sign in.")
    if not limiter.hit(f"pw:{u.id}", 5, 900): raise HTTPException(429, "Too many attempts. Try again in 15 minutes.")
    try: ph.verify(u.password_hash or "", b.current)
    except Exception: raise HTTPException(403, "Current password is not correct.")
    check_password(b.new); u.password_hash = ph.hash(b.new); u.must_change_password = False; db.execute(text("delete from user_sessions where user_id=:u and token_hash<>:h"), dict(u=u.id, h=sha(req.cookies.get(COOKIE, "")))); audit(db, "password.change", u, ip=client_ip(req)); db.commit(); return me(u)
class SSO(BaseModel): token: str = Field(max_length=4000)
@app.post("/api/auth/wordpress", tags=["sign-in"])
def wp(b: SSO, req: Request, res: Response, db=Depends(get_db)):
    """Prepared for WordPress accounts: accepts a short-lived HS256 token signed by the website. Off until VSO_WP_SSO_SECRET is set."""
    if len(settings.wp_sso_secret) < 32: raise HTTPException(404, "WordPress sign-on is not switched on.")
    try: c = jwt.decode(b.token, settings.wp_sso_secret, algorithms=["HS256"], issuer=settings.wp_sso_issuer, audience=PROJECT["id"], options=dict(require=["exp", "iat", "sub", "aud", "iss"]))
    except jwt.PyJWTError: raise HTTPException(401, "The sign-on token is not valid.")
    if c["exp"] - c["iat"] > 300: raise HTTPException(401, "The sign-on token lives too long.")
    sub = f"wp:{c['sub']}"; u = db.scalar(select(m.ResearchUser).where(m.ResearchUser.wp_sub == sub))
    if not u:
        em = str(c.get("email", "")).lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", em): raise HTTPException(401, "The sign-on token has no email.")
        if db.scalar(select(m.ResearchUser).where(m.ResearchUser.email == em)): raise HTTPException(409, "An account with this email exists. Ask the administrator to link it.")
        u = m.ResearchUser(email=em, name=str(c.get("name") or em)[:120], role="viewer", wp_sub=sub); db.add(u); db.flush()   # website accounts always start as read-only viewers
    if not u.active: raise HTTPException(403, "This account is switched off.")
    u, t = start_session(db, u, client_ip(req), "wordpress"); set_cookie(res, t); return me(u)
# ---- live ----
@app.get("/api/live", tags=["observations"], dependencies=R)
def live(db=Depends(get_db)): return {x.feed: dict(fetched_at=x.fetched_at.isoformat(), ok=x.ok, error=None if x.ok else "The provider could not be reached. The last good values are shown.", data=x.payload) for x in db.scalars(select(m.LiveSnapshot))}
@app.get("/api/overview", tags=["observations"], dependencies=R)
def overview(db=Depends(get_db)):
    df = frame.get(); last = {}
    for v in ("ssn", "f107", "flares", "cme", "speed", "bz", "kp", "dst", "ae", "ap"):
        s = df[v].dropna(); last[v] = dict(date=str(s.index[-1].date()), value=S.r(s.iloc[-1]), previous=S.r(s.iloc[-2]), mean30=S.r(s.iloc[-30:].mean()))
    t = m.now(); F, G, E = m.SolarFlareEvent, m.GeomagneticStorm, m.HistoricalEvent
    ev = [dict(id=f"f{x.id}", time=x.peak_time.isoformat(), type="solar_flare", title=f"{x.goes_class} solar flare" + (f", region {x.region}" if x.region else "")) for x in db.scalars(select(F).where(F.letter.in_(["M", "X"])).order_by(desc(F.peak_time)).limit(3))]
    ev += [dict(id=f"g{x.id}", time=x.start.isoformat(), type="geomagnetic_storm", title=f"G{x.g_level} geomagnetic storm, Kp {x.kp_max:.2f}") for x in db.scalars(select(G).order_by(desc(G.start)).limit(3))] + [ser(x) for x in db.scalars(select(E).where(E.time <= t, E.type.in_(["eclipse", "conjunction", "station"])).order_by(desc(E.time)).limit(3))]; ev.sort(key=lambda x: x["time"], reverse=True)
    act = [ser(x) for x in db.scalars(select(m.PlanetaryConfiguration).where(m.PlanetaryConfiguration.start <= t, m.PlanetaryConfiguration.end >= t))]; up = [ser(x) for x in db.scalars(select(m.PlanetaryConfiguration).where(m.PlanetaryConfiguration.start > t).order_by(m.PlanetaryConfiguration.start).limit(8))]
    return dict(latest=last, cycle=HI.cycles()[-1], events=ev, active=act, upcoming=up, counts=dict(db.execute(text("select 'sunspot_records',count(*) from sunspot_records where series='daily' union all select 'solar_flare_events',count(*) from solar_flare_events union all select 'cme_events',count(*) from cme_events union all select 'geomagnetic_storms',count(*) from geomagnetic_storms union all select 'kp_intervals',count(*) from kp_intervals union all select 'solar_wind_measurements',count(*) from solar_wind_measurements")).all()))
# ---- observations ----
@app.get("/api/series", tags=["observations"], dependencies=R)
def series(vars: str, start: dt.date | None = None, end: dt.date | None = None, step: Literal["day", "month", "year"] = "day"):
    vs = vars.split(",")[:8]; bad_ = [v for v in vs if v not in frame.VARS and v not in ("f_c", "f_m", "f_x")]
    if bad_: raise HTTPException(422, f"Unknown variable: {bad_[0]}")
    a, b = rng(start, end); d = frame.get().loc[str(a):str(b), vs]
    if step != "day":
        g = d.resample("MS" if step == "month" else "YS"); n = g.count(); size = g.size(); tot = [v for v in vs if v.startswith("f") and not v.startswith("f107") or v.startswith("cme")]; d = g.mean()
        for v in tot: d[v] = g[v].sum()
        d = d.where(n.gt(0)); part = {v: [bool(x < .9 * s) for x, s in zip(n[v], size)] for v in vs}
    else: part = {}
    return dict(step=step, dates=[str(i.date()) for i in d.index], values={v: [S.r(x) for x in d[v]] for v in vs}, partial=part, note="Null means not observed. Flares and CMEs are totals for a month or year; other values are means. Periods with under 90% of days are marked partial.")
@app.get("/api/sunspots", tags=["observations"], dependencies=R)
def sunspots(series: Literal["daily", "monthly", "smoothed", "yearly"] = "monthly", start: dt.date | None = None, end: dt.date | None = None, db=Depends(get_db)):
    a, b = rng(start, end, 366 * 12); q = select(m.SunspotRecord).where(m.SunspotRecord.series == series, m.SunspotRecord.date.between(a, b)).order_by(m.SunspotRecord.date).limit(80000); return dict(series=series, source="silso", rows=[[str(x.date), x.value, x.std, x.n_obs, x.provisional] for x in db.scalars(q)], columns=["date", "value", "std", "n_obs", "provisional"])
@app.get("/api/flares", tags=["observations"], dependencies=R)
def flares(start: dt.date | None = None, end: dt.date | None = None, min_class: Literal["A", "B", "C", "M", "X"] = "C", region: int | None = None, sort: Literal["time", "flux"] = "time", limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0), db=Depends(get_db)):
    a, b = rng(start, end); F = m.SolarFlareEvent; q = select(F).where(F.peak_time >= a, F.peak_time < b + dt.timedelta(days=1), F.letter.in_(list("ABCMX")["ABCMX".index(min_class):]))
    if region: q = q.where(F.region == region)
    return page(db, q, F, [desc(F.flux) if sort == "flux" else desc(F.peak_time), desc(F.id)], limit, offset)
@app.get("/api/flares/stats", tags=["observations"], dependencies=R)
def flare_stats(db=Depends(get_db)):
    r = db.execute(text("select extract(year from peak_time)::int y,letter,letter_h,count(*) n from solar_flare_events group by 1,2,3")).all(); y = {}
    for x in r: z = y.setdefault(x.y, dict(year=x.y, C=0, M=0, X=0, Ch=0, Mh=0, Xh=0)); 
    for x in r:
        if x.letter in "CMX": y[x.y][x.letter] += x.n
        if x.letter_h in "CMX": y[x.y][x.letter_h + "h"] += x.n
    reg = [dict(region=a, n=n, top=t) for a, n, t in db.execute(text("select region,count(*) n,max(flux) f from solar_flare_events where region is not null and letter in ('M','X') and peak_time>now()-interval '400 days' group by 1 order by 2 desc limit 12"))]
    return dict(years=[y[k] for k in sorted(y)], regions=reg)
@app.get("/api/flares/cme-association", tags=["observations"], dependencies=R)
def flare_cme(hours: float = Query(1.5, gt=0, le=6), db=Depends(get_db)):
    """Share of flares with a CDAW CME first seen between the flare start and the chosen number of hours after its peak. Timing alone does not prove a link."""
    r = db.execute(text("""with b as (select min(time) a,max(time) z from cme_events where catalogue='CDAW'), f as (select f.*, extract(year from peak_time)::int y from solar_flare_events f,b where letter in ('C','M','X') and peak_time between b.a and b.z)
      select letter, count(*) n, count(*) filter (where exists(select 1 from cme_events c where c.catalogue='CDAW' and c.time between coalesce(f.start_time,f.peak_time) and f.peak_time+make_interval(secs=>:s))) hit from f where not (peak_time between '1998-06-24' and '1998-10-15' or peak_time between '1998-12-20' and '1999-02-05') group by 1"""), dict(s=hours * 3600)).all()
    d = float(db.scalar(text("select count(*)/nullif(extract(epoch from max(time)-min(time))/3600,0) from cme_events where catalogue='CDAW'"))); out = {x.letter: dict(flares=x.n, with_cme=x.hit, share=round(x.hit / x.n, 3)) for x in r}
    return dict(hours=hours, classes=out, chance_share=round(1 - math.exp(-d * hours), 3), note="The chance share is how often any random moment would be followed by a catalogued CME in the same time.")
@app.get("/api/cmes", tags=["observations"], dependencies=R)
def cmes(start: dt.date | None = None, end: dt.date | None = None, catalogue: Literal["CDAW", "DONKI"] = "CDAW", min_speed: float = 0, halo: bool = False, sort: Literal["time", "speed"] = "time", limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0), db=Depends(get_db)):
    a, b = rng(start, end); X = m.CMEEvent; q = select(X).where(X.catalogue == catalogue, X.time >= a, X.time < b + dt.timedelta(days=1))
    if min_speed: q = q.where(X.speed >= min_speed)
    if halo: q = q.where(X.halo)
    if sort == "speed": q = q.where(X.speed.is_not(None))
    return page(db, q, X, [desc(X.speed) if sort == "speed" else desc(X.time), desc(X.id)], limit, offset)
@app.get("/api/cmes/stats", tags=["observations"], dependencies=R)
def cme_stats(db=Depends(get_db)):
    y = [dict(year=a, n=n, fast=f, halo=h, median_speed=S.r(s)) for a, n, f, h, s in db.execute(text("select extract(year from time)::int,count(*),count(*) filter(where speed>=1000),count(*) filter(where halo),percentile_cont(.5) within group(order by speed) from cme_events where catalogue='CDAW' group by 1 order by 1"))]
    return dict(years=y, speeds=[dict(bin=int(b), n=n) for b, n in db.execute(text("select floor(speed/100)*100 b,count(*) from cme_events where catalogue='CDAW' and speed is not null group by 1 order by 1"))], coverage=[str(x) for x in db.execute(text("select min(time)::date,max(time)::date from cme_events where catalogue='CDAW'")).one()])
@app.get("/api/solar-wind", tags=["observations"], dependencies=R)
def solar_wind(start: dt.datetime, end: dt.datetime, db=Depends(get_db)):
    start, end = (x if x.tzinfo else x.replace(tzinfo=UTC) for x in (start, end)); h = (end - start).total_seconds() / 3600
    if h <= 0 or h > 24 * 366 * 3: raise HTTPException(422, "Choose up to three years")
    k = max(1, math.ceil(h / 2200)); B = "date_bin(make_interval(hours=>:k), time, cast(:a as timestamptz)) t"; p = dict(a=start, b=end, k=k); idx = pd.date_range(start, end, freq=f"{k}h", tz=None)
    w = pd.read_sql(text(f"select {B},avg(speed) speed,avg(density) density,avg(bz_gsm) bz,avg(by_gsm) by,avg(bt) bt from solar_wind_measurements where time between :a and :b group by 1"), db.connection(), params=p).set_index("t"); g = pd.read_sql(text(f"select {B},avg(dst) dst,avg(ae) ae from geomagnetic_hourly where time between :a and :b group by 1"), db.connection(), params=p).set_index("t"); d = pd.concat([w, g], axis=1).reindex(idx)   # gaps stay as nulls
    kp = db.execute(select(m.KpInterval.time, m.KpInterval.kp).where(m.KpInterval.time.between(start, end)).order_by(m.KpInterval.time)).all()
    return dict(step_hours=k, t=[x.isoformat() for x in idx], **{c: [S.r(float(v), 5) if v is not None else None for v in d[c]] for c in ("speed", "density", "bz", "by", "bt", "dst", "ae")}, kp=[[a.isoformat(), v] for a, v in kp])
@app.get("/api/storms", tags=["observations"], dependencies=R)
def storms(start: dt.date = dt.date(1964, 1, 1), end: dt.date | None = None, min_g: int = Query(1, ge=1, le=5), sort: Literal["time", "kp", "dst"] = "time", limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0), db=Depends(get_db)):
    a, b = rng(start, end); X = m.GeomagneticStorm; q = select(X).where(X.start >= a, X.start < b + dt.timedelta(days=1), X.g_level >= min_g)
    return page(db, q, X, dict(time=[desc(X.start)], kp=[desc(X.kp_max), X.dst_min], dst=[X.dst_min.asc().nulls_last()])[sort], limit, offset)
@app.get("/api/storms/{sid}/association", tags=["observations"], dependencies=R)
def storm_assoc(sid: int, db=Depends(get_db)):
    s = db.get(m.GeomagneticStorm, sid)
    if not s: raise HTTPException(404, "Storm not found")
    lo, hi = s.start - dt.timedelta(hours=96), s.start; F, X = m.SolarFlareEvent, m.CMEEvent
    return dict(storm=ser(s), window_hours=[12, 96], flares=[ser(f, ("raw",)) for f in db.scalars(select(F).where(F.peak_time.between(lo, hi), F.letter.in_(["M", "X"])).order_by(desc(F.flux)).limit(12))], cmes=[ser(c, ("raw",)) for c in db.scalars(select(X).where(X.time.between(lo, hi - dt.timedelta(hours=12)), X.catalogue == "CDAW", X.speed.is_not(None)).order_by(desc(X.halo), desc(X.speed)).limit(12))], note="Events in the four days before the storm. They are candidates by timing. A physical link needs coronagraph and in-situ evidence.")
# ---- cycles ----
@app.get("/api/cycles", tags=["cycles"], dependencies=R)
def cycles(db=Depends(get_db)): p = db.get(m.LiveSnapshot, "prediction"); return dict(cycles=HI.cycles(), curves=HI.cycle_curves(), prediction=p.payload if p else None, prediction_source="NOAA SWPC forecast, not an observation")
# ---- planets ----
@app.get("/api/planets", tags=["planets"], dependencies=R)
def planets(t: str | None = None): x = when(t); return dict(geocentric=A.geocentric(x), heliocentric=A.heliocentric(x), drishti=A.drishti(x), separations=A.separations(x))
@app.get("/api/planets/ephemeris", tags=["planets"], dependencies=R)
def ephemeris(body: str, start: dt.date, end: dt.date, db=Depends(get_db)):
    if body not in [*A.BODIES, "Earth"]: raise HTTPException(422, "Unknown body")
    P = m.PlanetaryPosition; r = db.scalars(select(P).where(P.body == body, P.date.between(start, end)).order_by(P.date).limit(26000)); return dict(body=body, time="12:00 UTC", rows=[ser(x, ("body",)) for x in r])
@app.get("/api/planets/orbits", tags=["planets"], dependencies=R)
def orbits(t: str | None = None):
    """One full heliocentric orbit per planet, 120 points, for the solar system view."""
    j = A.jd(when(t)); hi = A.swe.julday(2399, 12, 1, 0); out = {}
    for b in A.HELIO:
        per = A.PERIOD[b] * 365.25; j0 = min(j, hi - per); out[b] = [[round(v, 4) for v in A.hlon(j0 + per * i / 120, b)] for i in range(121)]
    return out
class ConfigIn(BaseModel):
    kind: str; bodies: list[str] = Field(max_length=10); orb: float; centre: Literal["geo", "helio"] = "geo"; aspect: str | None = None; count: int | None = None; zodiac: str | None = None
    def get(s): return C.validate(s.model_dump(exclude_none=True))
@app.get("/api/configurations", tags=["planets"], dependencies=R)
def configurations(start: dt.date | None = None, end: dt.date | None = None, key: str | None = None, limit: int = Query(200, ge=1, le=1000), offset: int = Query(0, ge=0), db=Depends(get_db)):
    t = dt.datetime.now(UTC).date(); a, b = start or t - dt.timedelta(days=30), end or t + dt.timedelta(days=365); X = m.PlanetaryConfiguration; q = select(X).where(X.end >= a, X.start < b + dt.timedelta(days=1))
    if key: q = q.where(X.key == key)
    return page(db, q, X, [X.peak], limit, offset)
class EpisodesIn(BaseModel): config: ConfigIn; start: dt.date = dt.date(1964, 1, 1); end: dt.date = dt.date(2032, 12, 31)
@app.post("/api/configurations/search", tags=["planets"], dependencies=R + [Depends(heavy)])
def search(b: EpisodesIn):
    return BR.search(b.config.get(), b.start, b.end)
# ---- history, timeline ----
class CompareIn(BaseModel): config: ConfigIn; pad_days: int = Field(0, ge=0, le=30)
@app.post("/api/history/compare", tags=["statistics"], dependencies=R + [Depends(heavy)])
def compare(b: CompareIn): return HI.compare(b.config.get(), b.pad_days)
@app.get("/api/timeline", tags=["statistics"], dependencies=R)
def timeline(start: dt.date | None = None, end: dt.date | None = None, types: str = "", limit: int = Query(1500, ge=1, le=6000), db=Depends(get_db)):
    a, b = rng(start, end); X = m.HistoricalEvent; q = select(X).where(X.time >= a, X.time < b + dt.timedelta(days=1))
    if types: q = q.where(X.type.in_(types.split(",")))
    n = db.scalar(select(func.count()).select_from(q.subquery())); return dict(total=n, items=[ser(x) for x in db.scalars(q.order_by(X.time).limit(limit))])
# ---- statistics ----
class LabIn(BaseModel):
    method: Literal["event", "correlation", "cross", "regression", "series", "anomaly", "circular"]; variable: str; variable2: str | None = None; config: ConfigIn | None = None; body: str | None = None; window: str = "same"; control: Literal["cycle_phase", "local", "none"] = "cycle_phase"; family: Literal["ols", "poisson", "nbinom"] = "ols"; max_lag: int = Field(60, ge=5, le=400); threshold: float = Field(4, ge=2, le=15); start: dt.date | None = None; end: dt.date | None = None; save: bool = False
@app.post("/api/lab", tags=["statistics"], dependencies=R + [Depends(heavy)])
def lab(b: LabIn, db=Depends(get_db), u=Depends(current_user)):
    if b.save and not can(u, "analysis.save"): raise HTTPException(401 if not u else 403, "Sign in as an analyst or above to save analyses.")
    p = b.model_dump(); p["config"] = b.config.get() if b.config else None; r = LB.run(p); out = dict(params=b.model_dump(mode="json", exclude={"save"}), result=r, engine=ENGINE_VERSION, data_signature=frame.signature(), caution="A statistical association is not evidence of cause.")
    if b.save: x = m.StatisticalResult(kind="lab", params=out["params"], result=r, data_signature=out["data_signature"], engine_version=ENGINE_VERSION, created_by=u.id); db.add(x); db.flush(); audit(db, "analysis.save", u, target=str(x.id)); db.commit(); out["id"] = x.id
    return out
@app.get("/api/lab/saved", tags=["statistics"])
def saved(db=Depends(get_db), u=Depends(need("analysis.save"))): X = m.StatisticalResult; return [ser(x) for x in db.scalars(select(X).where(X.kind == "lab", X.created_by == u.id).order_by(desc(X.id)).limit(100))]
@app.get("/api/matrix", tags=["statistics"], dependencies=R)
def matrix(db=Depends(get_db)): return HY.matrix(db)
# ---- hypotheses ----
@app.get("/api/hypotheses", tags=["hypotheses"], dependencies=R)
def hyps(db=Depends(get_db)): return HY.table(db)
class HypIn(BaseModel): title: str = Field(min_length=8, max_length=200); statement: str = Field(min_length=10, max_length=2000); null_statement: str = Field("The outcome is the same as on randomly shifted dates.", max_length=1000); config: ConfigIn; variable: str; window: str = "same"; control: Literal["cycle_phase", "local"] = "cycle_phase"; classical_id: int | None = None; notes: str | None = Field(None, max_length=4000)
def next_code(db, model, prefix, w=3):
    db.execute(text("select pg_advisory_xact_lock(hashtext(:p))"), dict(p=prefix)); c = [int(x.rsplit("-", 1)[1]) for x in db.scalars(select(model.code).where(model.code.like(prefix + "%")))]; return f"{prefix}{max(c, default=0) + 1:0{w}d}"
@app.post("/api/hypotheses", tags=["hypotheses"], status_code=201)
def new_hyp(b: HypIn, req: Request, db=Depends(get_db), u=Depends(need("hypothesis.create"))):
    if b.variable not in frame.VARS or b.window not in S.WINDOWS: raise ValueError("Unknown variable or window")
    if b.classical_id and not db.get(m.ClassicalIndicator, b.classical_id): raise ValueError("Unknown classical reference")
    h = m.ResearchHypothesis(code=next_code(db, m.ResearchHypothesis, f"VS-H-{m.now().year}-"), created_by=u.id, **{**b.model_dump(exclude={"config"}), "config": b.config.get()}); db.add(h); db.flush(); audit(db, "hypothesis.register", u, target=h.code, ip=client_ip(req)); db.commit(); return dict(id=h.id, code=h.code)
@app.post("/api/hypotheses/{hid}/test", tags=["hypotheses"], dependencies=[Depends(heavy)])
def test_hyp(hid: int, db=Depends(get_db), u=Depends(need("analysis.save"))):
    h = db.get(m.ResearchHypothesis, hid)
    if not h: raise HTTPException(404, "Hypothesis not found")
    HY.evaluate(db, h, u); audit(db, "hypothesis.test", u, target=h.code); db.commit(); return next(x for x in HY.table(db) if x["id"] == hid)
# ---- classical texts ----
@app.get("/api/classical", tags=["classical texts"], dependencies=R)
def classical(db=Depends(get_db)): return [ser(x) for x in db.scalars(select(m.ClassicalIndicator).order_by(m.ClassicalIndicator.id))]
class ClassIn(BaseModel): text: str = Field(min_length=3, max_length=60); chapter: str = Field(min_length=1, max_length=20); verse: str = Field(min_length=1, max_length=20); topic: str = Field(min_length=3, max_length=200); sanskrit_iast: str | None = Field(None, max_length=6000); sanskrit_deva: str | None = Field(None, max_length=6000); translation: str | None = Field(None, max_length=6000); translation_source: str | None = Field(None, max_length=400); interpretation: str = Field(min_length=3, max_length=4000); proposed_variable: str | None = Field(None, max_length=300); testability: Literal["direct", "proxy", "context", "not_testable"]; source_ref: str = Field(min_length=8, max_length=500, description="Edition, page or digital source. Required.")
@app.post("/api/classical", tags=["classical texts"], status_code=201)
def new_class(b: ClassIn, req: Request, db=Depends(get_db), u=Depends(need("classical.create"))):
    if b.translation and not b.translation_source: raise ValueError("Name the source of the translation")
    x = m.ClassicalIndicator(code=next_code(db, m.ClassicalIndicator, "USR-"), created_by=u.id, verification="unverified", **b.model_dump()); db.add(x); db.flush(); audit(db, "classical.create", u, target=x.code, ip=client_ip(req)); db.commit(); return ser(x)
class VerifyIn(BaseModel): verification: Literal["scholar_verified", "source_checked", "unverified"]; note: str = Field(min_length=5, max_length=1000)
@app.post("/api/classical/{cid}/verify", tags=["classical texts"])
def verify(cid: int, b: VerifyIn, db=Depends(get_db), u=Depends(need("classical.verify"))):
    x = db.get(m.ClassicalIndicator, cid)
    if not x: raise HTTPException(404, "Reference not found")
    audit(db, "classical.verify", u, target=x.code, detail=dict(before=x.verification, after=b.verification, note=b.note)); x.verification = b.verification; db.commit(); return ser(x)
# ---- repository ----
@app.get("/api/sources", tags=["repository"], dependencies=R)
def sources(db=Depends(get_db)): return [ser(x) for x in db.scalars(select(m.DataSource).order_by(m.DataSource.kind, m.DataSource.name))]
TABLES = {"solar_observations": ("Daily solar observations", "date", m.SolarObservation), "geomagnetic_indices": ("Daily geomagnetic indices and solar wind", "date", m.GeomagneticIndex), "sunspot_records": ("Sunspot number records", "date", m.SunspotRecord), "solar_flare_events": ("Solar flare events", "peak_time", m.SolarFlareEvent), "cme_events": ("Coronal mass ejections", "time", m.CMEEvent), "geomagnetic_storms": ("Geomagnetic storms", "start", m.GeomagneticStorm), "kp_intervals": ("3-hourly Kp and ap", "time", m.KpInterval), "solar_wind_measurements": ("Hourly solar wind and IMF", "time", m.SolarWindMeasurement), "geomagnetic_hourly": ("Hourly Dst and AE", "time", m.GeomagneticHourly), "planetary_positions": ("Daily planetary positions", "date", m.PlanetaryPosition), "planetary_configurations": ("Planetary configurations", "peak", m.PlanetaryConfiguration)}
@app.get("/api/repository", tags=["repository"], dependencies=R)
def repository(db=Depends(get_db)):
    o = []
    for k, (l, c, t) in TABLES.items(): n, a, b = db.execute(text(f"select count(*),min({c})::date,max({c})::date from {k}")).one(); o.append(dict(key=k, label=l, rows=n, first=str(a), last=str(b), columns=[x.name for x in t.__table__.columns]))
    raw = db.execute(text("select source_id,count(*) n,sum(bytes) b,max(retrieved_at) latest from raw_files group by 1 order by 1")).all(); runs = [ser(x) for x in db.scalars(select(m.IngestionRun).order_by(desc(m.IngestionRun.id)).limit(40))]
    return dict(tables=o, raw=[dict(source_id=x.source_id, files=x.n, bytes=int(x.b), last=x.latest.isoformat()) for x in raw], runs=runs)
def whole(d, model):
    """Whole numbers stay whole beside empty cells (13664, not 13664.0)."""
    for x in model.__table__.columns:
        if x.name in d and type(x.type).__name__ in ("Integer", "SmallInteger", "BigInteger"): d[x.name] = d[x.name].astype("Int64")
    return d
@app.get("/api/repository/{table}.{fmt}", tags=["repository"], dependencies=R)
def export(table: str, fmt: Literal["csv", "json"], start: dt.date, end: dt.date, db=Depends(get_db)):
    if table not in TABLES: raise HTTPException(404, "Unknown table")
    c = TABLES[table][1]; d = pd.read_sql(text(f"select * from {table} where {c}>=:a and {c}<cast(:b as date)+1 order by {c} limit 200001"), db.connection(), params=dict(a=start, b=end))
    if len(d) > 200000: raise HTTPException(413, "That is over 200,000 rows. Choose a shorter period.")
    d = whole(d, TABLES[table][2]).drop(columns=[x for x in ("raw",) if x in d and fmt == "csv"]); h = {"Content-Disposition": f'attachment; filename="{table}_{start}_{end}.{fmt}"'}
    return Response("\ufeff" + d.to_csv(index=False), media_type="text/csv", headers=h) if fmt == "csv" else Response(d.to_json(orient="records", date_format="iso"), media_type="application/json", headers=h)
# ---- reports ----
class ReportIn(BaseModel): title: str = Field(min_length=5, max_length=200); objective: str = Field("", max_length=3000); start: dt.date; end: dt.date; config: ConfigIn | None = None; conclusions: str = Field("", max_length=5000)
@app.get("/api/reports", tags=["reports"], dependencies=R)
def reports(db=Depends(get_db), u=Depends(current_user)):
    X = m.ResearchReport; q = select(X).order_by(desc(X.id)).limit(200); q = q if can(u, "report.publish") else q.where(X.published | (X.created_by == (u.id if u else -1))); return [ser(x, ("content",)) for x in db.scalars(q)]
@app.post("/api/reports", tags=["reports"], status_code=201, dependencies=[Depends(heavy)])
def new_report(b: ReportIn, req: Request, db=Depends(get_db), u=Depends(need("report.create"))):
    c = RP.build(db, b.title, b.objective, b.start, b.end, b.config.get() if b.config else None, b.conclusions, u); x = m.ResearchReport(code=next_code(db, m.ResearchReport, f"VS-SR-{m.now().year}-"), title=b.title, objective=b.objective, params=b.model_dump(mode="json", exclude={"conclusions"}), content=c, created_by=u.id); db.add(x); db.flush(); audit(db, "report.create", u, target=x.code, ip=client_ip(req)); db.commit(); return ser(x, ("content",))
def get_report(db, u, rid):
    x = db.get(m.ResearchReport, rid)
    if not x or not (x.published or can(u, "report.publish") or (u and x.created_by == u.id)): raise HTTPException(404, "Report not found")
    return x
@app.get("/api/reports/{rid}", tags=["reports"], dependencies=R)
def one_report(rid: int, db=Depends(get_db), u=Depends(current_user)): return ser(get_report(db, u, rid))
@app.get("/api/reports/{rid}/download.{fmt}", tags=["reports"], dependencies=R + [Depends(heavy)])
def dl(rid: int, fmt: Literal["pdf", "xlsx", "csv", "json"], db=Depends(get_db), u=Depends(current_user)):
    x = get_report(db, u, rid); f = dict(pdf=(RP.to_pdf, "application/pdf"), xlsx=(RP.to_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"), csv=(RP.to_csv, "text/csv"), json=(RP.to_json, "application/json"))[fmt]; return Response(f[0](x.content), media_type=f[1], headers={"Content-Disposition": f'attachment; filename="{x.code}.{fmt}"'})
@app.post("/api/reports/{rid}/publish", tags=["reports"])
def pub(rid: int, published: bool = True, db=Depends(get_db), u=Depends(need("report.publish"))): x = get_report(db, u, rid); x.published = published; audit(db, "report.publish" if published else "report.unpublish", u, target=x.code); db.commit(); return ser(x, ("content",))
# ---- administration ----
class UserIn(BaseModel): email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=200); name: str = Field(min_length=2, max_length=120); role: Literal["admin", "principal", "researcher", "analyst", "viewer"]; password: str = Field(max_length=200)
class UserPatch(BaseModel): role: Literal["admin", "principal", "researcher", "analyst", "viewer"] | None = None; active: bool | None = None; name: str | None = Field(None, min_length=2, max_length=120)
@app.get("/api/admin/users", tags=["administration"])
def users(db=Depends(get_db), u=Depends(need("users.view"))): return [ser(x, ("password_hash",)) for x in db.scalars(select(m.ResearchUser).order_by(m.ResearchUser.id))]
@app.post("/api/admin/users", tags=["administration"], status_code=201)
def add_user(b: UserIn, req: Request, db=Depends(get_db), u=Depends(need("users.manage"))):
    check_password(b.password); x = m.ResearchUser(email=b.email.lower(), name=b.name, role=b.role, password_hash=ph.hash(b.password), must_change_password=True); db.add(x)
    try: db.flush()
    except IntegrityError: raise HTTPException(409, "This email already has an account.")
    audit(db, "user.create", u, target=x.email, detail=dict(role=b.role), ip=client_ip(req)); db.commit(); return ser(x, ("password_hash",))
@app.patch("/api/admin/users/{uid}", tags=["administration"])
def patch_user(uid: int, b: UserPatch, req: Request, db=Depends(get_db), u=Depends(need("users.manage"))):
    x = db.get(m.ResearchUser, uid)
    if not x: raise HTTPException(404, "User not found")
    ch = b.model_dump(exclude_none=True)
    if x.role == "admin" and (ch.get("role", "admin") != "admin" or ch.get("active") is False) and db.scalar(select(func.count()).where(m.ResearchUser.role == "admin", m.ResearchUser.active)) <= 1: raise HTTPException(409, "At least one active administrator is needed.")
    for k, v in ch.items(): setattr(x, k, v)
    if ch.get("active") is False: db.execute(text("delete from user_sessions where user_id=:u"), dict(u=uid))
    audit(db, "user.update", u, target=x.email, detail=ch, ip=client_ip(req)); db.commit(); return ser(x, ("password_hash",))
@app.get("/api/admin/audit", tags=["administration"])
def audits(limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0), db=Depends(get_db), u=Depends(need("audit.view"))): return page(db, select(m.AuditLog), m.AuditLog, [desc(m.AuditLog.id)], limit, offset)
@app.post("/api/admin/refresh/{what}", tags=["administration"], status_code=202)
def refresh(what: Literal["live", "archives"], bg: BackgroundTasks, db=Depends(get_db), u=Depends(need("data.import"))):
    from .worker import update_archives; from .live import refresh as lv
    if not limiter.hit("refresh:" + what, 2, 600): raise HTTPException(429, "An update was started a few minutes ago.")
    bg.add_task(lv if what == "live" else update_archives); audit(db, "data.refresh", u, target=what); db.commit(); return dict(started=what)
