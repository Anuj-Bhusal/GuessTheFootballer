# Project progress

_Last updated: 2026-12-09_

## Status

**All twelve implementation phases, the SEO/performance phase (15A) and the guest-play / Google sign-in / free-hosting change are implemented and verified.** The application runs locally with Docker Compose. There are two deployment routes:
- the Docker production stack (`docker-compose.prod.yml` with Caddy/HTTPS), exercised end to end on a local host;
- free hosting on Vercel + Render + Neon (`render.yaml`, `DEPLOYMENT_FREE.md`), rehearsed locally with the production API image and a production frontend build.

What remains is the owner's own configuration (accounts, secrets, legal review) and the follow-ups listed below.

| Phase | Status | Evidence |
|---|---|---|
| 1. Project foundation | ✅ Done | Monorepo, Docker Compose dev stack, settings, structured logging, health checks |
| 2. Database architecture | ✅ Done | `football` + `game` schemas, migrations `0001`–`0005`, constraints and indexes (`DATABASE.md`) |
| 3. Football data ingestion | ✅ Done | Wikidata/Wikipedia pipeline with staging, provenance, resume, dedup and reports; threshold discovery (every footballer with ≥ 30 sitelinks): 6,392 players in dev and on Neon; monthly update workflow; unit + DB tests |
| 4. Frontend foundation and design system | ✅ Done | Next.js 16 App Router, Tailwind v4 tokens, Radix-based UI kit, dark "floodlit pitch" theme |
| 5. Authentication and profiles | ✅ Done | Sessions, CSRF, Argon2id, verification/reset e-mails, profiles, settings |
| 6. Daily Contexto | ✅ Done | Three difficulties, similarity ranking, temperature, difficulty-dependent hints, streaks, history |
| 7. Multiplayer foundation | ✅ Done | Derangement assignment, selection, structured and free-text questions (Yes/No/Unknown), final guesses, scoring |
| 8. Real-time multiplayer | ✅ Done | WebSocket with tickets, per-viewer pushes through Redis, reconnection and resync |
| 9. Matchmaking and custom rooms | ✅ Done | Redis queue with partial matches; rooms with codes and invite links; the same engine for both |
| 10. Statistics and leaderboards | ✅ Done | Statistics, achievements, five boards × two periods, worker refresh |
| 11. Quality, security, optimisation | ✅ Done | 154 backend + 36 frontend tests (now); rate limits; secrecy tests; log-privacy measures; Lighthouse 99–100 |
| 12. Production readiness | ✅ Done | Production compose with Caddy (HTTPS, HTTP/3, redirects, compression), migrate job, internal data network, Makefile, backups, docs |
| 15A. SEO and web performance | ✅ Done | 10 indexable pages, metadata, JSON-LD, sitemap/robots, noindex controls, consent-gated analytics, Core Web Vitals work (`SEO_STRATEGY.md`) |
| Guests, Google sign-in, free hosting | ✅ Done | Every mode playable as a guest named after a footballer; accounts only for streaks and leaderboards; Google OpenID Connect; Vercel + Render + Neon setup at no cost (`DEPLOYMENT_FREE.md`) |

## Final acceptance criteria

| Area | Criterion | Status | How verified |
|---|---|---|---|
| Application | Frontend and backend run; responsive; authentication; dashboard | ✅ | Dev stack; production stack over HTTPS; real-browser sign-in → dashboard → account menu → sign-out |
| Football DB | PostgreSQL configured; private `football` schema | ✅ | Migrations; no public footballer pages; the API exposes only capped autocomplete and per-viewer projections |
| | Ingestion, provenance, duplicate handling | ✅ | Dev import (report in `database/documentation/reports/LATEST.md`); `tests/unit/test_ingestion_transform.py`, `tests/api/test_ingestion_resolution.py` |
| | No public footballer catalogue | ✅ | No such routes; `seo-check.mjs` leak scan; search needs ≥ 2 characters and returns limited results |
| Daily | Challenges in Easy/Normal/Hard; guessing; similarity feedback; secret answer; attempts and streaks stored | ✅ | `tests/api/test_daily.py`, `tests/unit/test_similarity.py` |
| Multiplayer | Matchmaking; rooms, codes and invite links; up to 5 players; no self-assignment; selection; Q&A with Yes/No/Unknown; real-time; reconnection; secrecy; games complete | ✅ | `tests/api/test_multiplayer.py`, `test_websocket.py`, `tests/unit/test_derangement.py`, `test_questions.py`; DB constraint `ck_player_selections_no_self_assignment` |
| Infrastructure | Compose works; Postgres/Redis persist; worker; env documented; migrations; logs and health checks | ✅ | Dev and prod stacks; `.env.example`, `.env.production.example`; healthchecks; log scan |
| Quality | Backend, frontend, integration and security tests pass; docs complete; deployment instructions | ✅ | See *Tests executed*; `docs/` |
| Guests | Sign-in optional; every mode playable as a guest named "<footballer> #<number>"; streaks and leaderboards only for accounts; sign-up keeps guest games | ✅ | `tests/api/test_guests.py`; headless-Chrome guest journey (below) |
| Google | "Continue with Google" (PKCE, state, nonce), safe account linking, hidden when not configured | ✅ | `tests/api/test_google_signin.py` (fake Google); real redirect to Google with PKCE checked locally |
| Free hosting | Vercel + Render + Neon at no cost; API refuses calls that bypass the website; jobs idle with the site | ✅ | `render.yaml`; `tests/unit/test_free_hosting.py`, `frontend/tests/proxy.test.ts`; local rehearsal (below) |

