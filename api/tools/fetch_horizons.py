"""Records JPL Horizons reference positions for the engine tests (apparent geocentric RA/Dec, ecliptic-of-date longitude/latitude, distance)."""
import json, re, urllib.parse, urllib.request
B = dict(Sun="10", Moon="301", Mercury="199", Venus="299", Mars="499", Jupiter="599", Saturn="699", Uranus="799", Neptune="899"); T = ["1964-10-01 00:00", "1979-12-15 06:00", "1989-03-13 02:00", "2003-10-29 12:00", "2020-12-21 18:00", "2024-05-10 16:30", "2026-12-29 18:00", "2031-06-01 00:00"]; out = []
for b, c in B.items():
    q = dict(format="json", COMMAND=f"'{c}'", OBJ_DATA="'NO'", MAKE_EPHEM="'YES'", EPHEM_TYPE="'OBSERVER'", CENTER="'500@399'", TLIST=" ".join(f"'{t}'" for t in T), QUANTITIES="'2,18,20,31'", ANG_FORMAT="'DEG'", CSV_FORMAT="'YES'", EXTRA_PREC="'YES'", TIME_TYPE="'UT'")
    r = json.load(urllib.request.urlopen("https://ssd.jpl.nasa.gov/api/horizons.api?" + urllib.parse.urlencode(q), timeout=60))["result"]; L = re.search(r"\$\$SOE\n(.*?)\$\$EOE", r, re.S)[1].strip().splitlines(); assert len(L) == len(T), r[-800:]
    H = [x.strip() for x in r[: r.index("$$SOE")].strip().splitlines()[-2].split(",")]
    for t, l in zip(T, L):
        p = [x.strip() for x in l.split(",")]; f = lambda i: None if p[i] in ("n.a.", "") else float(p[i]); out.append(dict(body=b, time=t, ra=f(3), dec=f(4), hlon=f(5), hlat=f(6), delta=f(7), lon=f(9), lat=f(10)))
    if b in ("Sun", "Mars"): print(H, L[0])
json.dump(dict(source="NASA/JPL Horizons, observer tables, centre 500@399", rows=out), open("tests/fixtures/horizons.json", "w"), indent=0); print(len(out))
