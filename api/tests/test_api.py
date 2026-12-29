import io, json, time
import jwt, pytest
from sqlalchemy import text
PUBLIC = "health meta overview live series?vars=ssn,kp&start=2010-01-01&end=2010-03-01 sunspots flares flares/stats cmes cmes/stats storms cycles planets planets/orbits configurations timeline hypotheses classical sources repository reports".split()
CFG = dict(kind="aspect", bodies=["Mars", "Saturn"], aspect="conjunction", orb=8)
@pytest.mark.parametrize("p", PUBLIC)
def test_public_reads(client, p): r = client.get("/api/" + p); assert r.status_code == 200, r.text
def test_schema_matches_migrations(database):
    from alembic.autogenerate import compare_metadata; from alembic.migration import MigrationContext; from app.db import Base; import app.models
    with database.connect() as c: d = compare_metadata(MigrationContext.configure(c), Base.metadata); assert d == [], d
def test_required_tables(database):
    with database.connect() as c: t = {x[0] for x in c.execute(text("select tablename from pg_tables where schemaname='public'"))}
    assert {"solar_observations", "sunspot_records", "solar_flare_events", "cme_events", "solar_wind_measurements", "geomagnetic_indices", "planetary_positions", "planetary_configurations", "classical_indicators", "research_hypotheses", "statistical_results", "historical_events", "data_sources", "research_reports", "research_users", "audit_logs"} <= t
def test_missing_is_null_in_api(client): r = client.get("/api/series?vars=cme&start=1996-11-01&end=1996-12-30").json()["values"]["cme"]; assert None in r and any(x is not None for x in r)
def test_bad_input_is_explained(client):
    assert client.get("/api/series?vars=nope").status_code == 422 and client.get("/api/planets?t=yesterday").status_code == 422 and client.get("/api/planets?t=0900-01-01T00:00:00Z").status_code == 422; r = client.post("/api/lab", json=dict(method="event", variable="kp", config=dict(CFG, bodies=["Mars", "Mars"]))); assert r.status_code == 422 and "different" in r.json()["detail"]
@pytest.mark.parametrize("b", [dict(method="event", variable="kp", config=CFG), dict(method="regression", variable="flares_mx", config=CFG, family="poisson"), dict(method="correlation", variable="ssn", variable2="f107"), dict(method="cross", variable="ssn", variable2="kp", max_lag=20), dict(method="series", variable="ssn"), dict(method="anomaly", variable="kp"), dict(method="circular", variable="kp", body="Sun")], ids=lambda b: b["method"])
def test_every_lab_method(client, b): r = client.post("/api/lab", json=b); assert r.status_code == 200, r.text; json.dumps(r.json(), allow_nan=False)
def test_control_hypothesis_is_detected(database):
    from app.hypotheses import test as run; from app.configs import STANDARD; assert run(STANDARD["equinox"][1], "kp", "same")["p"] < .001
def test_history(client): r = client.post("/api/history/compare", json=dict(config=CFG)).json(); assert len(r["matches"]) > 10 and len(r["tests"]) == 7 and all(0 <= c <= 1 for x in r["matches"] for c in x["coverage"].values())
def test_storm_association(client): i = client.get("/api/storms").json()["items"][0]["id"]; r = client.get(f"/api/storms/{i}/association").json(); assert r["flares"][0]["goes_class"] == "X3.9"
# --- accounts and roles ---
def test_guests_cannot_write(client):
    for p, b in (("/api/reports", dict(title="Test report", start="2020-01-01", end="2020-12-31")), ("/api/hypotheses", {}), ("/api/classical", {}), ("/api/admin/users", {}), ("/api/admin/refresh/live", {})): assert client.post(p, json=b).status_code in (401, 422), p
    assert client.get("/api/admin/audit").status_code == 401 and client.post("/api/lab", json=dict(method="event", variable="kp", config=CFG, save=True)).status_code == 401
def test_cross_site_posts_are_blocked(client): assert client.post("/api/auth/login", json=dict(email="a", password="b"), headers={"X-VSO": ""}).status_code == 403
def test_wrong_password_is_generic(client): a = client.post("/api/auth/login", json=dict(email="admin@test.org", password="x")); b = client.post("/api/auth/login", json=dict(email="nobody@test.org", password="x")); assert a.status_code == b.status_code == 401 and a.json() == b.json()
def test_cookie_and_logout(as_role):
    c = as_role("viewer"); r = c.post("/api/auth/login", json=dict(email="viewer@test.org", password="correct horse battery")); h = r.headers["set-cookie"].lower(); assert "httponly" in h and "samesite=lax" in h and "password" not in r.text.replace("must_change_password", ""); assert c.get("/api/auth/me").json()["user"]["role"] == "viewer"; c.post("/api/auth/logout"); assert c.get("/api/auth/me").json()["user"] is None
H = dict(title="Kp differs at Mars stations", statement="Kp differs while Mars is stationary.", config=dict(kind="station", bodies=["Mars"], orb=5), variable="kp")
@pytest.mark.parametrize("role,save,hyp,users,audit", [("viewer", 403, 403, 403, 403), ("analyst", 200, 403, 403, 403), ("researcher", 200, 201, 403, 403), ("principal", 200, 201, 200, 403), ("admin", 200, 201, 200, 200)])
def test_role_matrix(as_role, role, save, hyp, users, audit): c = as_role(role); assert c.post("/api/lab", json=dict(method="event", variable="kp", config=CFG, save=True)).status_code == save and c.post("/api/hypotheses", json=H).status_code == hyp and c.get("/api/admin/users").status_code == users and c.get("/api/admin/audit").status_code == audit
def test_hypothesis_flow(as_role):
    c = as_role("researcher"); a = c.post("/api/hypotheses", json=H).json(); r = c.post(f"/api/hypotheses/{a['id']}/test").json(); assert r["result"]["p"] is not None and r["verdict"] in ("not_supported", "suggestive", "supported") and r["p_adjusted"] >= r["result"]["p"] - 1e-9; assert c.post("/api/hypotheses", json=dict(H, config=CFG)).json()["code"] > a["code"]
