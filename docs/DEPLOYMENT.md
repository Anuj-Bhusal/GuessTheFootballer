# Deployment

The production stack is `docker-compose.prod.yml`: Caddy (automatic HTTPS) → Next.js + FastAPI, plus the worker, PostgreSQL and Redis on one Docker host. It was tested end to end on a local host with Caddy's internal certificates, covering HTTPS, redirects, secure cookies, WebSocket over `wss://`, and backup/restore.

> **No server, no budget?** [DEPLOYMENT_FREE.md](DEPLOYMENT_FREE.md) runs the same code at no cost: the website on Vercel, the API on Render and PostgreSQL on Neon.

```
Internet ──► :80/:443 Caddy ──┬─► frontend:3000  (pages, assets, robots.txt, sitemap.xml)
                              └─► backend:8000   (/api/*, /ws)
              network "web"           │
                                      ▼   network "data" (internal: no internet, no ports)
                         worker ─► PostgreSQL 17, Redis 7  ◄── migrate (one-shot)
```

## Requirements

- A Linux server with Docker Engine 24+ and the Compose plugin v2.20+. 2 vCPU, 2–4 GB RAM and 20 GB of disk are plenty to start.
- A domain name. Create **A/AAAA records** for the canonical host (e.g. `www.example.com`) and for any alias (e.g. `example.com`), all pointing at the server.
- Ports **80 and 443 (TCP) and 443/UDP** open to the internet. Caddy needs 80 for the ACME challenge and HTTP→HTTPS redirects. Keep every other port closed.
- An e-mail provider for verification and password-reset e-mails: any SMTP service (Postmark, SES, Mailgun…), or Brevo or Resend over their HTTPS APIs (`EMAIL_PROVIDER`).

## First deployment

1. Get the code onto the server, then create the environment file:
   ```bash
   cp .env.production.example .env.production
   chmod 600 .env.production
   ```
2. Fill in `.env.production`:
   - Required: `SITE_DOMAIN`, `SECRET_KEY` (generate it: `python3 -c "import secrets;print(secrets.token_urlsafe(48))"`) and `POSTGRES_PASSWORD`.
   - Also set: `SITE_REDIRECT_DOMAINS`, the `SMTP_*` values, `EMAIL_FROM`, `WIKIMEDIA_USER_AGENT` and `NEXT_PUBLIC_SITE_OPERATOR`.
   - Never commit this file. It is git-ignored.
3. Validate, then start:
   ```bash
   make prod-config     # or: docker compose -f docker-compose.prod.yml --env-file .env.production config -q
   make prod-up         # builds the images, runs migrations, starts everything
   ```
   - Start-up order: `postgres`/`redis` (healthy) → `migrate` (`alembic upgrade head`, must succeed) → `backend` (healthy) → `worker`, `frontend` → `caddy`.
   - On first start Caddy obtains certificates, which can take up to a minute.
4. Load the football data. Either import a snapshot, if you have one (fastest; no Wikidata traffic):
   ```bash
   make prod-ingest ARGS="import-snapshot --path /database/seeds/wikidata_snapshot.jsonl.gz"
   ```
   or import from Wikidata:
   ```bash
   make prod-ingest ARGS="wikidata --min-sitelinks 30 --limit 10000 --with-wikipedia"
   ```
   The daily challenge becomes available once eligible players exist; the worker pre-generates days automatically.
5. Verify. See the checklist below.

### Ingestion in production

The backend image runs as the unprivileged user **uid 10001**, and `./database` is mounted into the `ingestion` container. To let it write snapshots and data-quality reports there, run once:

```bash
sudo chown -R 10001:10001 database/seeds database/documentation/reports
```

Alternatively, pass `--no-report-file` to skip the report file.

## Verification checklist

```bash
curl -sI http://www.example.com/ | head -3                    # 308 → https
curl -sI https://example.com/how-to-play | grep -i location    # alias → https://www.example.com/how-to-play
curl -s  https://www.example.com/api/v1/auth/session           # {"authenticated":false,"user":null}
curl -s  https://www.example.com/robots.txt                    # Sitemap: https://www.example.com/sitemap.xml
curl -sI https://www.example.com/docs | head -1                # 404 (API docs are off in production)
make seo-check BASE=https://www.example.com                    # SEO acceptance checks (needs Node on the machine you run it from)
```

