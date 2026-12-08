# Guess the Footballer

A free web game about working out a mystery footballer from clues, built on a private, provenance-tracked football database.

- **Daily challenge ("Daily Contexto").** A new hidden footballer every day in Easy, Normal and Hard. Every guess is ranked by football similarity (clubs, leagues, nationality, position, era, international career, honours), with a temperature and, depending on difficulty, per-attribute hints.
- **Quick match.** Get matched with 2–5 players. Everyone secretly picks a footballer for someone else (a derangement, so nobody gets their own), then players take turns asking Yes / No / Unknown questions and making final guesses.
- **Private rooms.** The same game for friends, joined with a room code or an invite link.
- **Profiles, statistics, streaks, achievements and leaderboards.**
- **No sign-up needed to play.** Visitors play every mode straight away as a guest named after a footballer (e.g. "Zidane #48213"). An account (e-mail and password, or **Sign in with Google**) is only needed to keep daily streaks and appear on leaderboards; signing up keeps the guest's games.

The football data is imported from Wikidata and Wikipedia. It stays a **backend-only resource**: there are no public footballer pages, and the server never sends a player the identity of the footballer they are guessing.

## Features

| Area | Highlights |
|---|---|
| Gameplay | Explainable similarity, where unknown data is never treated as "No"; difficulty bands from popularity; deterministic but secret daily answers; idempotent turn-based engine with timeouts and auto-picks |
| Real time | WebSocket with single-use tickets, per-viewer state pushes through Redis, automatic reconnection and resync |
| Accounts | Automatic guest accounts, upgrade in place on sign-up, Google sign-in (OpenID Connect with PKCE, state and nonce), safe account linking |
| Security | Server-side sessions (hashed tokens), CSRF double-submit, Argon2id, rate limits, per-viewer projections, security headers, no IPs or tokens in logs |
| Data | Staged raw records, per-field provenance, conservative duplicate merging, resumable jobs, data-quality reports |
| Web | Static, SEO-optimised public pages (metadata, JSON-LD, sitemap, robots, noindex controls), consent-gated analytics, Lighthouse 99–100 on mobile, accessible UI |
| Ops | Docker Compose for development and production (Caddy with automatic HTTPS), or free hosting on Vercel + Render + Neon; migrations job, worker, health checks, backups, Makefile |

## Technology

- **Frontend:** Next.js 16 (App Router) · TypeScript · Tailwind CSS v4 · Radix UI · TanStack Query · Zustand · Vitest
- **Backend:** Python 3.13 · FastAPI · SQLAlchemy 2 (async) · Pydantic v2 · Alembic · pytest · Ruff
- **Data:** PostgreSQL 17 (`football` and `game` schemas, `pg_trgm`) · Redis 7
- **Infrastructure:** Docker Compose · Caddy 2 · Mailpit (development e-mail)

## Quick start

**Prerequisites:** Docker Desktop (or Docker Engine with Compose v2.20+). Node.js 24 is needed only for running frontend tests and lint on the host.

```bash
cp .env.example .env              # local defaults work as-is; put your contact in WIKIMEDIA_USER_AGENT
docker compose up -d --build      # or: make up
make ingest ARGS="--limit 300"    # import ~300 footballers from Wikidata (the daily game needs data)
```

| | |
|---|---|
| Website | http://localhost:3000 |
| API docs (development only) | http://localhost:8000/docs |
| Mailpit (verification and reset e-mails) | http://localhost:8025 |