## Tests executed (2026-12-09)

| Suite | Result |
|---|---|
| Backend `pytest` (unit + API/integration against PostgreSQL and Redis) | **167 passed** (154 before the football coverage change + 13 for discovery, team filtering, eligibility, rank bands and `--new-only`) |
| Backend `ruff check app ingestion tests migrations scripts`, `alembic check` | Clean; models and migrations in sync |
| Frontend `vitest` (API client, realtime store, validation, components, SEO, proxy) | **36 passed** |
| Frontend `tsc --noEmit`, `eslint` | Clean |
| Production build (`next build`, standalone) | Succeeds; all public pages and metadata routes static |
| `scripts/seo-check.mjs` against the production build | All checks passed (status codes, metadata, canonicals, JSON-LD, robots, sitemap, noindex, leak scan) |
| Lighthouse (mobile) on six public pages | Performance 99–100, Accessibility 100, Best practices 100, SEO 100; LCP 0.8 s, CLS 0 |
| Real-browser flow (headless Chrome) against the production build and against the full production stack over HTTPS | Anonymous pages, sign-in, signed-in pages, account menu, WebSocket "Live connection", sign-out, soft and hard redirects of private pages: **no console errors, no failed requests** |
| Production stack smoke test | HTTP→HTTPS 308; alias host 301 with path; trailing-slash 308; legacy URL 308; 404s; `/docs` and `/health` not public; HSTS, CSP, `X-Robots-Tag`; `Secure` + `HttpOnly` cookies |
| Backup/restore rehearsal | `pg_dump -Fc` of dev → `pg_restore` into the production stack: migrations at `0004`, 1,150 players |
| Log privacy scan (all production containers) | No client IPs, tickets, e-mail addresses or passwords |
| Free-hosting rehearsal: production API image (`start-single.sh`, worker in the API) + production frontend build with `API_PROXY_SECRET` | Migrations on start; seven jobs started; `/health` 200; direct `/api` **404**, `/api` through the site 200; `Secure` + `HttpOnly` cookies passed through the proxy; `seo-check.mjs` all passed |
| Guest journey (headless Chrome, free-hosting rehearsal) | New visitor → guest ("Puskás #13942"), guest banner, "streak saved once you sign in", daily win, live WebSocket, register keeps the games → dashboard streak 1: **no console errors, no failed requests** |
| Guest removed while its tab is open | Next request returns 401 → session re-checked → new guest created and the daily game reloads |
| Google sign-in start (with placeholder client id, never sent to Google) | 302 to Google with the site's callback URL, PKCE S256 and state |
| Mobile (360 px) | Header fits on one line; login page with the Google button renders correctly |

## What was built (overview)

```
backend/            FastAPI app, worker, ingestion CLI, Alembic migrations, tests (Dockerfile: dev + prod)
frontend/           Next.js app: public SEO pages, auth, game app (guests and accounts), content layer, tests, seo-check script
database/           init SQL (dev), seeds/ (snapshots), documentation/reports (data-quality reports)
deploy/caddy/       Caddyfile for production
render.yaml         Render Blueprint for free hosting (API + Key Value)
docs/               ARCHITECTURE, API, DATABASE, INGESTION, GAME_RULES, DEPLOYMENT, DEPLOYMENT_FREE, ENVIRONMENT_SETUP, SEO_STRATEGY, PROJECT_PROGRESS
docker-compose.yml        development stack
docker-compose.prod.yml   production stack
Makefile, .env.example, .env.production.example, README.md
```

### Recent changes (football coverage)

