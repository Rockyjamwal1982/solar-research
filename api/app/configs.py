"""Planetary configuration engine: finds when any configuration forms, peaks and ends."""
import datetime as dt, json, hashlib
from functools import lru_cache
import numpy as np
from . import astro as A
ASPECT = A.ASPECTS
SLOW = ["Sun", "Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune", "Pluto", "Rahu"]
def pair(a, b, aspect="conjunction", orb=8.0, centre="geo"): return dict(kind="aspect", bodies=[a, b], aspect=aspect, orb=orb, centre=centre)
STANDARD = {
 "sun_mercury_conj": ("Sun–Mercury conjunction", pair("Sun", "Mercury", orb=5)),
 "sun_venus_conj": ("Sun–Venus conjunction", pair("Sun", "Venus", orb=5)),
 "sun_mars_conj": ("Sun–Mars conjunction", pair("Sun", "Mars", orb=8)),
 "mars_saturn_conj": ("Mars–Saturn conjunction", pair("Mars", "Saturn", orb=8)),
 "jupiter_saturn_conj": ("Jupiter–Saturn conjunction", pair("Jupiter", "Saturn", orb=8)),
 "sun_jupiter_opp": ("Sun–Jupiter opposition", pair("Sun", "Jupiter", "opposition", 8)),
 "sun_saturn_opp": ("Sun–Saturn opposition", pair("Sun", "Saturn", "opposition", 8)),
 "mars_saturn_opp": ("Mars–Saturn opposition", pair("Mars", "Saturn", "opposition", 8)),
 "mars_saturn_square": ("Mars–Saturn square", pair("Mars", "Saturn", "square", 6)),
 "mars_saturn_trine": ("Mars–Saturn trine", pair("Mars", "Saturn", "trine", 6)),
 "sun_mars_square": ("Sun–Mars square", pair("Sun", "Mars", "square", 6)),
 "sun_jupiter_trine": ("Sun–Jupiter trine", pair("Sun", "Jupiter", "trine", 6)),
 "sun_jupiter_sextile": ("Sun–Jupiter sextile", pair("Sun", "Jupiter", "sextile", 6)),
 "cluster5": ("Clustering: five of six grahas (Sun to Saturn, without the Moon) within 45°", dict(kind="cluster", bodies=["Sun", "Mercury", "Venus", "Mars", "Jupiter", "Saturn"], count=5, orb=45, centre="geo")),
 "helio_align_vej": ("Venus–Earth–Jupiter heliocentric alignment", dict(kind="alignment", bodies=["Venus", "Earth", "Jupiter"], orb=10, centre="helio")),
 "mercury_station": ("Mercury stations (±3 days)", dict(kind="station", bodies=["Mercury"], orb=3)),
 "mars_station": ("Mars stations (±5 days)", dict(kind="station", bodies=["Mars"], orb=5)),
 "jupiter_station": ("Jupiter stations (±5 days)", dict(kind="station", bodies=["Jupiter"], orb=5)),
 "saturn_station": ("Saturn stations (±5 days)", dict(kind="station", bodies=["Saturn"], orb=5)),
 "solar_ingress": ("Solar ingress, sidereal saṅkrānti (±1 day)", dict(kind="ingress", bodies=["Sun"], orb=1, zodiac="sidereal")),
 "eclipse_window": ("Eclipse periods, solar and lunar (±3 days)", dict(kind="eclipse", bodies=["Sun", "Moon"], orb=3)),
 "equinox": ("Equinox seasons (±15 days)", dict(kind="season", bodies=["Sun"], orb=15)),
}
def validate(c):
    k = c.get("kind"); b = c.get("bodies") or []; orb = float(c.get("orb", 0)); centre = c.get("centre", "geo")
    if k not in ("aspect", "cluster", "alignment", "station", "ingress", "eclipse", "season"): raise ValueError("Unknown configuration kind")
    ok = A.HELIO if centre == "helio" else [*A.BODIES, "Ketu"]
    if k in ("aspect", "cluster", "alignment") and (any(x not in ok for x in b) or len(set(b)) != len(b)): raise ValueError(f"Bodies must be different and one of: {', '.join(ok)}")
    if k == "aspect" and (len(b) != 2 or c.get("aspect") not in ASPECT): raise ValueError("An aspect needs two bodies and a known aspect")
    if k in ("cluster", "alignment") and not 3 <= len(b) <= 9: raise ValueError("A cluster or alignment needs 3 to 9 bodies")
    if k in ("station", "ingress") and (len(b) != 1 or b[0] not in A.BODIES): raise ValueError("Choose one body")
    if k == "station" and b[0] not in A.STATION_SPEED: raise ValueError("The Sun, Moon and nodes have no retrograde stations")
    if not 0 < orb <= (90 if k == "cluster" else 30): raise ValueError("Orb is out of range")
    out = dict(kind=k, bodies=list(b), orb=orb, centre=centre)
    if k == "aspect": out["aspect"] = c["aspect"]
    if k == "cluster":
        n = int(c.get("count") or len(b))
        if not 3 <= n <= len(b): raise ValueError("Count must be between 3 and the number of bodies")
        out["count"] = n
    if k == "ingress": out["zodiac"] = "tropical" if c.get("zodiac") == "tropical" else "sidereal"
    return out
