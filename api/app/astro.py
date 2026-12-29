"""Planetary calculation engine (Swiss Ephemeris). Geocentric Jyotisha values and heliocentric astronomy are separate functions."""
import datetime as dt, math, threading
import numpy as np, swisseph as swe
from .config import settings
UTC = dt.timezone.utc
class _Guard:
    """One caller at a time. The library also keeps its folder and ayanamsa setting separately for every thread, and a new thread
    starts with the Fagan-Bradley ayanamsa, so both are set the first time each thread arrives."""
    def __init__(s): s.lock, s.seen = threading.RLock(), threading.local()
    def __enter__(s):
        s.lock.acquire()
        if not getattr(s.seen, "ready", False): swe.set_ephe_path(str(settings.ephe_path)); swe.set_sid_mode(swe.SIDM_LAHIRI); s.seen.ready = True
    def __exit__(s, *a): s.lock.release()
_lock = _Guard()
BODIES = {"Sun": swe.SUN, "Moon": swe.MOON, "Mercury": swe.MERCURY, "Venus": swe.VENUS, "Mars": swe.MARS, "Jupiter": swe.JUPITER, "Saturn": swe.SATURN,
          "Uranus": swe.URANUS, "Neptune": swe.NEPTUNE, "Pluto": swe.PLUTO, "Rahu": swe.TRUE_NODE}
