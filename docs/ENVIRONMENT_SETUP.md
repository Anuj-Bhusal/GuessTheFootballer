# Development environment setup

## Prerequisites

| Tool | Version | Needed for |
|---|---|---|
| Docker Desktop (Windows/macOS) or Docker Engine + Compose plugin (Linux) | Compose v2.20+ | Running the stack |
| Node.js | 24 LTS | Frontend tests, lint, type-check, and optionally running Next.js on the host |
| Git | any | |
| `make` | optional | Shortcuts. Every target maps to a plain command (table below) |

You don't need Python on the host: backend tooling runs in the backend container.

## First run

```bash
cp .env.example .env            # works unchanged for local development
docker compose up -d --build    # or: make up
```

| Service | URL |
|---|---|
| Website | http://localhost:3000 |
| API + OpenAPI docs | http://localhost:8000/docs |
| Mailpit (catches all e-mail) | http://localhost:8025 |
| PostgreSQL | `localhost:55432` (`gtf` / `gtf_dev_password`, database `gtf`), bound to 127.0.0.1 |
| Redis | `localhost:56379`, bound to 127.0.0.1 |

**What happens on start:**
- The backend applies migrations itself.
- The frontend runs `next dev` with your source bind-mounted, so edits hot-reload.

**Load some football data** (the daily game needs it):

```bash
make ingest ARGS="--limit 300"        # quick: ~300 well-known players
make ingest ARGS="--min-sitelinks 30 --limit 10000 --with-wikipedia"   # full: ~6,400 players, about an hour
# or: docker compose exec backend python -m ingestion.run_import wikidata --limit 300
```

Set `WIKIMEDIA_USER_AGENT` in `.env` to something that identifies you before larger imports (see `INGESTION.md`).

Then open http://localhost:3000 and play. Opening any game page makes you a guest named after a footballer. Register to keep daily streaks; the verification e-mail lands in Mailpit.

### Sign in with Google locally (optional)

