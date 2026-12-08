# Architecture

## Overview

```mermaid
flowchart LR
  B[Browser] -- HTTPS / WSS --> C[Caddy<br/>TLS, compression, routing]
  C -- "pages, assets" --> F[Next.js server<br/>frontend]
  C -- "/api/*, /ws" --> A[FastAPI<br/>backend]
  A --> P[(PostgreSQL<br/>football + game schemas)]
  A <--> R[(Redis<br/>rate limits, tickets,<br/>events, queue)]
  W[Worker<br/>periodic jobs] --> P
  W <--> R
  I[Ingestion CLI<br/>one-off jobs] --> P
  I -- "Wikidata / Wikipedia APIs" --> X((Wikimedia))
```

| Component | Tech | Responsibility |
|---|---|---|
| **Frontend** (`frontend/`) | Next.js 16 App Router, TypeScript, Tailwind CSS v4, Radix UI, TanStack Query, Zustand | Public SEO pages, which are statically prerendered. The game app (guests and accounts) renders in the browser. |
| **Backend** (`backend/app`) | FastAPI, SQLAlchemy 2 (async), Pydantic v2, Alembic | REST API, WebSocket endpoint, authentication, and **all game rules and secrecy** |
| **Worker** (`backend/app/workers`) | Same codebase, `python -m app.workers.main` | Turn timeouts, matchmaking, room expiry, daily pre-generation, leaderboards, session cleanup |
| **Ingestion** (`backend/ingestion`) | Same codebase, CLI | Imports football data from Wikidata/Wikipedia into the `football` schema |
| **PostgreSQL 17** | `football` schema, `game` schema | Football facts (private) and gameplay/user data |
| **Redis 7** | | Rate-limit counters, WebSocket tickets, the cross-instance event channel, the live matchmaking queue, job locks |
| **Caddy 2** (production) | | Automatic HTTPS, HTTP/3, zstd/gzip, canonical-host redirects. Routes `/api/*` and `/ws` to the backend and everything else to Next.js. Writes no access logs. |

**Free hosting variant** ([DEPLOYMENT_FREE.md](DEPLOYMENT_FREE.md)). There is no Caddy:
- Vercel serves the frontend, and `proxy.ts` forwards `/api/*` to the API on Render. Each forwarded request carries the shared `API_PROXY_SECRET` and the visitor's IP.
- The backend's `ProxyGuardMiddleware` answers `404` to `/api` requests without the secret, and only takes the client IP from requests that have it.
- The browser opens the WebSocket on Render directly (`NEXT_PUBLIC_WS_URL`), authenticated by a single-use ticket and checked against the Origin allow-list.
- The worker's jobs run inside the API process (`RUN_WORKER_IN_API=true`). PostgreSQL is Neon, and Redis is Render's free in-memory Key Value.

## Design principles

1. **The backend is the only authority.**
   - Every rule, permission and secret is enforced in FastAPI.
   - The frontend never hides secret data with CSS or JavaScript, because it never receives it.
2. **Secrecy by projection.**
   - Game state reaches a client only through `app/services/multiplayer/projection.py`, which builds a per-viewer view.
   - The guesser never receives their own target's identity, facts or evidence until the game ends.
   - Daily feedback describes the *relationship* between a guess and the answer, never the answer itself.
3. **Unknown is not "No".**
   - Missing football data yields `unknown` answers, and similarity ignores unknown attributes by renormalising the weights.
   - "No" requires positive knowledge, for example a known position list without "goalkeeper".
4. **One multiplayer engine.**
   - Private rooms and matchmaking both create a `rooms` row and a `game_sessions` row, and run the same engine (`app/services/multiplayer/engine.py`).
   - Matchmaking only decides *who* ends up in the room.
5. **Configuration over code.**
   - Gameplay numbers live in `app/core/game_config.py` and can be overridden with `GAME_CONFIG_JSON`.
   - Infrastructure comes from environment variables, and secrets are never committed.

## Backend structure

```
backend/app/
├── main.py              app factory: middleware, routers, exception handlers, lifespan
├── api/                 health probes + /api/v1 routers (auth, users, daily, rooms, games, matchmaking, contact)
├── core/                settings, game_config, logging, errors, rate limiting, security-header middleware
├── db/                  async engine/session, Redis client
├── models/              SQLAlchemy models: models/football/* and models/game/*
├── schemas/             Pydantic request/response models
├── security/            password hashing (Argon2id), sessions, cookies, CSRF, auth dependencies
├── services/
│   ├── football/        player profiles, facts, search, similarity, feature building
│   ├── daily/           challenge selection, ranking, feedback
│   ├── multiplayer/     rooms, matchmaking, engine, questions, projection, derangement, notify
│   └── stats/           statistics, achievements, leaderboards
├── websocket/           /ws endpoint, tickets, connection manager, action handlers, events
└── workers/             periodic job runner and jobs
```