Well-known players such as Franco Armani and Gerónimo Rulli were missing. The causes and fixes:
- **Fixed quotas.** Discovery took a fixed 1,000–1,150 players split between profiles, while about 6,200 footballers have 30 or more Wikipedia editions. It now takes everyone above a sitelinks bar (`--min-sitelinks 30`), plus women and players from under-represented continents a little below it.
- **Non-footballers took places.** Actors, writers and politicians with a "footballer" occupation (Connery, Camus, Milei, Infantino…) were imported. Discovery now requires a team membership, and eligibility requires a real football career.
- **Other sports' teams became clubs.** American football, Canadian football, ice hockey and cricket teams are now recognised from their label, sport and class and skipped; leftover ones were pruned. CE Sabadell ("Centre d'Esports…") is no longer mistaken for an esports team.
- **Positions.** "centerhalf" (Pedri) maps to midfielder. A player with no recorded position (Mkhitaryan) is now guessable, with "unknown" position feedback, but is not a daily answer.
- **Difficulty.** Bands use popularity rank once the pool is large (Easy ≤ 200, Normal ≤ 800, Hard 200–3,000), so Easy stays famous as the database grows; legends who retired before 1995 can be Normal answers.
- **Keeping up.** `wikidata --new-only` imports only newcomers; the *Update football data* GitHub Actions workflow runs it monthly against Neon, refreshes changed players and redeploys Render. It needs repository secrets (`DEPLOYMENT_FREE.md`).
- **Result:** 6,392 players (6,210 guessable); all 26 of Argentina's 2022 World Cup squad are guessable and in a daily pool. Neon was updated in one transaction without touching game data.

### Earlier changes (guests, Google sign-in, free hosting)

- **Guest play:**
  - `POST /auth/guest`, called automatically by the app for visitors without a session.
  - Names come from a fixed list of footballers plus a random number. They are never drawn from the football database.
  - Guests have no e-mail or password (DB check constraints), no streaks and no leaderboard places.
  - A guest who registers keeps their games, and the streak is rebuilt from their daily wins.
  - Cleanup removes unused guests. Abuse is limited by per-IP and site-wide rate limits.
- **Google sign-in:**
  - OpenID Connect authorization-code flow with PKCE, cookie-bound single-use state and a nonce.
  - Linking order: linked identity → verified e-mail → current guest → new account.
  - An unverified account with the same e-mail cannot keep access. Google-only accounts set a password through the reset e-mail.
