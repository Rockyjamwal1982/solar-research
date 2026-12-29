"""Tests need a PostgreSQL database. Set VSO_TEST_DATABASE_URL; its public schema is wiped and rebuilt with invented test numbers."""
import datetime as dt, os, pathlib, subprocess, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parents[1]; URL = os.environ.get("VSO_TEST_DATABASE_URL", "postgresql+psycopg://vso:vso@localhost:5433/vso_test")
if "test" not in URL.rsplit("/", 1)[-1]: raise SystemExit("The test database name must contain 'test'")
os.environ.update(VSO_DATABASE_URL=URL, VSO_COOKIE_SECURE="false", VSO_DATA_DIR=tempfile.mkdtemp(), VSO_WP_SSO_SECRET="t" * 40, VSO_HEAVY_LIMIT_PER_MINUTE="500", VSO_RATE_LIMIT_PER_MINUTE="5000"); sys.path.insert(0, str(ROOT))
import numpy as np, pytest
from sqlalchemy import text
@pytest.fixture(scope="session")
def database():
    from app.db import engine
    with engine.begin() as c: c.execute(text("drop schema public cascade")); c.execute(text("create schema public"))
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, check=True, env=os.environ)
    from app import ingest, models as m; from app.db import Session; from app.seed import seed; import pandas as pd
    ingest.seed_sources(); rng = np.random.default_rng(4); days = pd.date_range("1996-08-01", "2024-12-31").date; n = len(days); ph = np.array([ingest.phase_of(d) for d in days]); base = 90 * np.sin(np.pi * ph) ** 2 + 10; ssn = np.clip(base + rng.normal(0, 15, n), 0, None)
    with ingest.run("daily") as r:
        r.db.execute(text("select 1")); pr = rng.poisson(base / 60); O = pd.DataFrame(dict(date=days, ssn=ssn, ssn_smoothed=base, f107_obs=60 + ssn, f107_adj=60 + ssn, flares_c=rng.poisson(base / 20), flares_m=pr, flares_x=0, flares_m_h=pr, flares_x_h=0, cme_count=rng.poisson(3, n), cme_fast=0, cycle=[ingest.cycle_of(d) for d in days], cycle_phase=ph, provisional=False)); O.loc[100:140, "cme_count"] = None; O["cme_count"] = O.cme_count.astype(object).where(O.cme_count.notna(), None)
        ingest.replace_table(r.db, m.SolarObservation, O); kp = np.clip(2 + .4 * np.cos(4 * np.pi * (np.array([d.timetuple().tm_yday for d in days]) - 80) / 365.25) + rng.normal(0, .6, n), 0, 9); ingest.replace_table(r.db, m.GeomagneticIndex, pd.DataFrame(dict(date=days, kp_mean=kp, kp_max=kp + 1, ap=kp * 4, dst_mean=-10 * kp, dst_min=-15 * kp, ae_mean=100 * kp, ae_max=200 * kp, sw_speed=400 + 20 * kp, sw_density=5., bz_mean=0., bz_min=-3., by_mean=0., bt_mean=5., sw_hours=24, g_level=0)))
        sm = pd.DataFrame(dict(series="smoothed", date=[d for d in days if d.day == 1], value=[b for d, b in zip(days, base) if d.day == 1], std=None, n_obs=None, provisional=False, source_id="silso")); mo = sm.assign(series="monthly"); pre = pd.DataFrame(dict(series=["smoothed", "monthly"] * 4, date=[dt.date(1965, 1, 1)] * 2 + [dt.date(1977, 1, 1)] * 2 + [dt.date(1987, 1, 1)] * 2 + [dt.date(1990, 1, 1)] * 2, value=100., std=None, n_obs=None, provisional=False, source_id="silso")); ingest.replace_table(r.db, m.SunspotRecord, pd.concat([sm, mo, pre]))
        for y in (1965, 1977, 1987): r.db.add(m.SolarObservation(date=dt.date(y, 1, 1), ssn=50, cycle=ingest.cycle_of(dt.date(y, 1, 1)), cycle_phase=.1, provisional=False))
        r.db.add(m.SolarFlareEvent(peak_time=dt.datetime(2024, 5, 10, 6, 54, tzinfo=dt.timezone.utc), goes_class="X3.9", letter="X", flux=3.9e-4, flux_h=2.73e-4, letter_h="X", region=13664, source_id="hek_swpc", raw="test")); r.db.add(m.GeomagneticStorm(start=dt.datetime(2024, 5, 10, 15, tzinfo=dt.timezone.utc), end=dt.datetime(2024, 5, 13, tzinfo=dt.timezone.utc), peak_time=dt.datetime(2024, 5, 11, tzinfo=dt.timezone.utc), kp_max=9, ap_max=400, g_level=5, dst_min=-406, cycle=25))
    ingest.job_planets(dt.date(1965, 1, 1), dt.date(2026, 12, 31)); ingest.job_configs(); seed(); return engine
@pytest.fixture(scope="session")
def users(database):
    from app.security import create_user
    for r in ("admin", "principal", "researcher", "analyst", "viewer"): create_user(f"{r}@test.org", r.title(), r, "correct horse battery")
@pytest.fixture
def client(users):
    from fastapi.testclient import TestClient; from app.main import app
    return TestClient(app, headers={"X-VSO": "1"})
@pytest.fixture
def as_role(client):
    def f(role): client.cookies.clear(); r = client.post("/api/auth/login", json=dict(email=f"{role}@test.org", password="correct horse battery")); assert r.status_code == 200, r.text; return client
    return f