def label(c):
    b = "–".join(c["bodies"]); k = c["kind"]; h = " (heliocentric)" if c.get("centre") == "helio" else ""
    return {"aspect": f"{b} {c.get('aspect','')}{h}, orb {c['orb']:g}°", "cluster": f"{c.get('count')} of {b} within {c['orb']:g}°{h}", "alignment": f"{b} alignment{h}, orb {c['orb']:g}°",
            "station": f"{b} stations ±{c['orb']:g} d", "ingress": f"{b} {c.get('zodiac','')} ingress ±{c['orb']:g} d", "eclipse": f"Eclipses ±{c['orb']:g} d", "season": f"Equinox seasons ±{c['orb']:g} d"}[k]
def _L(c): return (lambda j, b: A.hlon(j, b)[0]) if c.get("centre") == "helio" else (lambda j, b: A.lon(j, b)[0])
def _sub_arc(L, n):
    """Smallest arc holding any n of the longitudes (last axis)."""
    s = np.sort(np.asarray(L) % 360, axis=-1); m = s.shape[-1]; e = np.concatenate([s, s + 360], axis=-1)
    return np.min(np.stack([e[..., i + n - 1] - e[..., i] for i in range(m)], -1), -1)
def metric(c):
    """Distance from exactness in degrees; the configuration holds while metric <= orb."""
    L, b = _L(c), c["bodies"]
    if c["kind"] == "aspect": ang = ASPECT[c["aspect"]]; return lambda j: abs(abs(A.wrap(L(j, b[0]) - L(j, b[1]))) - ang)
    if c["kind"] == "cluster": return lambda j: float(_sub_arc([L(j, x) for x in b], c["count"]))
    if c["kind"] == "alignment": return lambda j: float(A.cluster_arc([(L(j, x) * 2) % 360 for x in b]) / 2)
def _from_table(c, P):
    """Same metric, vectorised over the daily table. P[body] -> array."""
    b = c["bodies"]
    if c["kind"] == "aspect": return np.abs(np.abs(A.wrap(P[b[0]] - P[b[1]])) - ASPECT[c["aspect"]])
    X = np.stack([P[x] for x in b], -1)
    return _sub_arc(X, c["count"]) if c["kind"] == "cluster" else A.cluster_arc((X * 2) % 360) / 2