def test_classical_needs_a_source(as_role):
    c = as_role("researcher"); b = dict(text="Test text", chapter="1", verse="1", topic="Test", interpretation="Test", testability="context", source_ref="Edition X, page 1"); assert c.post("/api/classical", json={**b, "source_ref": ""}).status_code == 422 and c.post("/api/classical", json={**b, "translation": "x"}).status_code == 422; r = c.post("/api/classical", json=b); assert r.status_code == 201 and r.json()["verification"] == "unverified" and c.post(f"/api/classical/{r.json()['id']}/verify", json=dict(verification="scholar_verified", note="checked")).status_code == 403; assert as_role("principal").post(f"/api/classical/{r.json()['id']}/verify", json=dict(verification="scholar_verified", note="checked")).status_code == 200
def test_admin_manages_users(as_role):
    c = as_role("admin"); assert c.post("/api/admin/users", json=dict(email="new@test.org", name="New", role="analyst", password="short")).status_code == 422; r = c.post("/api/admin/users", json=dict(email="new@test.org", name="New", role="analyst", password="temporary password 1")); assert r.status_code == 201 and "password_hash" not in r.json() and c.post("/api/admin/users", json=dict(email="NEW@test.org", name="New", role="analyst", password="temporary password 1")).status_code == 409
    me = c.get("/api/auth/me").json()["user"]["id"]; assert c.patch(f"/api/admin/users/{me}", json=dict(role="viewer")).status_code == 409      # the last administrator stays
    c.cookies.clear(); assert c.post("/api/auth/login", json=dict(email="new@test.org", password="temporary password 1")).json()["must_change_password"]; assert c.get("/api/lab/saved").status_code == 403; assert c.post("/api/auth/password", json=dict(current="temporary password 1", new="my own long password")).status_code == 200 and c.get("/api/lab/saved").status_code == 200
    as_role("admin").patch(f"/api/admin/users/{r.json()['id']}", json=dict(active=False)); c.cookies.clear(); assert c.post("/api/auth/login", json=dict(email="new@test.org", password="my own long password")).status_code == 401
def test_wordpress_sso(client):
    from app.config import PROJECT, settings; t = int(time.time()); p = dict(iss=settings.wp_sso_issuer, aud=PROJECT["id"], sub="77", email="wp@test.org", name="WP", iat=t, exp=t + 60, role="admin"); s = lambda **k: jwt.encode({**p, **k}, settings.wp_sso_secret, "HS256"); go = lambda x: client.post("/api/auth/wordpress", json=dict(token=x)); r = go(s()); assert r.status_code == 200 and r.json()["role"] == "viewer"; assert go(s(exp=t - 5)).status_code == 401 and go(s(exp=t + 9999)).status_code == 401 and go(s(aud="x")).status_code == 401 and go(jwt.encode(p, "z" * 40, "HS256")).status_code == 401 and go(jwt.encode(p, None, "none")).status_code == 401; assert go(s(sub="78", email="admin@test.org")).status_code == 409
def test_login_lockout(client, database):
    for _ in range(12): r = client.post("/api/auth/login", json=dict(email="locked@test.org", password="x"))
    assert r.status_code == 429
    with database.begin() as c: c.execute(text("delete from audit_logs where action='login.failed'"))
# --- reports ---
def test_report_in_four_formats(as_role):
    from app import hypotheses; from app.db import Session
    with Session() as db: hypotheses.matrix(db)
    c = as_role("analyst"); r = c.post("/api/reports", json=dict(title="=Test <b>report</b>", objective="Test", start="2010-01-01", end="2012-12-31", config=CFG, conclusions="My remark")); assert r.status_code == 201, r.text; i = r.json()["id"]; d = c.get(f"/api/reports/{i}").json()["content"]; T = [s["title"] for s in d["sections"]]
    assert T == ["Research objective", "Data sources", "Methodology", "Solar activity findings", "Geomagnetic findings", "Planetary configuration analysis", "Classical Vedic indicator analysis", "Statistical results", "Historical comparison", "Limitations", "Conclusions", "References"] and d["meta"]["project_id"] == "VS-PR-2026-002" and d["meta"]["researcher"] == "Rakesh Singh Jamwal"
    g = lambda f: c.get(f"/api/reports/{i}/download.{f}"); assert g("pdf").content[:5] == b"%PDF-" and g("json").json()["meta"]["title"].startswith("=Test") and "'=Test" in g("csv").text
    from openpyxl import load_workbook; w = load_workbook(io.BytesIO(g("xlsx").content)); assert w["Report"]["B1"].value.startswith("'=") and len(w.sheetnames) > 6
    assert as_role("viewer").get(f"/api/reports/{i}").status_code == 404; p = as_role("principal"); assert p.post(f"/api/reports/{i}/publish").status_code == 200; p.cookies.clear(); assert p.get(f"/api/reports/{i}").status_code == 200
def test_no_causal_wording(database):
    import pathlib, re; s = "".join((pathlib.Path(__file__).parents[1] / "app" / f).read_text() for f in ("reports.py", "stats.py")); assert not re.search(r"(planet|configuration)s? (cause|trigger|produce)s? (solar|flare|storm)", s, re.I)
def test_audit_is_written(as_role): a = as_role("admin").get("/api/admin/audit?limit=500").json(); assert {"login", "report.create", "hypothesis.register", "user.create"} <= {x["action"] for x in a["items"]}
