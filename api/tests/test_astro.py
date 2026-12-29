import datetime as dt, json, pathlib
import numpy as np, pytest
from app import astro as A, configs as C
U = A.UTC; arc = lambda x: abs((x + 180) % 360 - 180) * 3600; REF = json.loads((pathlib.Path(__file__).parent / "fixtures/horizons.json").read_text())["rows"]
@pytest.mark.parametrize("r", REF, ids=lambda r: f"{r['body']}-{r['time'][:10]}")
def test_against_jpl_horizons(r):
    t = dt.datetime.fromisoformat(r["time"]).replace(tzinfo=U); g = next(b for b in A.geocentric(t)["bodies"] if b["body"] == r["body"]); assert arc(g["tropical_lon"] - r["lon"]) < 1 and arc(g["latitude"] - r["lat"]) < 1 and arc(g["ra"] - r["ra"]) < 1 and abs(g["dec"] - r["dec"]) * 3600 < 1 and abs(g["distance_au"] - r["delta"]) < 2e-5
    if r["body"] not in ("Sun", "Moon"):    # Horizons gives heliocentric longitude for J2000, so precession is added
        h = next(b for b in A.heliocentric(t)["bodies"] if b["body"] == r["body"]); yrs = (t - dt.datetime(2000, 1, 1, 12, tzinfo=U)).days / 365.25; assert arc(h["lon"] - r["hlon"] - 50.29 * yrs / 3600) < (200 if r["body"] == "Mercury" else 90) and abs(h["lat"] - r["hlat"]) < .02
def at(cfg, y0, y1): return C.episodes(C.validate(cfg), dt.date(*y0), dt.date(*y1))
def near(t, *want, minutes=2): return abs((t - dt.datetime(*want, tzinfo=U)).total_seconds()) < minutes * 60
def test_great_conjunction_2020(): e = at(C.pair("Jupiter", "Saturn", orb=1), (2020, 11, 1), (2021, 2, 1)); assert len(e) == 1 and near(e[0]["peak"], 2020, 12, 21, 18, 20, minutes=3)
def test_equinox_and_ingress(): e = at(dict(kind="season", bodies=["Sun"], orb=5), (2024, 1, 1), (2024, 12, 31)); assert len(e) == 2 and near(e[0]["peak"], 2024, 3, 20, 3, 6) and near(e[1]["peak"], 2024, 9, 22, 12, 44); assert len(at(dict(kind="ingress", bodies=["Sun"], orb=1), (2024, 1, 1), (2024, 12, 31))) == 12
def test_makara_sankranti_date(): e = [x for x in at(dict(kind="ingress", bodies=["Sun"], orb=1), (2024, 1, 1), (2024, 2, 1))]; assert e[0]["detail"]["rashi"] == "Makara" and e[0]["peak"].date() in (dt.date(2024, 1, 14), dt.date(2024, 1, 15))
def test_mercury_stations_2024(): e = at(dict(kind="station", bodies=["Mercury"], orb=1), (2024, 3, 1), (2024, 5, 1)); assert [(x["peak"].date(), x["detail"]["type"]) for x in e] == [(dt.date(2024, 4, 1), "retrograde"), (dt.date(2024, 4, 25), "direct")]
def test_eclipses_2024(): e = at(dict(kind="eclipse", bodies=["Sun", "Moon"], orb=1), (2024, 1, 1), (2024, 12, 31)); assert [(x["detail"]["body"], x["detail"]["type"], str(x["peak"].date())) for x in e] == [("lunar", "Penumbral", "2024-03-25"), ("solar", "Total", "2024-04-08"), ("lunar", "Partial", "2024-09-18"), ("solar", "Annular", "2024-10-02")]
def test_retrograde_loops_split_episodes(): e = at(C.pair("Jupiter", "Saturn", orb=.1), (1980, 1, 1), (1981, 12, 31)); assert len([x for x in e if x["separation"] < .01]) == 3   # the triple conjunction of 1980-81
def test_episode_edges_sit_on_the_orb(): c = C.validate(C.pair("Mars", "Saturn", orb=8)); f = C.metric(c); e = C.episodes(c, dt.date(2024, 1, 1), dt.date(2024, 12, 31))[0]; assert abs(f(A.jd(e["start"])) - 8) < 1e-3 and abs(f(A.jd(e["end"])) - 8) < 1e-3
def test_sidereal_divisions():
    s = A.sidereal(24.0 + 0, 24.0); assert s["rashi"] == "Meṣa" and s["nakshatra"] == "Aśvinī" and s["pada"] == 1; s = A.sidereal(24 + 359.999, 24.0); assert s["rashi"] == "Mīna" and s["nakshatra"] == "Revatī" and s["pada"] == 4; assert len({(A.sidereal(i * 10 / 3 + .01, 0)["nakshatra"], A.sidereal(i * 10 / 3 + .01, 0)["pada"]) for i in range(108)}) == 108
def test_lahiri_ayanamsa(): assert abs(A.ayanamsa(A.jd(dt.datetime(2000, 1, 1, 12, tzinfo=U))) - 23.857) < .005
def test_ketu_opposes_rahu(): b = {x["body"]: x for x in A.geocentric(dt.datetime(2026, 12, 29, tzinfo=U))["bodies"]}; assert abs(arc(b["Rahu"]["tropical_lon"] - b["Ketu"]["tropical_lon"]) / 3600 - 180) < 1e-9
def test_drishti_rules(): d = A.drishti(dt.datetime(2026, 12, 29, 12, tzinfo=U)); h = lambda g: sorted(x["house"] for x in d if x["graha"] == g); assert h("Mars") == [4, 7, 8] and h("Jupiter") == [5, 7, 9] and h("Saturn") == [3, 7, 10] and h("Venus") == [7]
def test_cluster_arc_crosses_zero(): assert abs(float(A.cluster_arc([350, 5, 10])) - 20) < 1e-9 and abs(float(C._sub_arc([350, 5, 10, 180], 3)) - 20) < 1e-9
@pytest.mark.parametrize("bad", [dict(kind="x", bodies=[], orb=1), C.pair("Mars", "Mars"), C.pair("Mars", "Vulcan"), dict(kind="station", bodies=["Sun"], orb=3), dict(C.pair("Mars", "Saturn"), orb=0), dict(kind="cluster", bodies=["Sun", "Mars"], orb=20)])
def test_bad_configurations_are_refused(bad):
    with pytest.raises(ValueError): C.validate(bad)
def test_every_thread_uses_lahiri_and_the_supplied_files():
    """The library forgets its settings in a new thread. Web requests run in threads, so this once gave Fagan-Bradley values, 0.88 degrees off."""
    import datetime as dt, threading; from app import astro as A
    t = dt.datetime(2000, 1, 1, 12, tzinfo=dt.timezone.utc); out = []; th = threading.Thread(target=lambda: out.append((A.geocentric(t), A.swe.calc_ut(2451545.0, A.swe.MOON, A.F)[1]))); th.start(); th.join(); g, flags = out[0]
    assert abs(g["ayanamsa"] - 23.857) < .01 and g["ayanamsa"] == A.geocentric(t)["ayanamsa"] and flags & A.swe.FLG_SWIEPH
def test_web_answer_uses_lahiri(client):
    g = client.get("/api/planets?t=2000-01-01T12:00:00Z").json()["geocentric"]; assert abs(g["ayanamsa"] - 23.857) < .01; sun = g["bodies"][0]; assert sun["sidereal"]["rashi"] == "Dhanu" and abs(sun["sidereal"]["degree"] - 16.5) < .1