### Request lifecycle

1. **`RequestContextMiddleware`** assigns a request id, logs method, path, status and duration (never IPs or query strings), and adds security headers to every response, including `X-Robots-Tag: noindex`.
2. **CSRF check:** unsafe methods must send `X-CSRF-Token` matching the `gtf_csrf` cookie.
3. **Session:** the `gtf_session` cookie is hashed (SHA-256) and looked up in `game.auth_sessions`.
4. **Rate limit:** a fixed window in Redis, keyed by IP or user.
   - Every API request also refreshes the `activity:site` marker in Redis (15 min).
   - Room, game and matchmaking requests, and WebSocket actions other than ping, refresh `activity:multiplayer` (30 min).
5. **The service layer runs inside one database transaction.**
   - Game mutations lock the `game_sessions` row (`SELECT … FOR UPDATE`) and check phase and turn.
   - They then apply the change, bump `version` and commit.
   - Lock order is always session → room, so engine and room operations cannot deadlock.
6. **Push:** after commit, `notify_game` / `notify_room` publish to the Redis channel `gtf:events`.

### Realtime

```mermaid
sequenceDiagram
  participant B as Browser
  participant A as Backend instance A
  participant R as Redis
  participant A2 as Backend instance B
  B->>A: POST /api/v1/auth/ws-ticket
  A->>R: store hash(ticket) → user (30 s)
  A-->>B: ticket
  B->>A2: WSS /ws?ticket=… (Origin checked)
  A2->>R: redeem ticket (single use)
  Note over B,A2: socket registered for the user on instance B
  B->>A: POST /games/{id}/questions (REST)
  A->>A: commit, then build each participant's own projection
  A->>R: PUBLISH gtf:events (one event per recipient)
  R-->>A2: events
  A2-->>B: game.state (this player's view only)
```

- After committing a change, the instance that made it builds **each participant's own projection**, using the same code as the REST endpoints. It publishes one event per recipient to `gtf:events`, so a push can never contain more than that player's REST call would.
- Every backend instance subscribes to `gtf:events` and delivers events to the sockets it holds, so the API scales horizontally behind Caddy.
- Pushes are best-effort: a failed push never fails the action, and clients resync after reconnecting.
- Clients send heartbeats and reconnect with exponential backoff and a fresh ticket. They refetch state after reconnecting, and ignore snapshots with an older `version`.

### Worker

`python -m app.workers.main` runs periodic jobs. Each job takes a Redis lock, so running several worker replicas is safe. With `RUN_WORKER_IN_API=true`, the same jobs run as a task inside the API process instead (hosts without a separate worker service).

Jobs run only while the site is in use. Each job checks an activity marker before it takes its lock, so on an idle site the database is never queried and a serverless database like Neon can sleep. Nothing is lost while the jobs are idle:
- Daily challenges are created on demand when a day has not been pre-generated.
- Overdue turn deadlines are caught up as soon as anyone opens a room or game again. That request refreshes `activity:multiplayer`, and `game_ticker` then processes every overdue game in deadline order.

| Job | Every | Purpose |
|---|---|---|
| `game_ticker` | 1 s | Enforce selection, turn and answer timeouts; auto-pick; finish stalled games |
| `matchmaker` | 1 s | Form matches from the Redis queue (partial matches after 15 s) |
| `room_expiry` | 60 s | Close idle rooms |
| `daily_pregenerate` | 10 min | Create today's and tomorrow's daily challenges ahead of time |
| `leaderboards` | 5 min | Rebuild the materialised leaderboard rows |
| `session_cleanup` | 1 h | Delete sessions and e-mail tokens that expired or were revoked more than 7 days ago |
| `guest_cleanup` | 1 h | Delete guests older than a day that have no live session or never played a daily game. Guests who took part in a multiplayer game, own a room or sit in one are kept, so other players' history stays intact. A browser whose guest was removed gets a 401, re-checks its session and starts a new guest |

Markers: `game_ticker`, `matchmaker` and `room_expiry` need `activity:multiplayer`; the other jobs need `activity:site`.

## Frontend structure

```
frontend/
├── app/
│   ├── (marketing)/     public, indexable pages: static Server Components built from content/
│   ├── (auth)/          login, register, password reset, e-mail verification (noindex)
│   ├── (app)/           the game app, for guests and accounts (noindex): dashboard, daily, play, room, game, profile, leaderboard, settings
│   ├── layout.tsx       root layout: fonts, skip link, header/footer, providers, consent-gated analytics
│   ├── robots.ts · sitemap.ts · manifest.ts · opengraph-image.tsx · not-found.tsx · error.tsx
├── content/en/          all public copy (i18n-ready dictionary)
├── components/          ui/ primitives, marketing/, app/, auth/, daily/, game/, multiplayer/, profile/
├── lib/                 api client, queries, realtime client, SEO helpers, structured data, routes, consent
└── proxy.ts             URL hygiene (404 for unknown /daily/<x>) and, on free hosting, /api forwarding with the proxy secret
```

