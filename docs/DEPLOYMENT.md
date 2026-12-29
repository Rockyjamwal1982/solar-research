# Installation and deployment

## 1. Hosting

The current site runs on Hostinger web hosting. That plan cannot run Docker, PostgreSQL with TimescaleDB, or Python services that stay on, and PHP shell commands are disabled there. The platform needs its own virtual server (VPS). The website stays exactly where it is.

| | Minimum | Comfortable |
|---|---|---|
| Processors | 2 | 4 |
| Memory | 4 GB | 8 GB |
| Disk | 40 GB SSD | 80 GB |
| System | Ubuntu 24.04 with root access | |

In testing the whole stack used about 1.5 GB of memory. The database took 250 MB and each backup 44 MB.

## 2. Point the address to the server

In the DNS settings for vedicsiddhanta.in add one record and change nothing else:

    Type A    Name research    Value <IP address of the VPS>

Wait until `ping research.vedicsiddhanta.in` shows that address. HTTPS certificates are issued automatically after that.

## 3. Prepare the server

    curl -fsSL https://get.docker.com | sh
    ufw allow OpenSSH && ufw allow 80 && ufw allow 443 && ufw enable

## 4. Install

    mkdir -p /opt/vso && cd /opt/vso        # copy and unzip the source here
    cp .env.example .env && chmod 600 .env
    openssl rand -hex 24                    # put the result in .env as POSTGRES_PASSWORD
    nano .env
    docker compose up -d --build

The first start creates the database, downloads every archive from the original providers, calculates planetary positions for 1964–2032 and runs all tests. This took four to five minutes in testing. Follow it with `docker compose logs -f worker`.

## 5. Create the first account

    docker compose exec api python -m app.cli create-user YOUR-EMAIL "Rakesh Singh Jamwal" admin

It prints a temporary password, which must be changed at first sign-in. Add other people from Administration.

## 6. Check

    docker compose ps                                         # every service "Up", api and db "healthy"
    curl https://research.vedicsiddhanta.in/api/health        # "status":"ok"

Then publish the WordPress page (`wordpress/PAGE-SETTINGS.md`).

## 7. Running it

- **Updates of data.** Live feeds refresh every 10 minutes. Archives and all statistics refresh daily after 03:00 UTC. Administration has buttons for both.
- **New version.** Replace the source, then `docker compose up -d --build`. Database changes apply themselves. Take a backup first.
- **Monitoring.** Point any uptime service at `/api/health`. It says `degraded` and names the job when an import has failed. Setting `VSO_METRICS_TOKEN` switches on `/metrics` in Prometheus format, reachable inside the Docker network at `api:8000`.
- **System updates.** `apt update && apt upgrade` monthly, and `docker compose pull db caddy backup && docker compose up -d`.

## 8. Licences to settle before opening to the public

- **Swiss Ephemeris** is AGPL-3.0, or a paid professional licence from Astrodienst. Under the AGPL, visitors must be offered this application's source code. Without that, buy the licence first.
- **SILSO sunspot data** (CC BY-NC), **Kyoto Dst and AE**, and the **GRETIL texts** (CC BY-NC-SA) are for non-commercial use. An open research site fits this. Charging for access would need permission from the providers.

This is a summary, not legal advice.