def episodes(c, start: dt.date, end: dt.date, table=None):
    """List of dicts(start, end, peak, separation, truncated) as datetimes in UTC."""
    j0 = A.swe.julday(start.year, start.month, start.day, 12.0); n = (end - start).days + 1; J = j0 + np.arange(n); k = c["kind"]; W = c["orb"]
    def pt(j, sep=None, det=None): return dict(start=A.from_jd(j - W), end=A.from_jd(j + W), peak=A.from_jd(j), separation=sep, detail=det)
    if k == "eclipse":
        return [pt(e[2], None, dict(type=e[1], body=e[0].split("_")[0])) for e in A.eclipses(start, end)]
    if k in ("ingress", "season", "station"):
        b = c["bodies"][0]
        if k == "station": val = lambda j: A.lon(j, b)[1]; cells = None
        else:
            sid = k == "ingress" and c.get("zodiac") == "sidereal"; val = lambda j: (A.lon(j, b)[0] - (A.ayanamsa(j) if sid else 0)) % 360
            cells = 30 if k == "ingress" else 180
        v = np.array([val(j) for j in J]) if table is None or k != "station" else table["speed"][b]; out = []
        for i in range(n - 1):
            if cells is None:
                if (v[i] < 0) != (v[i + 1] < 0): out.append(pt(A.bisect(val, J[i], J[i + 1]), None, dict(type="retrograde" if v[i + 1] < 0 else "direct")))
            elif int(v[i] // cells) != int(v[i + 1] // cells):
                fwd = A.wrap(v[i + 1] - v[i]) > 0; edge = (int(v[i + 1] // cells) if fwd else int(v[i] // cells)) * cells
                j = A.bisect(lambda x: A.wrap(val(x) - edge), J[i], J[i + 1])
                z = int(edge // 30) if fwd else (int(edge // 30) - 1) % 12
                out.append(pt(j, None, dict(sign=A.SIGNS[z], rashi=A.RASHI[z] if k == "ingress" and c.get("zodiac") == "sidereal" else None, type="ingress" if k == "ingress" else ("March" if edge == 0 else "September"))))
        return out
    f = metric(c); step = 1.0
    if "Moon" in c["bodies"]: J = j0 + np.arange(0, n, 1 / 12); step = 1 / 12; m = np.array([f(j) for j in J])
    elif table is not None: m = _from_table(c, table["hlon"] if c.get("centre") == "helio" else table["lon"])
    else: m = np.array([f(j) for j in J])
    inside = m <= W
    # catch passes shorter than one step: local minima just outside the orb
    out = []; i = 0; N = len(J)
    lows = [q for q in range(1, N - 1) if not inside[q] and m[q] <= m[q - 1] and m[q] <= m[q + 1] and m[q] < W + 3 * step * 2]
    for q in lows:
        jm = A.minimise(f, J[q - 1], J[q + 1])
        if f(jm) <= W: out.append(dict(start=A.from_jd(A.bisect(lambda x: f(x) - W, J[q - 1], jm)), end=A.from_jd(A.bisect(lambda x: f(x) - W, jm, J[q + 1])), peak=A.from_jd(jm), separation=float(f(jm)), detail=None))
    while i < N:
        if not inside[i]: i += 1; continue
        e = i
        while e + 1 < N and inside[e + 1]: e += 1
        a = A.bisect(lambda x: f(x) - W, J[i - 1], J[i]) if i > 0 else J[i]; b = A.bisect(lambda x: f(x) - W, J[e], J[e + 1]) if e + 1 < N else J[e]
        q = i + int(np.argmin(m[i:e + 1])); jm = A.minimise(f, max(a, J[max(q - 1, 0)]), min(b, J[min(q + 1, N - 1)])) if b > a else a
        out.append(dict(start=A.from_jd(a), end=A.from_jd(b), peak=A.from_jd(jm), separation=float(f(jm)), detail=dict(truncated=True) if i == 0 or e == N - 1 else None)); i = e + 1
    return sorted(out, key=lambda x: x["peak"])
def mask(eps, dates):
    """Boolean daily mask: a UTC day counts when noon falls in the window, or the peak is on that day."""
    m = np.zeros(len(dates), bool); d0 = dates[0]
    for e in eps:
        a = (e["start"] - dt.datetime(d0.year, d0.month, d0.day, 12, tzinfo=A.UTC)) / dt.timedelta(days=1); b = (e["end"] - dt.datetime(d0.year, d0.month, d0.day, 12, tzinfo=A.UTC)) / dt.timedelta(days=1)
        i, k = max(0, int(np.ceil(a))), min(len(m) - 1, int(np.floor(b)))
        if k >= i: m[i:k + 1] = True
        p = (e["peak"].date() - d0).days
        if 0 <= p < len(m): m[p] = True
    return m
def key(c): return hashlib.sha256(json.dumps(c, sort_keys=True).encode()).hexdigest()[:16]