### Public pages

- Server Components, prerendered at build time. Metadata comes from `pageMetadata()` and structured data from `lib/structured-data.ts`.
- They fetch nothing private and ship little JavaScript. The signed-in parts of the header are a lazily loaded chunk.
- See `docs/SEO_STRATEGY.md`.

### Game app (guests and accounts)

- `(app)/layout.tsx` wraps pages in `<AuthGate>`, which renders only in the browser. The prerendered shell is a skeleton with no data.
- When `/auth/session` reports no session, `<AuthGate>` calls `POST /auth/guest` once. The visitor plays at once as a guest named after a footballer.
  - The names come from a fixed list in the code (`app/services/guest_names.py`), never from the football database.
  - If the API is still waking up, the gate says so after a few seconds. If guest creation is rate-limited, it offers sign-in instead.
- `<GuestBanner>` (daily and leaderboard pages) and the header's "Save progress" button invite guests to create an account or sign in.
- Authorisation stays on the backend: a guest is an ordinary `users` row with `is_guest = true`, and every endpoint applies its normal checks.

**Accounts and guests on the backend:**
- **Streaks.** `record_daily_result(track_streak=not user.is_guest)`.
- **Leaderboards** exclude guests (`AND NOT u.is_guest`).
- **Upgrades.** Registering, or Google sign-in, from a guest session updates that row in place (same id, so games and statistics stay). `rebuild_daily_streak()` then recomputes the streak from the guest's daily wins.
- **Google sign-in** is OpenID Connect with the authorization-code flow (`app/services/google_oauth.py`):
  - PKCE S256, a single-use `state` stored in Redis and bound to the `gtf_oauth_state` cookie, and a nonce.
  - Only relative `next` paths are allowed.
  - Identities are stored in `game.oauth_identities`. The linking rules are in `API.md`.

### Data flow

- TanStack Query owns all server state.
- The realtime client (Zustand store, one socket per tab) mirrors pushed `room.state` and `game.state` snapshots into the query cache, so components only read from queries.
- Mutations go over REST with `client_action_id`s. The WebSocket is used for pushes and heartbeats.

### Accessibility

- Semantic landmarks, a skip link, visible focus styles, and reduced-motion support.
- `aria-live` regions announce daily guess results and game turns or answers to screen readers.
- Colour is never the only signal: temperature has a label as well.

## Security summary

| Area | Measure |
|---|---|
| Passwords | Argon2id; 10–128 characters with weak-password checks; generic login errors (no account enumeration) |
| Sessions | Random tokens; only the SHA-256 hash is stored; `HttpOnly`, `SameSite=Lax`, `Secure` in production; rotation on refresh; other sessions revoked on password reset; a new sign-in revokes the browser's previous session |
| Guests | Created only by an explicit API call; 10 per IP per hour plus a site-wide hourly cap; no e-mail, password, username changes, streaks or leaderboard places; unused guests deleted |
| Google sign-in | PKCE, `state` (single use, cookie-bound) and nonce; issuer, audience, expiry and `email_verified` checked; relative-only redirects; an unverified account with the same e-mail cannot keep access after the real owner signs in with Google |
| Split hosting | `/api` refuses requests without the proxy secret (constant-time comparison), so per-IP limits cannot be bypassed with a forged client IP; the secret only exists in the Vercel and Render settings |
| CSRF | Double-submit token on all unsafe methods |
| WebSocket | Single-use 30-second tickets; Origin allow-list; 8 KiB frame limit |
| Abuse | Per-IP and per-user rate limits; contact-form honeypot; search needs ≥ 2 characters and returns limited results, so the football database cannot be enumerated |
| Secrecy | Per-viewer projections; daily answers revealed only after the attempt ends; no public footballer pages; private pages render no data server-side |
| Headers | `nosniff`, `X-Frame-Options: DENY`, `frame-ancestors 'none'`, `object-src 'none'`, `base-uri 'self'`, `form-action 'self'`, a Referrer-Policy, a Permissions-Policy, and HSTS (Caddy) |
| Privacy in logs | No access logs (Caddy and uvicorn); WebSocket handshake lines filtered; tokens, e-mail bodies and IPs never logged; production logs are structured JSON with request ids |
| Production config | The backend refuses to start in production with the default or a short `SECRET_KEY`, or with `COOKIE_SECURE=false`; API docs are disabled; databases are on an internal network |