1. In the [Google Cloud Console](https://console.cloud.google.com), create an OAuth client of type **Web application**.
   - Authorised redirect URI: `http://localhost:3000/api/v1/auth/google/callback`.
   - Google allows plain `http` for `localhost`.
2. Put the client ID and secret into `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in `.env`.
3. Restart the backend: `docker compose up -d backend`.

The "Continue with Google" button appears on `/login` and `/register`. While the Google app is in **Testing**, add your own Google account as a test user. Without these values the button stays hidden and nothing else changes.

The automated tests never contact Google: they replace the token exchange with a fake.

## Changing ports

If a port is taken (e.g. another app on 3000), change the host port and every URL that mentions it, in `.env`:

```ini
FRONTEND_HOST_PORT=3300
FRONTEND_URL=http://localhost:3300
CORS_ORIGINS=http://localhost:3300
NEXT_PUBLIC_SITE_URL=http://localhost:3300

BACKEND_HOST_PORT=8800
BACKEND_URL=http://localhost:8800
NEXT_PUBLIC_WS_URL=ws://localhost:8800/ws
```

Then run `docker compose up -d` again. The backend checks the browser's origin on WebSocket connections, so `FRONTEND_URL`/`CORS_ORIGINS` must match the address in your browser exactly. A mismatch shows as an amber "Reconnecting…" dot in the header.

## Windows notes

- **Hot reload inside Docker:** Docker Desktop often doesn't forward file-change events into containers. Set `NEXT_WATCH_POLL_MS=1000` in `.env` and restart the frontend. The backend and worker already poll (`WATCHFILES_FORCE_POLLING`).
- **No `make`:** use the plain commands below, or install `make` (e.g. through Git for Windows SDK, MSYS2 or WSL).
- **Line endings:** keep `LF` for shell scripts, the Caddyfile and the Dockerfiles. Git's `core.autocrlf=input` is a safe choice.

## Everyday commands

| Make | Plain command |
|---|---|
| `make up` / `make down` | `docker compose up -d --build` / `docker compose down` |
| `make logs SERVICE=backend` | `docker compose logs -f backend` |
| `make shell` | `docker compose exec backend bash` |
| `make psql` | `docker compose exec postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'` |
| `make migrate` | `docker compose exec backend alembic upgrade head` |
| `make migration MSG="…"` | `docker compose exec backend alembic revision --autogenerate -m "…"` |
| `make test-backend` | `docker compose exec -T backend pytest -q` |
| `make test-frontend` | `cd frontend && npm test` |
| `make lint` | `docker compose exec -T backend ruff check app ingestion tests migrations` and `cd frontend && npm run lint` |
| `make typecheck` | `cd frontend && npm run typecheck` |
| `make ingest ARGS="…"` | `docker compose exec backend python -m ingestion.run_import wikidata …` |
| `make db-backup` | `docker compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > backups/dev.dump` |

Run `make help` for the full list.

## Tests

- **Backend:** `pytest` inside the backend container, against the separate `gtf_test` database and Redis DB 15. Rate limiting is off by default in tests, and e-mails go to an in-memory outbox. The suite covers auth, guests (names, streak rules, upgrade on sign-up, cleanup), Google sign-in (against a fake Google: state, nonce, PKCE, claim checks, account linking), the free-hosting pieces (proxy guard, database URL conversion, e-mail APIs), CSRF, daily, multiplayer (including secrecy of projections), WebSocket, contact, logging and unit tests of the engines.
- **Frontend:**
  - `npm test` runs Vitest with jsdom: API client, realtime store, validation, components, and SEO (metadata uniqueness, sitemap and robots output, JSON-LD safety).
  - `npm run lint` and `npm run typecheck`.
- **SEO acceptance against a production build:**
  ```bash
  cd frontend
  NEXT_PUBLIC_SITE_URL=https://www.example.com npx next build
  cp -r .next/static .next/standalone/.next/static && cp -r public .next/standalone/public
  PORT=3400 node .next/standalone/server.js            # in another terminal
  node scripts/seo-check.mjs http://127.0.0.1:3400 https://www.example.com
  ```

## Rehearsing the free-hosting setup locally (optional)

This runs the production API image the way Render runs it, with a production frontend build that forwards `/api` the way Vercel does. It uses the dev stack's database and Redis.

```bash
docker build --target prod -t gtf-backend-free backend
docker run -d --name gtf-free-api --network guess-the-footballer_default -p 127.0.0.1:8810:8000 \n  -e ENVIRONMENT=production -e SECRET_KEY=$(python -c "import secrets;print(secrets.token_urlsafe(48))") \n  -e DATABASE_URL='postgresql://gtf:gtf_dev_password@postgres:5432/gtf?sslmode=disable' \n  -e REDIS_URL=redis://redis:6379/3 -e FRONTEND_URL=http://localhost:3400 -e CORS_ORIGINS=http://localhost:3400 \n  -e API_PROXY_SECRET=local-proxy-secret -e RUN_WORKER_IN_API=true \n  gtf-backend-free sh scripts/start-single.sh
cd frontend
NEXT_PUBLIC_SITE_URL=http://localhost:3400 NEXT_PUBLIC_WS_URL=ws://localhost:8810/ws npx next build
cp -r .next/static .next/standalone/.next/static && cp -r public .next/standalone/public
PORT=3400 API_PROXY_SECRET=local-proxy-secret BACKEND_INTERNAL_URL=http://localhost:8810 node .next/standalone/server.js
```

- `curl localhost:8810/api/v1/auth/session` returns `404`, because direct API calls are refused.
- The cookies are marked `Secure`; browsers accept that on `localhost`.
- http://localhost:3400 works normally.
- Afterwards, remove the container: `docker rm -f gtf-free-api`.

## Running the frontend on the host (optional, faster on Windows)

```bash
docker compose stop frontend
cd frontend && npm install
BACKEND_INTERNAL_URL=http://localhost:8000 NEXT_PUBLIC_WS_URL=ws://localhost:8000/ws npm run dev
```

On Windows PowerShell, set the variables first: `$env:BACKEND_INTERNAL_URL="http://localhost:8000"`. Use your actual backend port, and make sure `FRONTEND_URL`/`CORS_ORIGINS` match the dev server's address.

## Resetting

```bash
docker compose down -v           # deletes ALL local data (database, Redis, node_modules/.next volumes)
docker compose up -d --build
```

After changing frontend dependencies, refresh the `node_modules` volume:

```bash
docker compose exec frontend npm install && docker compose restart frontend
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| Edits don't hot-reload (Windows/macOS) | `NEXT_WATCH_POLL_MS=1000` in `.env`, then `docker compose up -d frontend` |
| Header dot stays amber | `FRONTEND_URL` / `CORS_ORIGINS` don't match the address in the browser |
| `Module not found` after `git pull` | Refresh `node_modules` (see above) |
| Daily page: no footballers available | Run an import (`make ingest ARGS="--limit 300"`) |
| Port already in use | See *Changing ports* |
| Backend tests fail to connect | The stack must be running: `docker compose up -d postgres redis backend` |
| Game pages say "Couldn't start a guest game" | The API is not reachable, or you created more than 10 guests from your address in an hour. Sign in, or wait |
