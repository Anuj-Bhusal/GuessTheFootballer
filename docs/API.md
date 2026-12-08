# API reference

The backend is a FastAPI application. In development the interactive OpenAPI docs are at `http://localhost:8000/docs`; adjust the port if you changed `BACKEND_HOST_PORT`. They are **disabled in production**, as are `/redoc` and `/openapi.json`.

- **REST base path:** `/api/v1`
- **Realtime:** `GET /ws?ticket=…` (WebSocket)

In production, Caddy routes `/api/*` and `/ws` to the backend on the same origin as the website.

## Conventions

### Authentication

- Cookie-based server-side sessions. Logging in sets `gtf_session`, which is `HttpOnly`, `SameSite=Lax`, `Secure` in production, and lasts `SESSION_TTL_DAYS` (30 by default; guests `GUEST_SESSION_TTL_DAYS`).
- **Guests.** Every game endpoint works for a guest session. The web client calls `POST /auth/guest` when a visitor without a session opens a game page. Guests have no e-mail or password; they cannot change their username or password, never appear on leaderboards, and do not build daily streaks. Registering or signing in with Google while a guest session is active turns that guest into the account, keeping its games. Signing in to an existing account ends the guest session.
- Starting a new session (guest, register, login, Google) always revokes the session cookie the browser already had.
- Only a SHA-256 hash of the session token is stored.
- `POST /auth/refresh` rotates the token.
- Passwords are hashed with Argon2id.

### CSRF

Double-submit token for every unsafe method (`POST`, `PATCH`, `PUT`, `DELETE`):

1. `GET /auth/csrf` sets the readable `gtf_csrf` cookie and returns the token.
2. Send the token back in the `X-CSRF-Token` header.

A missing or mismatched token returns `403` with `code: "csrf_failed"`.

### Errors

Every error has the same envelope:

```json
{ "error": { "code": "room_not_found", "message": "Room not found.", "request_id": "…", "details": { } } }
```

| Status | Meaning |
|---|---|
| `401` | Not signed in |
| `403` | Not allowed, or CSRF failure |
| `404` | Not found; also used for resources you may not know exist |
| `409` | Conflict, e.g. a wrong phase or turn |
| `422` | `validation_failed`, with per-field `details` |
| `429` | Rate limited (`rate_limited`), with a `Retry-After` header |

### Idempotency

Game actions accept a `client_action_id`. A retried request with the same id is applied once, and later calls return the same result.

### Headers

Every API response sends `Cache-Control: no-store`, `X-Robots-Tag: noindex, nofollow`, `X-Content-Type-Options: nosniff` and `X-Frame-Options: DENY`, and carries a request id.

### Rate limits

- Fixed windows stored in Redis, counted per client IP, or per user where marked *(user)*.
- Behind Caddy, the client IP comes from `X-Forwarded-For`, which Caddy sets.
- On free hosting (Vercel → Render), the website's proxy adds `X-GTF-Proxy-Secret` and the visitor's IP in `X-GTF-Client-IP`. When `API_PROXY_SECRET` is set, the API answers `404` to any `/api` request without the right secret, and only then trusts `X-GTF-Client-IP`. `/health` and `/ws` are not affected.
- Disabled in the test suite.

## REST endpoints

### Auth: `/api/v1/auth`

| Method | Path | Auth | Limit | Description |
|---|---|---|---|---|
| GET | `/auth/csrf` | – | – | Issue a CSRF token and cookie |
| GET | `/auth/providers` | – | – | Sign-in methods on offer: `{"password": true, "google": bool}` |
| POST | `/auth/guest` | – | 10 / hour, plus a site-wide hourly cap | Start playing without an account: creates a guest named after a footballer (username e.g. `Zidane_48213`, display name `Zidane #48213`) and signs it in. Idempotent: an existing session's user is returned unchanged |
| POST | `/auth/register` | – | 5 / 10 min | Create an account (`email`, `username`, `password`) and sign in. `201`. Called with a guest session, the guest becomes the account (same id, games kept, daily streak rebuilt from its wins) |
| POST | `/auth/login` | – | 10 / 5 min | `identifier` (e-mail or username) + `password`. The same error for unknown users, wrong passwords and accounts without a password |
| POST | `/auth/logout` | session | – | End the session |
| GET | `/auth/me` | session | – | The signed-in user; `401` when signed out |
| GET | `/auth/session` | – | – | Always `200`: `{"authenticated": false, "user": null}` or `{"authenticated": true, "user": {…}}`. The web client uses this on every page load |
| POST | `/auth/refresh` | session | 30 / 5 min | Rotate the session token and extend it |
| POST | `/auth/forgot-password` | – | 5 / 15 min | Always `202`, whether or not the e-mail exists |
| POST | `/auth/reset-password` | – | 10 / 15 min | `token` + new `password`; signs out other sessions |
| POST | `/auth/verify-email` | – | 20 / 15 min | Confirm an e-mail token |
| POST | `/auth/resend-verification` | session | 3 / 15 min (user) | Re-send the verification e-mail |
| POST | `/auth/ws-ticket` | session | 30 / min (user) | Single-use WebSocket ticket, valid for 30 s |
| GET | `/auth/google/start?next=/path` | – | 30 / 10 min | Browser navigation (not XHR): `302` to Google with `state`, `nonce` and PKCE (S256), and sets the short-lived `gtf_oauth_state` cookie. `next` must be a relative path; anything else becomes `/dashboard` |
| GET | `/auth/google/callback` | – | 30 / 10 min | Google returns here. On success: `303` to `next` with a new session. On failure: `303` to `/login?error=google_failed`, `google_cancelled`, `google_unavailable` or `account_disabled`, with no account created or changed |

