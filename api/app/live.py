"""Real-time feeds. Each has its own row, its own time stamp and its own failure state; a failed feed keeps the last good value and says so."""
import datetime as dt, logging, time
import httpx
from sqlalchemy.dialects.postgresql import insert
from .db import Session
from . import models as m
log = logging.getLogger("live"); B = "https://services.swpc.noaa.gov/"
def _thin(x, n): k = max(1, len(x) // n); return x[::-1][::k][::-1]
def f_kp(d): return [dict(t=x["time_tag"] + "Z", kp=x["Kp"], a=x["a_running"]) for x in d]
def f_kpfc(d): return [dict(t=x["time_tag"] + "Z", kp=x["kp"], state=x["observed"]) for x in d if x["observed"] != "observed"]
def f_dst(d): return [dict(t=x["time_tag"] + "Z", dst=x["dst"]) for x in d]
def f_wind(d): h, *r = d; r = [dict(zip(h, x)) for x in r]; return _thin([dict(t=x["time_tag"], speed=x["speed"], density=x["density"], bz=x["bz"], by=x["by"], bt=x["bt"]) for x in r], 700)
def f_xray(d):
    o = {}
    for x in d: o.setdefault(x["time_tag"], dict(t=x["time_tag"]))["long" if x["energy"] == "0.1-0.8nm" else "short"] = x["flux"]
    return _thin(list(o.values()), 480)
def f_flares(d): return [dict(begin=x["begin_time"], peak=x["max_time"], end=x["end_time"], cls=x["max_class"], flux=x["max_xrlong"], sat=x["satellite"]) for x in d]
def f_regions(d):
    if not d: return []
    last = max(x["observed_date"] for x in d); return [{k: x.get(k) for k in ("observed_date", "region", "location", "latitude", "longitude", "area", "spot_class", "mag_class", "number_spots", "c_flare_probability", "m_flare_probability", "x_flare_probability")} for x in d if x["observed_date"] == last and x.get("area")]
def f_f107(d): d = [x for x in d if x["reporting_schedule"] == "Noon"]; return [dict(t=x["time_tag"] + "Z", flux=x["flux"]) for x in d[:30]]
def f_pred(d): return [dict(t=x["time-tag"] + "-01", ssn=x["predicted_ssn"], lo=x["low25_ssn"], hi=x["high25_ssn"], f107=x["predicted_f10.7"]) for x in d]
def f_same(d): return d
def f_prob(d): return d[:3]
def f_alerts(d): return [dict(t=x["issue_datetime"], id=x["product_id"], text=x["message"][:1500]) for x in d[:20]]
def f_cme(d):
    from .ingest import parse_donki
    out = []
    for r in d:
        x = parse_donki(r)
        if x: out.append(dict(t=x["time"].isoformat(), speed=x["speed"], half_angle=x["half_angle"], location=x["source_location"], region=x["region"], earth=x["earth_directed"], note=x["remarks"], link=r.get("link")))
    return out
def f_eisn(t):
    o = []
    for ln in t.splitlines():
        p = [x.strip() for x in ln.split(",")]
        if len(p) >= 5 and p[4]: o.append(dict(d=f"{int(p[0])}-{int(p[1]):02d}-{int(p[2]):02d}", v=float(p[4])))
    return o
FEEDS = {"eisn": ("eisn", f_eisn), "kp": ("products/noaa-planetary-k-index.json", f_kp), "kp_forecast": ("products/noaa-planetary-k-index-forecast.json", f_kpfc), "dst": ("products/kyoto-dst.json", f_dst), "wind": ("products/geospace/propagated-solar-wind.json", f_wind), "xray": ("json/goes/primary/xrays-1-day.json", f_xray), "flares": ("json/goes/primary/xray-flares-7-day.json", f_flares),
         "regions": ("json/solar_regions.json", f_regions), "f107": ("json/f107_cm_flux.json", f_f107), "prediction": ("json/solar-cycle/predicted-solar-cycle.json", f_pred), "scales": ("products/noaa-scales.json", f_same), "probabilities": ("json/solar_probabilities.json", f_prob), "alerts": ("products/alerts.json", f_alerts), "cmes": ("donki", f_cme)}
def url_of(k):
    p = FEEDS[k][0]
    if p == "donki": t = dt.date.today(); return f"https://ccmc.gsfc.nasa.gov/DONKI/WS/get/CME?startDate={t - dt.timedelta(days=7)}&endDate={t + dt.timedelta(days=1)}"
    if p == "eisn": return "https://www.sidc.be/SILSO/DATA/EISN/EISN_current.csv"
    return B + p
def refresh(only=None):
    n = 0
    with httpx.Client(timeout=40, follow_redirects=True, headers={"User-Agent": "VedicSiddhanta-Research/1.0 (+https://vedicsiddhanta.in)"}) as c, Session() as db:
        for k in only or FEEDS:
            try:
                for go in (1, 2):      # a feed caught half-written gets one more try
                    try: r = c.get(url_of(k)); r.raise_for_status(); d = r.text if k == "eisn" else r.json() if r.text.strip() else []; break
                    except Exception:
                        if go == 2: raise
                        time.sleep(3)
                v = dict(fetched_at=m.now(), ok=True, payload=FEEDS[k][1](d), error=None); n += 1
            except Exception as e: log.warning("feed %s: %s", k, e); v = dict(ok=False, error=f"{type(e).__name__}: {e}"[:300])
            db.execute(insert(m.LiveSnapshot).values(feed=k, **{"fetched_at": m.now(), "payload": None, **v}).on_conflict_do_update(index_elements=["feed"], set_=v)); db.commit()
    return n