Then in a browser:
1. Register, check the verification e-mail, and play a daily guess.
2. Open a private room in a second browser and play a short game. The dot next to your name in the header should be **green** ("Live connection"), which confirms the WebSocket.
3. Run Lighthouse or PageSpeed Insights on `/`.
4. Submit the sitemap in Search Console (see `SEO_STRATEGY.md`).

## Updating

```bash
git pull
IMAGE_TAG=$(git rev-parse --short HEAD) make prod-up   # rebuild; migrations run before the API restarts
```

- Containers are replaced one service at a time, so there is a short interruption while the backend restarts. WebSocket clients reconnect automatically.
- Frontend build-time values (`NEXT_PUBLIC_*`, `SITE_DOMAIN`) need a rebuild, which `make prod-up` does.
- **Rollback:** set `IMAGE_TAG` back to the previous tag, then `make prod-up`. Migrations are forward-only. Before deploying a release with migrations, take a backup (`make prod-backup`) so you can restore if you need to roll back.

## Backups

```bash
make prod-backup                     # backups/prod-<timestamp>.dump (pg_dump custom format)
```

- Schedule it, for example with a daily cron job: `0 3 * * * cd /srv/gtf && make prod-backup`.
- Copy dumps **off the server** to encrypted storage. They contain e-mail addresses and password hashes.
- Keep, for example, 14 daily and 8 weekly copies.
- **Restore (destructive):** `make prod-restore FILE=backups/prod-<timestamp>.dump CONFIRM=yes`. This stops the API and worker, recreates the database, restores, runs migrations and restarts.
- Redis holds only short-lived state (rate limits, tickets, the queue). Its AOF volume makes restarts painless, but it does not need backups.
- Keep the `caddy_data` volume. It holds the certificates and the ACME account.

## Operations

| Task | Command |
|---|---|
| Status | `make prod-ps` |
| Logs | `make prod-logs SERVICE=backend` (JSON lines with `request_id`) |
| Re-run migrations | `make prod-migrate` |
| Data jobs | `make prod-ingest ARGS="report"`, `ARGS="wikidata --incremental"` (weekly), `ARGS="features"` |
| Shell | `docker compose -f docker-compose.prod.yml --env-file .env.production exec backend bash` |
| psql | `docker compose -f docker-compose.prod.yml --env-file .env.production exec postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'` |
| Read contact messages | `… exec postgres psql … -c "select created_at, topic, name, email, message from game.contact_messages where status='new' order by created_at"` |

### Monitoring

| What | How |
|---|---|
| Container health | Docker healthchecks: the backend checks `/health/ready` (database and Redis) and the frontend checks `/`. `make prod-ps` shows `(healthy)` or `(unhealthy)`, and `restart: unless-stopped` restarts crashed containers |
| External uptime | Point an uptime monitor (UptimeRobot, Better Stack, a cron + curl…) at `https://<site>/` and `https://<site>/api/v1/auth/session`; both should return 200 |
| Errors | `make prod-logs SERVICE=backend`, then filter `"level": "error"` or `"warning"`. Every API error response includes the `request_id`, so a user report can be matched to the log line |
| Worker | Look for job lines such as `daily_pregenerated`, `auth_cleanup` and `daily_pregenerate_skipped` in `make prod-logs SERVICE=worker`. If the worker stops, turn timeouts and matchmaking stall |
| Certificates | Caddy renews automatically. Renewal errors appear in `make prod-logs SERVICE=caddy` |
| Disk | Docker volumes (`postgres_data`, `caddy_data`) and `backups/` |
| Search and performance | Search Console (indexing, Core Web Vitals) and PageSpeed Insights; see `SEO_STRATEGY.md` |

The logs are JSON lines, so they can be shipped as-is to any log platform (Loki, Better Stack, CloudWatch…) through a Docker logging driver. Nothing in them is personal beyond user UUIDs.

### Privacy of logs

- Caddy writes no access logs, and uvicorn runs with `--no-access-log`.
- WebSocket handshake lines, which would include the ticket, are filtered.
- Application logs contain request ids and user UUIDs, never IP addresses, e-mail addresses, tokens or message bodies.

This was verified on the test deployment by scanning all container logs.

### Rate limits behind a CDN or load balancer

- Caddy discards any client-supplied `X-Forwarded-For` and sends the real peer address to the backend, which trusts it. That is safe because the backend publishes no ports.
- If you put a CDN (e.g. Cloudflare) in front of Caddy, uncomment `trusted_proxies` in `deploy/caddy/Caddyfile` with the CDN's IP ranges. Otherwise every request will appear to come from the CDN.

