# VedicSiddhanta Solar Cycle & Geomagnetic Research Platform

Project VS-PR-2026-002. Principal researcher: Rakesh Singh Jamwal, Founder & Research Director, The Vedic Siddhanta — Centre for Scientific Research on Vedic Science.

| Folder | Holds |
|---|---|
| `api/` | Python (FastAPI) server, data import, planetary engine, statistics, reports, database migrations, tests |
| `web/` | Next.js, TypeScript and Tailwind interface with 20 modules |
| `deploy/` | HTTPS server settings, backup and restore scripts |
| `static/` | The version without a server: daily job, safety checks, page builder |
| `.github/workflows/` | The daily schedule |
| `docs/` | Deployment, recovery, methodology, status and test report, API description |
| `wordpress/` | Introduction page for vedicsiddhanta.in, with images and settings |

There are two ways to run it. **Without a server** (free, recommended for this research project): `docs/NO-SERVER-SETUP.md`. **On a VPS**, with accounts and saved work: `docs/DEPLOYMENT.md`. What is done and what is pending is in `docs/STATUS-AND-TESTS.md`.

## Running on a developer's computer

    # database: any PostgreSQL 16 or 17, with databases vso and vso_test
    cd api && pip install -r requirements-dev.txt
    export VSO_DATABASE_URL=postgresql+psycopg://vso:PASSWORD@localhost:5432/vso VSO_COOKIE_SECURE=false
    alembic upgrade head
    ./fetch_archives.sh ../data/raw && python fetch_hek_donki.py ../data/raw      # create ../data/raw first
    python -m app.cli import && python -m app.cli seed && python -m app.cli evaluate && python -m app.cli live
    uvicorn app.main:app --port 8000
    cd ../web && npm ci && npm run dev

Tests: `VSO_TEST_DATABASE_URL=... pytest` in `api/` (this wipes the test database) and `npm test` in `web/`.

The whole daily job on one computer: `VSO_DATABASE_URL=... bash static/daily.sh` (the site appears in `out/site`). Browser check: `cd api && python -m tools.check_site ../out/site ../out/cases.json`.

Licence: AGPL-3.0-or-later for the code; see `NOTICE.md`.
