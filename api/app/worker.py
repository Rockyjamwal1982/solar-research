"""Background updates: live feeds every 10 minutes, archives once a day, statistics after each archive update."""
import datetime as dt, logging, os, subprocess, sys, time, pathlib
from sqlalchemy import text
from .config import settings, ROOT
from .db import engine
log = logging.getLogger("worker")
def update_archives():
    with engine.connect() as c:
        if not c.execute(text("select pg_try_advisory_lock(727002)")).scalar(): log.info("another update is running"); return
        try:
            from .ingest import run_all; from .hypotheses import evaluate_all
            raw = pathlib.Path(settings.data_dir) / "raw"; raw.mkdir(parents=True, exist_ok=True); y = dt.date.today().year; e = {**os.environ}
            for f in ("silso_daily.csv", "silso_monthly.csv", "silso_smoothed.csv", "silso_yearly.csv", "gfz_kp.txt", "cdaw_cme.txt", f"omni2_{y}.dat", f"omni2_{y-1}.dat"): p = raw / f; p.exists() and p.rename(raw / (f + ".prev"))
            subprocess.run(["bash", str(ROOT / "fetch_archives.sh"), str(raw)], env=e, timeout=3600)
            for p in raw.glob("*.prev"):      # a failed download falls back to the last good file
                t = raw / p.name[:-5]; p.unlink() if t.exists() else p.rename(t)
            subprocess.run([sys.executable, str(ROOT / "fetch_hek_donki.py"), str(raw)], env={**e, "REFRESH": "1"}, timeout=3600)
            have = c.execute(text("select count(*) from planetary_positions")).scalar(); run_all(["sources", "sunspots", "flares", "cmes", "geomag", "solar_wind", "daily"] + (["planets", "configs"] if not have else []) + ["timeline"]); evaluate_all()
        finally: c.execute(text("select pg_advisory_unlock(727002)"))
def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"); logging.getLogger("httpx").setLevel(logging.WARNING)
    from .live import refresh; from .seed import seed
    try: seed()
    except Exception: log.exception("seed")
    with engine.connect() as c: empty = not c.execute(text("select count(*) from solar_observations")).scalar()
    last = None if empty else dt.datetime.now(dt.timezone.utc).date(); heartbeat = pathlib.Path("/tmp/worker_alive")
    while True:
        heartbeat.touch(); now = dt.datetime.now(dt.timezone.utc)
        try: refresh()
        except Exception: log.exception("live")
        if last is None or (now.date() != last and now.hour >= 3):
            try: update_archives()
            except Exception: log.exception("archives")
            with engine.connect() as c: last = now.date() if c.execute(text("select count(*) from solar_observations")).scalar() else None      # an empty database tries again in ten minutes
        time.sleep(600)
if __name__ == "__main__": main()
