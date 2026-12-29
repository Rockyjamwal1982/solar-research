"""Asks the real server code a set of questions and saves the answers, so the browser version can be checked against them.
python -m tools.parity_cases <file>"""
import json, os, sys, urllib.request
for k in ("RATE", "HEAVY"): os.environ.setdefault(f"VSO_{k}_LIMIT_PER_MINUTE", "1000000")
from fastapi.testclient import TestClient
from app.main import app
from app import live as L
G = ["/meta", "/cycles", "/sunspots?series=monthly&start=2019-12-01&end=2026-12-01", "/sunspots?series=daily&start=1999-12-20&end=2000-02-10", "/sunspots?series=yearly&start=1749-01-01&end=2020-01-01", "/sunspots?series=smoothed&start=2019-12-01&end=2026-12-01",
     "/series?vars=ssn,f107_adj,kp&step=month&start=2019-12-01&end=2026-12-15", "/series?vars=flares,cme,f_x,speed&step=year&start=1974-03-01&end=2020-06-30", "/series?vars=ssn,kp,dst&start=2003-10-20&end=2003-11-10", "/series?vars=flares_mx,storm&step=month&start=1989-01-01&end=1990-12-31",
     *[f"/flares?start={a}&end={b}&min_class={c}&sort={s}&limit=25&offset={o}" for a, b, c, s, o in (("2024-01-01", "2024-12-31", "M", "time", 0), ("2024-01-01", "2024-12-31", "M", "flux", 25), ("1975-09-01", "2026-12-01", "X", "flux", 0), ("2003-10-01", "2003-11-30", "C", "flux", 50), ("1991-06-01", "1991-06-30", "B", "time", 100))], "/flares?start=2024-05-01&end=2024-05-31&min_class=C&region=13664&limit=25", "/flares/stats", "/flares/cme-association",
     *[f"/cmes?catalogue={k}&start={a}&end={b}&min_speed={v}&sort={s}&limit=25&offset={o}" for k, a, b, v, s, o in (("CDAW", "2024-01-01", "2025-01-01", 0, "time", 0), ("CDAW", "1996-01-01", "2026-12-01", 2000, "speed", 0), ("DONKI", "2024-05-01", "2024-05-31", 500, "speed", 0), ("DONKI", "2024-05-01", "2024-05-31", 0, "time", 25))], "/cmes/stats",
     "/solar-wind?start=2024-05-09T00:00:00Z&end=2024-05-14T00:00:00Z", "/solar-wind?start=1989-03-11T00:00:00Z&end=1989-03-16T00:00:00Z", "/solar-wind?start=2003-06-01T00:00:00Z&end=2004-05-01T00:00:00Z", "/solar-wind?start=2023-12-28T00:00:00Z&end=2024-01-04T00:00:00Z",
     *[f"/storms?min_g={g}&sort={s}&limit=25&offset={o}" for g, s, o in ((4, "time", 0), (5, "dst", 0), (1, "time", 2400))], "/configurations?start=2026-11-30&end=2027-12-30&limit=400", "/configurations?start=1980-01-01&end=1990-01-01&key=mars_saturn_conj&limit=400", "/timeline?start=2023-01-01&end=2024-12-31&limit=6000", "/timeline?start=1964-01-01&end=2032-01-01&types=eclipse&limit=100",
     *[f"/planets?t={t}" for t in ("2026-12-30T00:59:00Z", "1800-01-02T03:04:00Z", "1957-08-15T18:30:00Z", "2399-12-30T23:00:00Z")], "/planets/orbits?t=2026-12-30T12:00:00Z", "/planets/ephemeris?body=Mars&start=2025-12-30&end=2027-12-30", "/planets/ephemeris?body=Mercury&start=1999-01-01&end=1999-12-31"]
CFG = [dict(kind="aspect", bodies=["Mars", "Saturn"], aspect="conjunction", orb=5, centre="geo"), dict(kind="aspect", bodies=["Moon", "Jupiter"], aspect="conjunction", orb=3, centre="geo"), dict(kind="aspect", bodies=["Venus", "Jupiter"], aspect="opposition", orb=4, centre="helio"), dict(kind="cluster", bodies=["Venus", "Mars", "Jupiter", "Saturn"], orb=40, centre="geo", count=3), dict(kind="station", bodies=["Venus"], orb=4, centre="geo"), dict(kind="ingress", bodies=["Jupiter"], orb=3, centre="geo", zodiac="sidereal"), dict(kind="eclipse", bodies=["Sun", "Moon"], orb=1.5, centre="geo"), dict(kind="aspect", bodies=["Rahu", "Jupiter"], aspect="conjunction", orb=6, centre="geo")]
P = [("/configurations/search", dict(config=c)) for c in CFG] + [("/history/compare", dict(config=CFG[0], pad_days=0)), ("/history/compare", dict(config=CFG[4], pad_days=3))] + [("/lab", b) for b in (
     dict(method="event", variable="dst_min", config=CFG[0], window="7d", control="cycle_phase"), dict(method="event", variable="kp", config=CFG[5], window="same", control="local", start="1990-01-01", end="2020-12-31"), dict(method="event", variable="flares_x", config=CFG[3], window="14d", control="none"), dict(method="regression", variable="kp", config=CFG[0], window="same", family="ols", control="cycle_phase"), dict(method="regression", variable="flares_mx", config=CFG[4], window="same", family="nbinom", control="cycle_phase"), dict(method="regression", variable="cme", config=CFG[0], window="same", family="poisson", control="cycle_phase"),
     dict(method="correlation", variable="ssn", variable2="f107", control="none"), dict(method="correlation", variable="speed", variable2="kp", control="cycle_phase"), dict(method="cross", variable="flares_mx", variable2="kp", max_lag=30, control="cycle_phase"), dict(method="circular", variable="ssn", body="Mars", control="cycle_phase"), dict(method="circular", variable="kp", body="Ketu", control="local"), dict(method="series", variable="ssn", control="none"), dict(method="series", variable="speed", control="cycle_phase"), dict(method="anomaly", variable="dst", control="cycle_phase"),
     dict(method="correlation", variable="ssn", variable2="ssn", control="none"))]
def main(f):
    o = dict(get=[], post=[], feeds={}, tables=[])
    with TestClient(app, headers={"X-VSO": "1"}) as c:
        for p in G: r = c.get("/api" + p); r.raise_for_status(); o["get"].append([p, r.json()])
        for p, b in P: r = c.post("/api" + p, json=b); o["post"].append([p, b, r.json() if r.status_code == 200 else dict(error=r.json()["detail"])])
        for t, a, b in (("solar_flare_events", "2024-12-20", "2025-01-10"), ("cme_events", "2024-05-01", "2024-05-20"), ("planetary_positions", "1999-12-30", "2000-01-02"), ("geomagnetic_storms", "2003-01-01", "2004-12-31")): o["tables"].append([t, a, b, c.get(f"/api/repository/{t}.csv?start={a}&end={b}").text])
    for k, (u, fn) in L.FEEDS.items():
        if u in ("donki", "eisn"): continue
        try: raw = json.load(urllib.request.urlopen(L.B + u, timeout=60)); o["feeds"][k] = [raw, fn(raw)]
        except Exception as e: print("feed skipped", k, e)
    json.dump(o, open(f, "w")); print(len(o["get"]), "reads,", len(o["post"]), "calculations,", len(o["feeds"]), "feeds")
if __name__ == "__main__": main(sys.argv[1])