Open the site and play straight away as a guest. To keep daily streaks, register (the confirmation e-mail lands in Mailpit) or set up Google sign-in ([ENVIRONMENT_SETUP](docs/ENVIRONMENT_SETUP.md#sign-in-with-google-locally-optional)). If ports 3000 or 8000 are taken, see [Changing ports](docs/ENVIRONMENT_SETUP.md#changing-ports).

## Environment configuration

All configuration comes from environment variables, and every variable is documented inline in [`.env.example`](.env.example).

| Variable | Purpose |
|---|---|
| `SECRET_KEY`, `DAILY_SEED_SECRET` | Signing and daily-answer secrets (**must** be changed in production; weak keys are rejected there) |
| `DATABASE_URL`, `REDIS_URL` | PostgreSQL (asyncpg) and Redis |
| `FRONTEND_URL`, `CORS_ORIGINS`, `BACKEND_URL` | Public origins; also the WebSocket origin allow-list |
| `SMTP_*`, `EMAIL_FROM`, `CONTACT_INBOX_EMAIL` | E-mail. Development uses Mailpit |
| `SESSION_TTL_DAYS`, `COOKIE_SECURE`, `COOKIE_DOMAIN`, `REQUIRE_EMAIL_VERIFICATION` | Sessions and cookies |
| `GUEST_SESSION_TTL_DAYS`, `GUEST_CREATION_HOURLY_CAP` | Guest sessions and the site-wide limit on new guests |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` | Optional Google sign-in (button hidden when empty) |
| `EMAIL_PROVIDER`, `EMAIL_API_KEY` | `smtp`, or an HTTPS e-mail API (`brevo`, `resend`) for hosts that block SMTP |
| `API_PROXY_SECRET`, `RUN_WORKER_IN_API` | Free hosting: the secret the website adds to forwarded `/api` calls, and background jobs inside the API process |
| `BACKEND_INTERNAL_URL`, `NEXT_PUBLIC_WS_URL` | How the Next.js server reaches the API, and where the browser opens the WebSocket |
| `NEXT_PUBLIC_SITE_URL`, `NEXT_PUBLIC_ALLOW_INDEXING` | Canonical site origin; disable indexing on staging |
| `NEXT_PUBLIC_SITE_OPERATOR`, `NEXT_PUBLIC_CONTACT_EMAIL`, `NEXT_PUBLIC_TWITTER_HANDLE` | Operator details for legal pages and structured data (left empty rather than invented) |
| `NEXT_PUBLIC_GA_MEASUREMENT_ID` / `NEXT_PUBLIC_GTM_ID`, `NEXT_PUBLIC_*_SITE_VERIFICATION` | Optional analytics (only after consent) and search-engine verification |
| `WIKIMEDIA_USER_AGENT`, `WIKIDATA_*`, `INGESTION_REQUEST_DELAY_SECONDS` | Data import. Put your contact details in the User-Agent |
| `GAME_CONFIG_JSON` | Override any gameplay number from `backend/app/core/game_config.py` |
| `*_HOST_PORT`, `NEXT_WATCH_POLL_MS` | Local ports and Docker file-watching |

Production uses `.env.production`, created from [`.env.production.example`](.env.production.example). See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). For free hosting the values go into the Vercel and Render dashboards instead (see [docs/DEPLOYMENT_FREE.md](docs/DEPLOYMENT_FREE.md)).

## Database migrations

- The development backend applies migrations on start.
- In production, a one-shot `migrate` service runs before the API starts.

```bash
make migrate                               # alembic upgrade head
make migration MSG="add something"         # autogenerate a new revision (review it!)
```

## Running tests

```bash
make test             # backend pytest (in the container, against gtf_test) + frontend vitest
make lint typecheck   # ruff, eslint, tsc
```

The current results (154 backend tests, 36 frontend tests, the SEO acceptance checks and Lighthouse) are recorded in [docs/PROJECT_PROGRESS.md](docs/PROJECT_PROGRESS.md).

Without `make` (e.g. on Windows), run `docker compose exec -T backend pytest -q` and `cd frontend && npm test`. All plain commands are in [docs/ENVIRONMENT_SETUP.md](docs/ENVIRONMENT_SETUP.md).

## Production

```bash
cp .env.production.example .env.production   # set SITE_DOMAIN, SECRET_KEY, POSTGRES_PASSWORD, SMTP…
make prod-up                                 # Caddy obtains HTTPS certificates automatically
make prod-ingest ARGS="wikidata --min-sitelinks 30 --limit 10000 --with-wikipedia"
```

Backups, updates, monitoring and scaling are covered in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

**Free hosting (no cost):** the website on Vercel, the API on Render (Blueprint in [`render.yaml`](render.yaml)) and PostgreSQL on Neon. Step-by-step guide, limits and troubleshooting: [docs/DEPLOYMENT_FREE.md](docs/DEPLOYMENT_FREE.md).

## Project structure

```
backend/                 FastAPI app (app/), worker (app/workers), ingestion CLI (ingestion/), migrations, tests
frontend/                Next.js app: app/(marketing) public pages, app/(auth), app/(app) signed-in area,
                         content/ (copy), components/, lib/, tests/, scripts/seo-check.mjs
database/                dev init SQL, seeds/ (data snapshots), documentation/reports (data quality)
deploy/caddy/Caddyfile   production reverse proxy
render.yaml              Render Blueprint for free hosting (API + Key Value)
docs/                    documentation (below)
docker-compose.yml       development stack       docker-compose.prod.yml   production stack
```

## Documentation

| Document | Contents |
|---|---|
| [ENVIRONMENT_SETUP](docs/ENVIRONMENT_SETUP.md) | Local setup, ports, Windows notes, commands, troubleshooting |
| [ARCHITECTURE](docs/ARCHITECTURE.md) | Components, request and realtime flows, secrecy model, security |
| [API](docs/API.md) | REST endpoints, WebSocket protocol and events |
| [DATABASE](docs/DATABASE.md) | Schemas, tables, constraints, indexes, migrations, backups |
| [INGESTION](docs/INGESTION.md) | Data sources and licensing, pipeline, commands, data quality, adding sources |
| [GAME_RULES](docs/GAME_RULES.md) | Daily and multiplayer rules, scoring, timers |
| [DEPLOYMENT](docs/DEPLOYMENT.md) | Production setup, HTTPS, backups, monitoring, scaling |
| [DEPLOYMENT_FREE](docs/DEPLOYMENT_FREE.md) | Free hosting on Vercel + Render + Neon, Google sign-in and e-mail setup, free-plan limits |
| [SEO_STRATEGY](docs/SEO_STRATEGY.md) | Keywords, metadata, technical SEO, structured data, analytics, performance, checklist |
| [PROJECT_PROGRESS](docs/PROJECT_PROGRESS.md) | Status, test results, known issues, required configuration, next tasks |

## Troubleshooting

| Problem | Fix |
|---|---|
| Daily page says no footballers are available | Import data: `make ingest ARGS="--limit 300"` |
| Header dot stays amber ("Reconnecting…") | `FRONTEND_URL`/`CORS_ORIGINS` must match the address in your browser |
| Frontend edits don't reload (Windows/macOS) | Set `NEXT_WATCH_POLL_MS=1000` in `.env` and restart the frontend |
| A port is already in use | Change `*_HOST_PORT` and the matching URLs ([guide](docs/ENVIRONMENT_SETUP.md#changing-ports)) |
| More | [ENVIRONMENT_SETUP → Troubleshooting](docs/ENVIRONMENT_SETUP.md#troubleshooting), [DEPLOYMENT → Troubleshooting](docs/DEPLOYMENT.md#troubleshooting) |

## Data and attribution

- Football facts come from [Wikidata](https://www.wikidata.org/) (CC0), and optional biography leads from [Wikipedia](https://www.wikipedia.org/) (CC BY-SA).
- Imports use the official APIs with an identifying User-Agent and request pacing.
- The game is independent and not affiliated with any club, league, federation or player.