GRAHAS = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]
HELIO = ["Mercury", "Venus", "Earth", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune", "Pluto"]
SANSKRIT = dict(Sun="Sūrya", Moon="Candra", Mars="Maṅgala", Mercury="Budha", Jupiter="Guru", Venus="Śukra", Saturn="Śani", Rahu="Rāhu", Ketu="Ketu", Uranus="Uranus", Neptune="Neptune", Pluto="Pluto")
RASHI = ["Meṣa", "Vṛṣabha", "Mithuna", "Karka", "Siṃha", "Kanyā", "Tulā", "Vṛścika", "Dhanu", "Makara", "Kumbha", "Mīna"]
SIGNS = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"]
NAK = ["Aśvinī", "Bharaṇī", "Kṛttikā", "Rohiṇī", "Mṛgaśīrṣa", "Ārdrā", "Punarvasu", "Puṣya", "Āśleṣā", "Maghā", "Pūrvaphalgunī", "Uttaraphalgunī", "Hasta", "Citrā", "Svātī", "Viśākhā", "Anurādhā", "Jyeṣṭhā", "Mūla", "Pūrvāṣāḍhā", "Uttarāṣāḍhā", "Śravaṇa", "Dhaniṣṭhā", "Śatabhiṣā", "Pūrvabhādrapadā", "Uttarabhādrapadā", "Revatī"]
# Parashari graha drishti: house counted from the graha (1 = own sign)
DRISHTI = {"Mars": [4, 7, 8], "Jupiter": [5, 7, 9], "Saturn": [3, 7, 10]}
def jd(t: dt.datetime) -> float:
    if t.tzinfo is None: raise ValueError("time needs a timezone")
    t = t.astimezone(UTC); return swe.julday(t.year, t.month, t.day, t.hour + t.minute / 60 + (t.second + t.microsecond / 1e6) / 3600)
def from_jd(j: float) -> dt.datetime: return dt.datetime(2000, 1, 1, 12, tzinfo=UTC) + dt.timedelta(days=j - 2451545.0)
def wrap(x): return (x + 180) % 360 - 180
F = swe.FLG_SWIEPH | swe.FLG_SPEED
def _calc(j, body, flags):
    r, used = swe.calc_ut(j, body, flags)
    return r, used
def ayanamsa(j):
    with _lock: return swe.get_ayanamsa_ex_ut(j, swe.FLG_SWIEPH)[1]
def lon(j, body):
    """Apparent geocentric tropical longitude and speed."""
    if body == "Ketu": l, s = lon(j, "Rahu"); return (l + 180) % 360, s
    with _lock: r, _ = _calc(j, BODIES[body], F)
    return r[0], r[3]
def hlon(j, body):
    with _lock: r, _ = _calc(j, swe.EARTH if body == "Earth" else BODIES[body], F | swe.FLG_HELCTR)
    return r[0], r[1], r[2]
def sidereal(l_trop, ay):
    s = (l_trop - ay) % 360; r = int(s // 30); n = int(s // (360 / 27)); p = int((s % (360 / 27)) // (360 / 108)) + 1
    return dict(lon=s, rashi_index=r, rashi=RASHI[r], sign=SIGNS[r], degree=s - 30 * r, nakshatra_index=n, nakshatra=NAK[n], pada=p)
STATION_SPEED = dict(Mercury=.05, Venus=.05, Mars=.03, Jupiter=.01, Saturn=.007, Uranus=.004, Neptune=.003, Pluto=.003)
def geocentric(t: dt.datetime):
    j = jd(t); ay = ayanamsa(j); out = []
    for b in GRAHAS + ["Uranus", "Neptune", "Pluto"]:
        src = "Rahu" if b == "Ketu" else b
        with _lock: e, _ = _calc(j, BODIES[src], F); q, _ = _calc(j, BODIES[src], F | swe.FLG_EQUATORIAL)
        L = (e[0] + 180) % 360 if b == "Ketu" else e[0]; ra, dec, lat = q[0], q[1], e[1]
        if b == "Ketu": ra, dec, lat = (ra + 180) % 360, -dec, -lat
        node = b in ("Rahu", "Ketu"); sp = e[3]
        motion = "Direct" if b in ("Sun", "Moon") else ("Stationary" if not node and abs(sp) < STATION_SPEED[b] else ("Retrograde" if sp < 0 else "Direct"))
        out.append(dict(body=b, sanskrit=SANSKRIT[b], tropical_lon=L, tropical_sign=SIGNS[int(L // 30)], latitude=lat, distance_au=None if node else e[2], speed=sp, ra=ra, dec=dec, motion=motion, **{"sidereal": sidereal(L, ay)}))
    return dict(time=t.astimezone(UTC).isoformat(), julian_day=j, ayanamsa=ay, ayanamsa_name="Lahiri", node="true (osculating)", bodies=out)
def heliocentric(t: dt.datetime):
    j = jd(t); out = []
    for b in HELIO:
        with _lock: r, _ = _calc(j, swe.EARTH if b == "Earth" else BODIES[b], F | swe.FLG_HELCTR)
        out.append(dict(body=b, lon=r[0], lat=r[1], distance_au=r[2], speed=r[3], period_years=PERIOD[b], inclination=INCL[b], eccentricity=ECC[b]))
    return dict(time=t.astimezone(UTC).isoformat(), julian_day=j, frame="heliocentric ecliptic of date", bodies=out)
# Mean orbital elements (JPL Solar System Dynamics, J2000)
PERIOD = dict(Mercury=0.2408467, Venus=0.61519726, Earth=1.0000174, Mars=1.8808476, Jupiter=11.862615, Saturn=29.447498, Uranus=84.016846, Neptune=164.79132, Pluto=247.92065)
INCL = dict(Mercury=7.005, Venus=3.395, Earth=0.0, Mars=1.850, Jupiter=1.304, Saturn=2.486, Uranus=0.773, Neptune=1.770, Pluto=17.14)
ECC = dict(Mercury=0.2056, Venus=0.0068, Earth=0.0167, Mars=0.0934, Jupiter=0.0484, Saturn=0.0539, Uranus=0.0473, Neptune=0.0086, Pluto=0.2488)
def drishti(t):
    """Whole-sign graha drishti in the sidereal zodiac."""
    g = {b["body"]: b["sidereal"]["rashi_index"] for b in geocentric(t)["bodies"] if b["body"] in GRAHAS}; out = []
    for a, ra in g.items():
        if a in ("Rahu", "Ketu"): continue
        for h in DRISHTI.get(a, [7]):
            tgt = (ra + h - 1) % 12
            out.append(dict(graha=a, house=h, on_rashi=RASHI[tgt], on_grahas=[b for b, rb in g.items() if rb == tgt and b != a]))
    return out
ASPECTS = dict(conjunction=0, sextile=60, square=90, trine=120, opposition=180)
def separations(t):
    b = {x["body"]: x["tropical_lon"] for x in geocentric(t)["bodies"]}; n = list(b); out = []
    for i, a in enumerate(n):
        for c in n[i + 1:]:
            s = abs(wrap(b[a] - b[c])); near = min(ASPECTS, key=lambda k: abs(s - ASPECTS[k]))
            out.append(dict(a=a, b=c, separation=s, nearest=near, orb=abs(s - ASPECTS[near])))
    return out
def cluster_arc(lons):
    """Smallest arc (degrees) containing every longitude; works on the last axis."""
    s = np.sort(np.asarray(lons) % 360, axis=-1); g = np.diff(np.concatenate([s, s[..., :1] + 360], axis=-1), axis=-1)
    return 360 - g.max(axis=-1)
def daily_table(start: dt.date, end: dt.date):
    """Positions at 12:00 UTC for each day, for the database."""
    rows = []; d = start
    while d <= end:
        j = swe.julday(d.year, d.month, d.day, 12.0); ay = ayanamsa(j)
        for b in [*BODIES, "Earth"]:
            if b == "Earth":
                h = hlon(j, "Earth"); rows.append((d, b, h[0], h[1], h[2], 0.0, 0.0, 0.0, *h, ay)); continue
            with _lock: e, _ = _calc(j, BODIES[b], F); q, _ = _calc(j, BODIES[b], F | swe.FLG_EQUATORIAL)
            h = hlon(j, b) if b not in ("Sun", "Moon", "Rahu") else (None,) * 3
            rows.append((d, b, e[0], e[1], None if b == "Rahu" else e[2], e[3], q[0], q[1], *h, ay))
        d += dt.timedelta(days=1)
    return rows
def bisect(f, a, b, tol=1 / 86400):
    fa = f(a)
    while b - a > tol:
        m = (a + b) / 2; fm = f(m)
        if (fa <= 0) == (fm <= 0): a, fa = m, fm
        else: b = m
    return (a + b) / 2
def minimise(f, a, b, tol=1 / 1440):
    g = (math.sqrt(5) - 1) / 2; c, d = b - g * (b - a), a + g * (b - a); fc, fd = f(c), f(d)
    while b - a > tol:
        if fc < fd: b, d, fd = d, c, fc; c = b - g * (b - a); fc = f(c)
        else: a, c, fc = c, d, fd; d = a + g * (b - a); fd = f(d)
    return (a + b) / 2
def eclipses(start: dt.date, end: dt.date):
    j0, j1 = swe.julday(start.year, start.month, start.day, 0), swe.julday(end.year, end.month, end.day, 0); out = []
    def kind(f, lunar):
        for n, k in ((swe.ECL_ANNULAR_TOTAL, "Hybrid"), (swe.ECL_TOTAL, "Total"), (swe.ECL_ANNULAR, "Annular"), (swe.ECL_PARTIAL, "Partial"), (swe.ECL_PENUMBRAL, "Penumbral")):
            if f & n: return k
        return "Eclipse"
    with _lock:
        j = j0
        while True:
            f, t = swe.sol_eclipse_when_glob(j, swe.FLG_SWIEPH, 0)
            if t[0] > j1: break
            out.append(("solar_eclipse", kind(f, 0), t[0], t[2], t[3])); j = t[0] + 10
        j = j0
        while True:
            f, t = swe.lun_eclipse_when(j, swe.FLG_SWIEPH, 0)
            if t[0] > j1: break
            a, b = (t[2], t[3]) if t[2] else (t[6], t[7])
            out.append(("lunar_eclipse", kind(f, 1), t[0], a, b)); j = t[0] + 10
    return sorted(out, key=lambda x: x[2])
