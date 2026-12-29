"""Stops an update that would publish bad data. The site that is already online then simply stays as it is.
python static/check.py raw <folder>  |  python static/check.py data <exported folder> [--previous <site address>]"""
import datetime as dt, json, pathlib, sys, urllib.request
NEED = {"silso_daily.csv": 2e6, "silso_monthly.csv": 5e4, "silso_smoothed.csv": 5e4, "silso_yearly.csv": 3e3, "gfz_kp.txt": 3e6, "cdaw_cme.txt": 4e6, "hek_swpc_flares.json.gz": 5e4, "donki_cme.json.gz": 5e5, "donki_gst.json.gz": 3e3}
LIMIT = dict(ssn=75, f107=10, flares=12, cme=420, speed=60, kp=10, dst=45)      # days behind today before an update is refused; providers differ in how late they publish
FLOOR = dict(solar_observations=23000, geomagnetic_indices=23000, sunspot_records=83000, solar_flare_events=96000, cme_events=53000, geomagnetic_storms=2400, kp_intervals=277000, solar_wind_measurements=455000, geomagnetic_hourly=555000, planetary_positions=302000, planetary_configurations=3300)
def main():
    mode, folder = sys.argv[1], pathlib.Path(sys.argv[2]); bad, warn = [], []
    if mode == "raw":
        for f, n in NEED.items():
            p = folder / f
            if not p.exists() or p.stat().st_size < n: bad.append(f"{f} is missing or too small")
        y = dt.datetime.now(dt.timezone.utc).year; bad += [f"flare_{k}.txt is missing" for k in range(1975, 2018) if not (folder / f"flare_{k}.txt").exists()]; bad += [f"omni2_{k}.dat is missing" for k in range(1963, y) if not (folder / f"omni2_{k}.dat").exists()]
    else:
        m = json.loads((folder / "manifest.json").read_text()); today = dt.datetime.now(dt.timezone.utc).date()
        for k, lim in LIMIT.items():
            d = (today - dt.date.fromisoformat(m["latest"][k])).days
            if d > lim: warn.append(f"{k} is {d} days old")
        for k, n in FLOOR.items():
            if m["counts"].get(k, 0) < n: bad.append(f"{k} has only {m['counts'].get(k)} rows, expected at least {n}")
        c = m["hypotheses"].get("VS-C-2026-001", {})
        if c.get("verdict") != "supported": bad.append("the equinox control was not detected, so the test method or its data are broken")
        if m["matrix"]["tests"] < 1200: bad.append("the matrix is incomplete")
        if "--previous" in sys.argv:
            try: o = json.load(urllib.request.urlopen(sys.argv[sys.argv.index("--previous") + 1].rstrip("/") + "/data/manifest.json", timeout=30))
            except Exception as e: o = None; print("no earlier version to compare with:", e)
            if o:
                for k, n in o["counts"].items():
                    if m["counts"].get(k, 0) < n * .995: bad.append(f"{k} fell from {n} to {m['counts'].get(k)} rows")
                for k, v in o["latest"].items():
                    if m["latest"][k] < v and (dt.date.fromisoformat(v) - dt.date.fromisoformat(m["latest"][k])).days > 40: bad.append(f"{k} went back from {v} to {m['latest'][k]}")
                gone = set(o["hypotheses"]) - set(m["hypotheses"])
                if gone: bad.append(f"registered hypotheses disappeared: {', '.join(sorted(gone))}. A registered hypothesis must stay.")
    for x in warn: print("::warning::" + x)
    for x in bad: print("::error::" + x)
    print("checks passed" if not bad else f"{len(bad)} problems, nothing will be published"); sys.exit(bool(bad))
main()
