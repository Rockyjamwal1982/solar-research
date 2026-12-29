"""Download SWPC flare events (HEK, mid-2017 on) and NASA DONKI CME/GST/FLR records. Safe to re-run."""
import sys, json, time, datetime as dt, urllib.request, urllib.parse, gzip, os
from concurrent.futures import ThreadPoolExecutor
OUT = sys.argv[1] if len(sys.argv) > 1 else "data/raw"
TODAY = dt.date.today()
def get(u):
    for i in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "VedicSiddhanta-Research/1.0"}), timeout=120) as r: return json.loads(r.read().decode() or "[]")
        except Exception as e: err = e; time.sleep(2 * (i + 1))
    raise RuntimeError(f"{u}: {err}")
def months(y, m):
    d = dt.date(y, m, 1)
    while d <= TODAY:
        n = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1); yield d, n; d = n
def hek(rng):
    a, b = rng; out = []; page = 1
    while True:
        q = dict(cmd="search", type="column", cosec=2, event_type="fl", event_starttime=f"{a}T00:00:00", event_endtime=f"{b}T00:00:00", event_coordsys="helioprojective", x1=-5000, x2=5000, y1=-5000, y2=5000, param0="FRM_NAME", op0="=", value0="SWPC", result_limit=500, page=page,
                 **{"return": "fl_goescls,event_starttime,event_peaktime,event_endtime,ar_noaanum,hgs_x,hgs_y,frm_name,kb_archivid"})
        r = get("https://www.lmsal.com/hek/her?" + urllib.parse.urlencode(q)); out += r.get("result", [])
        if not r.get("overmax"): return out
        page += 1
def donki(kind):
    def f(rng):
        a, b = rng; return get(f"https://ccmc.gsfc.nasa.gov/DONKI/WS/get/{kind}?startDate={a}&endDate={b - dt.timedelta(days=1)}") or []
    return f
def run(name, fn, y, m, w):
    p = f"{OUT}/{name}.json.gz"; old = []
    if os.path.exists(p):
        if not os.environ.get("REFRESH"): return
        c = (TODAY.replace(day=1) - dt.timedelta(days=62)).replace(day=1); key = "event_starttime" if name.startswith("hek") else "startTime"      # only the last three months are fetched again
        old = [r for r in json.load(gzip.open(p, "rt")) if r[key][:10] < str(c)]; y, m = c.year, c.month
    with ThreadPoolExecutor(w) as ex: rows = old + [r for part in ex.map(fn, list(months(y, m))) for r in part]
    with gzip.open(p + ".tmp", "wt") as f: json.dump(rows, f)
    os.replace(p + ".tmp", p)
    print(name, len(rows), flush=True)
run("hek_swpc_flares", hek, 2017, 6, 5)
for k in ("GST", "CME"): run(f"donki_{k.lower()}", donki(k), 2010, 4, 4)