## Configuration reference (production)

| Variable | Required | Notes |
|---|---|---|
| `SITE_DOMAIN` | ✓ | Canonical host. Also used for `FRONTEND_URL`, `CORS_ORIGINS`, cookies, canonical URLs and the WebSocket origin check |
| `SITE_REDIRECT_DOMAINS` | | Comma-separated hosts that 301-redirect to `SITE_DOMAIN` |
| `SECRET_KEY` | ✓ | ≥ 32 characters; the backend refuses weak values in production |
| `DAILY_SEED_SECRET` | | Separate secret for choosing daily answers |
| `POSTGRES_PASSWORD` | ✓ | URL-safe characters only |
| `SMTP_*`, `EMAIL_FROM` | recommended | Without them no e-mail is sent |
| `CONTACT_INBOX_EMAIL` | | Forward contact messages by e-mail |
| `REQUIRE_EMAIL_VERIFICATION` | | `true` = gameplay needs a verified e-mail |
| `EMAIL_PROVIDER`, `EMAIL_API_KEY` | | `smtp` (default), or `brevo` / `resend` with an API key instead of the `SMTP_*` values |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | | Optional "Continue with Google". Authorised redirect URI: `https://<SITE_DOMAIN>/api/v1/auth/google/callback` (see `DEPLOYMENT_FREE.md`, step 5, for the Google Cloud steps) |
| `GUEST_SESSION_TTL_DAYS`, `GUEST_CREATION_HOURLY_CAP` | | Guest session length (30 days) and the site-wide limit on new guests per hour (600) |
| `NEXT_PUBLIC_SITE_OPERATOR`, `NEXT_PUBLIC_CONTACT_EMAIL` | recommended | Shown on the legal and contact pages |
| `NEXT_PUBLIC_ALLOW_INDEXING` | | `false` for staging (blocks indexing) |
| `NEXT_PUBLIC_GA_MEASUREMENT_ID` / `NEXT_PUBLIC_GTM_ID` | | Consent-gated analytics |
| `NEXT_PUBLIC_GOOGLE_SITE_VERIFICATION` / `NEXT_PUBLIC_BING_SITE_VERIFICATION` | | Search-engine verification tags |
| `WIKIMEDIA_USER_AGENT` | for ingestion | Must include your contact details |
| `WEB_CONCURRENCY` | | API worker processes (default 2) |
| `IMAGE_TAG` | | Image tag for builds and rollbacks |
| `GAME_CONFIG_JSON` | | Gameplay overrides (see `GAME_RULES.md`) |

## Staging

- Use a separate server or a separate project name (`docker compose -p gtf-staging …`) with its own `.env` file.
- Give it a different `SITE_DOMAIN` and set `NEXT_PUBLIC_ALLOW_INDEXING=false`. The staging site then serves `Disallow: /`, an empty sitemap and `noindex` on every page.

## Scaling notes

- **API:** raise `WEB_CONCURRENCY`, or run several backend replicas. Pushes go through Redis (`gtf:events`), so any instance can serve any socket.
- **Worker:** every job takes a Redis lock, so extra replicas are safe; one is enough at the start.
- **Managed services:** PostgreSQL and Redis can move to managed services by pointing `DATABASE_URL` and `REDIS_URL` at them. Remove the bundled services from the compose file. The migration creates the `pg_trgm` extension, which managed PostgreSQL allows.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Caddy logs ACME errors | DNS doesn't point at the server yet, or port 80 is blocked. Fix it; Caddy retries on its own |
| `required variable … is missing` | A required value in `.env.production` is empty |
| Backend restarts: `SECRET_KEY` error | Use ≥ 32 random characters (not the development default) |
| Header dot stays amber ("Reconnecting…") | The WebSocket is blocked. Check that you browse on `SITE_DOMAIN` (the origin check) and that nothing in front of Caddy strips `Upgrade` headers |
| Password-reset e-mails never arrive | `SMTP_HOST` is empty or wrong: backend logs show `email_not_sent_smtp_unconfigured` or an SMTP error (with `EMAIL_PROVIDER=brevo`/`resend`: `email_not_sent_api_key_missing` or `email_send_failed` with the HTTP status) |
| "No footballers available" on the daily page | Import data (step 4), then `make prod-ingest ARGS="features"` |