`MeOut` (returned by register, login, guest, `/auth/me`, `/users/me` and inside `/auth/session`) includes `is_guest`, `has_password` and `providers` (e.g. `["google"]`). `email` is `null` for guests.

**Google sign-in linking**, in order:
1. The Google account (`sub`) is already linked: sign in to that account.
2. An account has the same e-mail, which Google reports as verified: link it and sign in. If that account had never verified its e-mail, its password is removed and its sessions are revoked, so whoever registered the address first loses access.
3. The browser has a guest session: upgrade the guest in place.
4. Otherwise create a new account named after a footballer.

The ID token's issuer, audience (and `azp`), expiry, nonce and `email_verified` claims are checked. The token comes straight from Google's token endpoint over TLS, so, as OpenID Connect allows for the authorization-code flow, its signature is not checked again. Only `sub` and the e-mail address are stored (`oauth_identities`).

### Users, profiles and leaderboards

| Method | Path | Auth | Limit | Description |
|---|---|---|---|---|
| GET | `/users/me` | session | – | Own account and profile |
| PATCH | `/users/me` | session | 20 / 5 min | Update username, display name, bio, country, favourite club and avatar. Guests cannot change the username (`403 guest_account`) |
| POST | `/users/me/password` | session | 5 / 10 min (user) | Change password (needs the current one). `400 no_password` for accounts that sign in with Google only: they set a password through `forgot-password`, which proves control of the e-mail address |
| GET | `/users/me/statistics` | session | – | Daily and multiplayer statistics |
| GET | `/users/me/achievements` | session | – | Achievements with unlock state |
| GET | `/users/{username}` | session | 60 / min | Another player's profile: username, display name, avatar, bio, country, favourite club, member-since date, statistics and achievements. Never e-mail addresses |
| GET | `/leaderboards/{board}` | optional | – | `board`: `daily_score`, `daily_wins`, `daily_streak`, `multiplayer_wins` or `multiplayer_score`. `period`: `all_time` or `weekly`. `limit` 1–100. Guests are never ranked |

### Daily challenge: `/api/v1/daily`

| Method | Path | Auth | Limit | Description |
|---|---|---|---|---|
| GET | `/daily` | session | – | Today's three challenges (Easy, Normal, Hard) and your progress |
| GET | `/daily/search?q=` | session | 120 / min (user) | Name autocomplete for guesses. Needs at least 2 characters and returns a limited result set, so the pool cannot be enumerated |
| GET | `/daily/history` | session | – | Your past daily results (`limit`, `before`) |
| GET | `/daily/{difficulty}` | session | – | Your attempt: guesses with rank, temperature and hints. The answer is revealed only once the attempt is finished |
| POST | `/daily/{difficulty}/guess` | session | 60 / min (user) | `player_id` of the guess. Returns ranked feedback |
| POST | `/daily/{difficulty}/give-up` | session | 10 / min (user) | End the attempt and reveal the answer |

### Rooms: `/api/v1/rooms` (private games)

| Method | Path | Auth | Limit | Description |
|---|---|---|---|---|
| POST | `/rooms` | session | 10 / 5 min (user) | Create a room (`max_players` 2–5). `201` with a join code and invite token |
| GET | `/rooms/current` | session | – | The room you are in, or `null` |
| POST | `/rooms/join` | session | 10 / min (user) + 30 / min (IP) | Join by `code` or `invite_token`. Wrong, malformed and closed codes return the same `404` |
| GET | `/rooms/{room_id}` | member | – | Room state |
| PATCH | `/rooms/{room_id}` | host | – | Change `max_players` (2–5) while the room is open |
| POST | `/rooms/{room_id}/ready` | member | 30 / min (user) | Set your ready flag |
| POST | `/rooms/{room_id}/leave` | member | – | Leave (forfeiting any running game). The lowest remaining seat becomes host; an empty room closes |
| POST | `/rooms/{room_id}/kick` | host | – | Remove a player (`user_id`) while the room is open |
| POST | `/rooms/{room_id}/start` | host | 10 / min (user) | Start the game: everyone ready, at least 2 players |

### Matchmaking: `/api/v1/matchmaking`

