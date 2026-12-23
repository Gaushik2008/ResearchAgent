# ResearchAgent restricted demo deployment

Use one Linux Docker Engine host with Compose v2, DNS pointing directly to the host, and inbound TCP 80 and 443. Caddy terminates HTTPS and permits only the configured presenter IP. Do not place a shared upstream proxy in front of this IP check. Keep database, Redis, API and worker ports private.

## Preflight

Run `bash infrastructure/smoke.sh` from the repo root. This uses a disposable Compose project, validates Caddy, migrates an empty database, checks ORM inserts, closed registration, provisioning, cross-account isolation, login, token separation, authenticated listing, worker registration and queues. It does not use a real model or test public TLS. Run CI and resolve any failures before release.

For an existing installation, back up PostgreSQL and Redis first. Migration 0002 expects the original Alembic 0001 schema. Inspect databases created by create_all separately. Never stamp a mismatched database. Existing tokens require a fresh login.

## Configure

Create a private file outside the checkout with mode 600, e.g. ~/.researchagent.env. Replace every example value. Generate two different random hex strings with openssl rand -hex 32. Use the presenter's public IP with /32 or IPv6 with /128. Configure at least one search key and confirm access to both model IDs in compose.prod.yml. Override FAST_MODEL and STRONG_MODEL in the file if needed.

```dotenv
DOMAIN=research.example.org
DEMO_CIDR=192.0.2.1/32
POSTGRES_PASSWORD=
SECRET_KEY=
MODEL_PROVIDER_API_KEY=
TAVILY_API_KEY=
BRAVE_SEARCH_API_KEY=
```

## Start and check

```sh
stack() { docker compose --env-file "$HOME/.researchagent.env" -f compose.prod.yml "$@"; }
stack config -q
stack up -d --build --wait --wait-timeout 300
stack ps
```

Use a single API instance for startup migrations. Rebuild the web image after a hostname change. From the allowed network, open https://YOUR_DOMAIN/api/v1/readiness and expect ready. Verify access is denied from an unrelated IP. Self-registration is closed by default. From a trusted terminal run `stack exec api python -m app.provision` once per authorized analyst and enter credentials interactively. Confirm public signup is denied. Visit /login then /research/new. Submit one Quick run asking “What does SWE-bench Verified measure about autonomous coding agents, and what is one limitation?” Confirm progress, reload, check a report and manually open its citations. Verify evidence and coverage against the same run. Treat missing data, unsupported citations or a failed run as release blockers. Keep the IP restriction in place pending abuse controls and public signup limits.

## Recovery

Stop traffic with `stack stop proxy`, drain jobs and stop the worker and API. Back up the database with `stack exec -T postgres pg_dump -U research -Fc research > backup.dump` in a secure location. For rollback, restore the matching pre-release data and queue snapshot with services stopped, check out the previous release and rebuild. Never use down -v on production. Avoid sharing config output, environment files or unredacted logs.