- **Free hosting:**
  - `render.yaml` (API + Key Value on Render's free plan) and `proxy.ts` forwarding `/api` from Vercel with a shared secret. The backend's `ProxyGuardMiddleware` enforces it.
  - Jobs run inside the API (`RUN_WORKER_IN_API`) and only while the site is in use, so Neon can sleep.
  - E-mail through the Brevo or Resend HTTPS APIs, since Render's free plan blocks SMTP.
  - Neon-style `DATABASE_URL` accepted as-is.
  - `make cloud-migrate` / `make cloud-import`.
  - Vercel preview deployments are never indexed.
- **UI:** guest banner on the daily and leaderboard pages, "Save progress" in the header, the Google button on sign-in and sign-up, and sign-in method badges in settings. The site says "Waking up the game server…" during a cold start.
- **Docs and content:** `DEPLOYMENT_FREE.md`; FAQ, privacy policy (guest data, Google data, the OAuth cookie, retention) and terms updated.
- **Repository:** football data snapshots are git-ignored, because the football database must stay private.

### Earlier changes (SEO phase and production readiness)

- **SEO:**
  - Content layer for the 10 public pages, per-page metadata and JSON-LD.
  - robots/sitemap/manifest, OG and Twitter images.
  - noindex controls (meta tags and `X-Robots-Tag`), custom 404 and error pages, URL hygiene (`/daily/<invalid>` → 404, legacy redirect).
  - Consent-gated GA4/GTM.
- **Contact:** contact form and backend endpoint (stored, optionally forwarded, honeypot, rate limit).
- **Performance:**
  - Fonts trimmed to 3 preloaded files.
  - Signed-in header code-split; tooltip and toast providers moved into the app layout.
  - `GET /auth/session` (no 401 noise for anonymous visitors); `/rooms/current` and `/games/current` return `200 null` when idle.
  - Hard navigation on sign-out, which clears the router cache of private pages.
- **Security:** script-independent CSP directives; no access logs; WebSocket ticket lines filtered from logs.
- **Production:**
  - `docker-compose.prod.yml` with an internal data network and a one-shot `migrate` job.
  - Caddyfile, `.env.production.example`, Makefile with backup/restore and ingestion targets.
- **Tests:** ingestion transformer/validator unit tests and DB-backed duplicate-resolution tests; SEO unit tests; session endpoint tests.

## External configuration still required (owner)

These need your accounts or decisions. Nothing here is invented or committed.

**Free hosting route** (step by step in `DEPLOYMENT_FREE.md`):
- A GitHub repository (private is fine) containing this project.
- A **Neon** project: its direct connection string goes into Render's `DATABASE_URL`. Load the data with `make cloud-import`.
- A **Render** account: create the Blueprint from `render.yaml`, then enter `FRONTEND_URL` and `CORS_ORIGINS`.
- A **Vercel** account: Root Directory `frontend`; set `BACKEND_INTERNAL_URL`, `API_PROXY_SECRET` (copied from Render) and `NEXT_PUBLIC_WS_URL`.
- Optional: a **Google Cloud** OAuth client (redirect URI `https://<site>/api/v1/auth/google/callback`). Its id and secret go on Render. Publish the Google app so that everyone, not only test users, can sign in.
- Optional, recommended: a **Brevo** API key and a verified sender (`EMAIL_API_KEY`, `EMAIL_FROM` on Render), for password resets.
- For the monthly football data update: GitHub repository secrets `NEON_DATABASE_URL` and `WIKIMEDIA_USER_AGENT`, and optionally `RENDER_DEPLOY_HOOK_URL` (`DEPLOYMENT_FREE.md`, *Updating*). Until they are set, the workflow skips itself.

**Docker server route**, and settings both routes share:

1. **Server, domain and DNS.** A/AAAA records for `SITE_DOMAIN` (and aliases); ports 80/443 open.
2. **`.env.production`**:
   - `SECRET_KEY`, `POSTGRES_PASSWORD`, optionally `DAILY_SEED_SECRET`. Generate them; never reuse development values.
   - SMTP provider credentials and `EMAIL_FROM` (needed for verification and password-reset e-mails).
3. **`WIKIMEDIA_USER_AGENT`** with your real contact details, before running imports.
4. **Operator identity.** Set `NEXT_PUBLIC_SITE_OPERATOR` (and optionally `NEXT_PUBLIC_CONTACT_EMAIL`), and have `/privacy` and `/terms` reviewed for your jurisdiction.
5. **Optional:**
   - GA4 or GTM id; Search Console and Bing verification tokens (or DNS verification);
   - `CONTACT_INBOX_EMAIL`; an X/Twitter handle.
6. **Operations:** off-site, encrypted backup storage and a cron for `make prod-backup`; an uptime monitor.

## Known issues and limitations

| Item | Notes |
|---|---|
| Account deletion and data export are not self-service | The privacy policy directs users to the contact form; an operator handles requests manually (SQL). A settings-page flow is the top follow-up |
| CSP has no `script-src` | Nonce-based script CSP needs per-request rendering, which conflicts with static prerendering. The script-independent directives are set |
| No admin UI | Contact messages, merge candidates and ingestion jobs are reviewed with SQL or the CLI |
| Redis has no password | It is reachable only on the internal Docker network. Add `requirepass` plus a credentialed `REDIS_URL` if you move Redis elsewhere |
| No browser E2E suite in CI | The real-browser flow was verified with a scripted headless Chrome run, not a committed Playwright suite. There is no CI pipeline config yet |
| English only | The content layer is i18n-ready. `hreflang` should be added only with real translations |
| Lab-only performance data | Field Core Web Vitals appear in Search Console after launch |
| Football snapshot not committed | Intentional: `database/seeds/*.jsonl.gz` is git-ignored because it is the whole football database. Create one with `make snapshot-export`; `make cloud-import` loads it into Neon |
| Free-plan limits | Render's free API sleeps after ~15 idle minutes (first request then takes up to a minute; the site says so). Render's free Key Value loses its data on restart (only short-lived state lives there). Neon: 1 GB and 100 compute-hours a month. Vercel Hobby is non-commercial only. Details in `DEPLOYMENT_FREE.md` |
| Guests are tied to one browser | A guest has no password, so their games cannot be opened on another device. Signing up is the way to keep them |
| Signing in to an *existing* account from a guest session | Switches to that account; the guest's games are not merged into it (registering a *new* account or Google sign-in for a new account does keep them) |
| Preview deployments cannot play | Intentional: the API refuses requests without the production proxy secret, so previews never touch production data |
| `make` on Windows | Not installed by default. Every target has a plain-command equivalent (`ENVIRONMENT_SETUP.md`) |
| Duplicate footballers across selections | Allowed on purpose: two selectors may pick the same footballer for different targets (see `GAME_RULES.md`) |

## Next implementation tasks

1. Self-service account deletion and data export (settings page + API + tests).
2. Optionally merge a guest's daily results into an existing account when that guest signs in to it.
3. CI pipeline: ruff, pytest (with Postgres/Redis services), vitest, tsc, eslint, a production build and `seo-check.mjs`.
4. Playwright end-to-end tests for sign-in, a daily round and a two-player private game.
5. A small admin area: contact inbox, merge-candidate review, ingestion job status.
6. Add the repository secrets for the monthly *Update football data* workflow, then re-check the difficulty bands in the data-quality report after a few months of play.
7. After launch: Search Console monitoring and content refreshes based on real queries (`SEO_STRATEGY.md` §10).