| Method | Path | Auth | Limit | Description |
|---|---|---|---|---|
| POST | `/matchmaking/join` | session | 20 / min (user) | Enter the queue (the live queue is in Redis) |
| POST | `/matchmaking/cancel` | session | – | Leave the queue |
| GET | `/matchmaking/status` | session | – | Queue state, or your match once formed |

A formed match creates a normal room and game session. **Matchmaking and private rooms share one engine.**

### Games: `/api/v1/games`

| Method | Path | Auth | Limit | Description |
|---|---|---|---|---|
| GET | `/games/question-templates` | session | – | Structured question catalogue |
| GET | `/games/current` | session | – | Your active game, or `null` |
| GET | `/games/{session_id}` | participant | – | **Your projection** of the game (see "Secrecy" below) |
| GET | `/games/{session_id}/search?q=` | participant | 120 / min (user) | Footballer search for selections and final guesses |
| GET | `/games/{session_id}/options/{kind}?q=` | participant | 120 / min (user) | Parameter options for structured questions: countries, clubs, leagues… |
| POST | `/games/{session_id}/selection` | participant | 60 / min (user) | Pick the footballer for your assigned target |
| POST | `/games/{session_id}/questions` | participant | 60 / min (user) | On your turn, ask a structured question (`template_code` + `param`) or a free-text one (`text`, 3–280 chars) |
| POST | `/games/{session_id}/questions/{question_id}/answer` | selector | 60 / min (user) | Answer a free-text question about the footballer you picked: `yes`, `no` or `unknown` |
| POST | `/games/{session_id}/guess` | participant | 60 / min (user) | Final guess (`player_id`) |
| POST | `/games/{session_id}/leave` | participant | – | Forfeit and leave |

**Secrecy.** Game state is always built per viewer on the server (`app/services/multiplayer/projection.py`):
- A player **never** receives the identity, facts or evidence of the footballer they must guess until the game ends.
- Others' selections are visible only if `reveal_selection_to_others` is enabled.
- The same projection is used for REST and WebSocket pushes.

### Contact and operations

| Method | Path | Auth | Limit | Description |
|---|---|---|---|---|
| POST | `/api/v1/contact` | optional | 5 / hour | Contact form: `name`, `email`, `topic` (`general`, `bug`, `data`, `account`, `privacy` or `other`) and `message` (10–4000 chars). Stored in `game.contact_messages`, and also e-mailed if `CONTACT_INBOX_EMAIL` is set. Submissions with the `website` honeypot filled are silently dropped. `202` |
| GET | `/health` | – | – | Liveness. **Not routed publicly** in production |
| GET | `/health/ready` | – | – | Readiness (database and Redis); `503` when degraded. Used by the container healthcheck |

## WebSocket: `/ws`

### Connecting

1. `POST /api/v1/auth/ws-ticket` returns `{ "ticket": "…", "expires_in": 30 }`. The ticket is single-use, and only its hash is stored in Redis.
2. Open `wss://<site>/ws?ticket=<ticket>`. Tickets avoid putting session cookies or tokens in the URL that matter beyond 30 seconds, and the backend never logs the query string.
3. The `Origin` header must be in `CORS_ORIGINS` or `FRONTEND_URL`. Otherwise the connection closes with **4403**.
4. An invalid or expired ticket closes with **4401**. The client then fetches a new ticket and reconnects with backoff.
5. Frames are JSON text, at most 8 KiB each.

### Frames

```jsonc
// client → server
{ "type": "game.ask", "id": "c-17", "data": { "session_id": "…", "payload": { "template_code": "played_for_club", "param": "…", "client_action_id": "…" } } }
// server → client: acknowledgement of that message
{ "type": "ack", "data": { "id": "c-17", "ok": true, "result": { } } }
{ "type": "ack", "data": { "id": "c-18", "ok": false, "error": { "code": "not_your_turn", "message": "…" } } }
// server → client: push event
{ "type": "game.state", "data": { }, "ts": 1765190000000 }
```

### Client actions

Game actions carry `session_id` plus a `payload` with the same body as the matching REST endpoint, and get the same validation and idempotency:

| Action | Purpose |
|---|---|
| `ping` | Heartbeat (the web client sends one every 25 s) |
| `room.sync` / `game.sync` | Ask for a fresh `room.state` / `game.state` push |
| `game.select` | Pick a footballer for your target |
| `game.ask` | Ask a question |
| `game.answer` | Answer a free-text question |
| `game.guess` | Make a final guess |

### Server events

| Event | Payload |
|---|---|
| `room.state` | The room as seen by the recipient |
| `room.left` | `{room_id, reason}`: you left, were removed, or the room closed or expired |
| `game.state` | The recipient's projection of the game. Includes `version`; clients ignore older versions |
| `matchmaking.matched` | `{room_id, session_id}` |
| `matchmaking.expired` | Your queue ticket timed out |

Events are published through Redis (`gtf:events`), so any backend instance can deliver them to the right socket. Each recipient gets their own projection; nothing is broadcast raw.
