# Database

PostgreSQL 17 with two schemas:

| Schema | Holds | Who writes it |
|---|---|---|
| `football` | Football facts and their provenance: players, clubs, leagues, competitions, trophies, national teams, reference data | The ingestion pipeline (and the feature builder) |
| `game` | Users, sessions, daily challenges, rooms, games, statistics, achievements, leaderboards, contact messages | The API and the worker |

The `football` schema is a **private backend resource**:
- It is never exposed as a browsable list.
- The API serves only what a game needs: name autocomplete with a minimum query length and result cap, per-viewer game projections, and relationship-only daily feedback.

## Conventions

- **Primary keys** are UUIDs. Timestamps are `timestamptz` in UTC.
- **`NULL` means unknown.** For example, a `NULL` club-league year means "unknown", not "always". Code must never read a missing fact as a negative one (see *Unknown is not No* in `ARCHITECTURE.md`).
- **Constraint names** follow a fixed convention (`pk_`, `fk_`, `uq_`, `ck_`, `ix_`), so Alembic autogenerate produces stable migrations.
- **Extensions:** `pg_trgm` (fuzzy name search), created by the initial migration. E-mail and username uniqueness is case-insensitive through unique indexes on `lower(...)`, so `citext` is not required.

## `football` schema

| Table | Purpose |
|---|---|
| `players` | One footballer identity. Key columns: names (`full_name`, `known_as`, `normalized_name`…); birth (with precision); `gender`; `height_cm`; `preferred_foot`; `playing_status` (`active`, `retired` or unknown); `career_start_year`/`career_end_year`; `popularity_score` (from sitelinks); `profile_completeness`; `is_game_eligible`; `merged_into_id` (set on duplicates) |
| `player_aliases` | Alternative names and spellings used by search |
| `player_nationalities` | Citizenship (Wikidata P27) and sporting nationality (P1532), kept distinct |
| `player_positions` | Positions, linked to the hierarchical `positions` table (e.g. CB → DF) |
| `player_club_history` | One row per spell, with start/end years and a loan flag. Repeated spells at a club are separate rows |
| `player_national_teams` | National-team spells, with caps and goals where known |
| `player_competition_history` | Competition participation, independent of club spells |
| `player_trophies` | Trophies and awards the *player* received, with individual awards distinguished from team titles |
| `player_field_provenance` | Which source and record provided each scalar attribute |
| `player_merge_candidates` | Possible duplicate identities flagged for human review |
| `player_features` | **Denormalised game view** rebuilt by `run_import features`: id sets (nationalities, continents, positions, trophies, national teams), years per club/league (weighted by tier and loans), career span, club-history coverage, `popularity_percentile` and `difficulty_tiers` |
| `clubs`, `club_names`, `club_leagues` | Clubs, historical names with validity periods, and league membership over time |
| `competitions`, `competition_names`, `leagues`, `seasons` | Competitions (leagues are competitions with a country and a tier) and their historical names |
| `national_teams` | Representative teams, deliberately separate from clubs |
| `trophies` | Titles and awards |
| `countries`, `continents`, `confederations`, `positions` | Reference data. Continents, confederations and positions are seeded by migration `0002` |
| `data_sources` | Registered sources (Wikidata, Wikipedia) with licence information |
| `source_records` | Raw payloads as retrieved: the staging layer, kept for re-processing and audits |
| `external_ids` | Maps a source id (e.g. a Wikidata QID) to exactly one internal entity |
| `ingestion_jobs`, `ingestion_errors` | Job status, checkpoints, heartbeats and per-record errors |

**Eligibility.** A player is game-eligible when:
- they are not merged into another record;
- they have a nationality, a position and club history;
- they meet the profile-completeness threshold.

Difficulty tiers come from popularity percentiles within the eligible pool, so they adapt as the database grows. See `app/core/game_config.py → DailyConfig.bands`.

## `game` schema

| Table | Purpose |
|---|---|
| `users` | Account or guest: `email` and `username` (unique case-insensitively), Argon2id `password_hash`, `role`, `is_active`, `email_verified_at`, `is_guest`. Guests have no e-mail and no password; Google-only accounts have an e-mail but no password |
| `oauth_identities` | External sign-ins linked to an account: `provider` (`google`), `subject` (Google's stable `sub`), the e-mail Google reported, created and last-login times. No tokens are stored |
| `user_profiles` | Display name, bio, country, favourite club, avatar preset and colour |
| `auth_sessions` | Server-side sessions. **Only the SHA-256 hash** of the cookie token is stored, with expiry, revocation and user agent |
| `email_tokens` | Single-use verification and reset tokens (hash only) |
| `daily_challenges` | The hidden footballer per (`challenge_date`, `difficulty`), unique. **Never serialised to clients**; the answer is revealed only for finished attempts |
| `daily_attempts`, `daily_guesses` | A player's attempt per challenge and each guess, with its rank, similarity and feedback as shown at the time |
| `rooms`, `room_players` | Private and matchmade rooms (`kind`): join code and invite token (both unique and random), owner, `max_players`, status, expiry; members with seats and ready flags |
| `matchmaking_queue` | Durable audit of matchmaking requests (the live queue is in Redis) |
| `game_sessions` | One multiplayer game: `status` (`selecting`, `playing`, `completed` or `abandoned`), current turn, round, `phase_deadline`, `version` (bumped on every change; clients ignore older snapshots) |
| `game_participants` | Players in a game: status (`playing`, `solved`, `failed`, `forfeited` or `left`), seat, questions asked, wrong guesses, timeouts, solve order, score |
| `player_selections` | Who picks for whom (the derangement), the chosen footballer, and whether it was auto-picked on timeout |
| `questions`, `answers` | Questions (structured `template_code` + `params`, or free `text`), and answers (`yes`, `no` or `unknown`) with their `source` (`database`, `selector`, `timeout` or `system`) and, for database answers, the `evidence` |
| `final_guesses` | Final guesses with correctness |
| `game_results` | Final placement, score and bonuses per participant |
| `user_statistics` | Aggregate statistics, updated only inside the transaction that completes a game or daily attempt |
| `achievements`, `user_achievements` | The achievement catalogue (seeded by migration `0002`) and unlocks |
| `leaderboards` | Materialised leaderboard rows per board and period, rebuilt by the worker every 5 minutes |
| `contact_messages` | Contact-form submissions: name, e-mail, topic, message and status (`new`, `read` or `closed`), with an optional link to the user |

Multiplayer **duplicates are allowed on purpose**: two selectors may pick the same footballer for different targets. Each target only learns about their own footballer, so a duplicate reveals nothing and blocking it would hint at others' picks.

## Relationships

```mermaid
erDiagram
  players ||--o{ player_club_history : "spells"
  clubs ||--o{ player_club_history : ""
  clubs ||--o{ club_leagues : "member of"
  leagues ||--o{ club_leagues : ""
  competitions ||--o| leagues : "is a"
  players ||--o{ player_nationalities : ""
  countries ||--o{ player_nationalities : ""
  players ||--o{ player_national_teams : ""
  national_teams ||--o{ player_national_teams : ""
  players ||--o{ player_trophies : ""
  trophies ||--o{ player_trophies : ""
  players ||--|| player_features : "game view"
  players ||--o{ external_ids : "QID etc."
  data_sources ||--o{ source_records : "raw payloads"
  users ||--|| user_profiles : ""
  users ||--o{ auth_sessions : ""
  daily_challenges ||--o{ daily_attempts : ""
  daily_attempts ||--o{ daily_guesses : ""
  rooms ||--o{ room_players : ""
  rooms ||--o{ game_sessions : ""
  game_sessions ||--o{ game_participants : ""
  game_sessions ||--o{ player_selections : "who picks for whom"
  game_sessions ||--o{ questions : ""
  questions ||--o| answers : ""
  game_sessions ||--o{ final_guesses : ""
  game_sessions ||--o{ game_results : ""
```

The `game` schema references `football.players` (daily answers and guesses, selections, final guesses), never the other way round. Deleting a user cascades to their sessions, tokens and profile.

## Important constraints

The database enforces the rules that must never break, whatever the application code does:

| Constraint | Guarantees |
|---|---|
| `ck_player_selections_no_self_assignment` | Nobody is ever assigned their own footballer (the derangement, enforced again in SQL) |
| `uq_player_selections_session_id_selector_user_id`, `…_target_user_id` | Exactly one pick per selector and one footballer per target in each game |
| `uq_game_sessions_active_room` (partial) | At most one active game per room |
| `uq_room_players_active_user` (partial) | A user is in at most one room at a time |
| `uq_matchmaking_queue_waiting_user` (partial) | A user waits in the queue at most once |
| `uq_daily_challenges_challenge_date_difficulty` | One answer per day and difficulty, fixed once chosen |
| `uq_daily_attempts_user_id_challenge_id`, `uq_daily_guesses_attempt_id_player_id` | One attempt per challenge; the same footballer can't be guessed twice |
| `uq_questions_…_client_action_id`, `uq_final_guesses_…_client_action_id` | Idempotent game actions: retries are stored once |
| `uq_answers_question_id` | A question is answered exactly once |
| `ck_rooms_max_players_range` | Rooms hold 2–5 players |
| `ck_external_ids_exactly_one_entity`, `…_entity_type_matches_column` | Each external id maps to exactly one entity of the declared type |
| `ck_players_*`, `ck_player_club_history_*` | Plausible values: careers and spells end after they start, height between 130 and 230 cm, completeness in [0, 1], non-negative goals and caps, a deceased player is not "active" |
| `ck_*_allowed` | Enumerations: statuses, answer values and sources, topics, difficulties |
| `uq_users_email_lower`, `uq_users_username_lower` | Case-insensitive unique e-mail and username |
| `ck_users_account_has_email`, `ck_users_guest_has_no_credentials` | Every non-guest has an e-mail; a guest never has an e-mail or a password, so it cannot be signed in to with a password |
| `uq_oauth_identities_provider_subject`, `uq_oauth_identities_user_id_provider` | A Google account links to at most one user, and a user has at most one Google account |
| `uq_auth_sessions_token_hash`, `uq_email_tokens_token_hash` | Token lookup by hash only |

Uniqueness on history rows uses `NULLS NOT DISTINCT`, so two spells with an unknown start year cannot be duplicated by re-imports.

## Indexes

Beyond primary keys, foreign keys and the unique constraints above:

| Index | Used for |
|---|---|
| `ix_players_normalized_name_trgm`, `ix_player_aliases_normalized_trgm` (GIN, `pg_trgm`) | Fuzzy, accent-insensitive name autocomplete for guesses and selections |
| `ix_clubs_normalized_name_trgm`, `ix_trophies_normalized_name_trgm` (GIN) | Parameter search for structured questions |
| `ix_players_eligible_popularity` | Building the eligible pool and difficulty tiers |
| `ix_player_features_tiers` (GIN on `difficulty_tiers`) | Choosing daily candidates per difficulty |
| `ix_player_club_history_club_years` | "Has played for club X" and club-overlap queries |
| `ix_game_sessions_status_deadline` | The worker's timeout ticker (active games by deadline) |
| `ix_rooms_status_expires` | Room expiry |
| `ix_game_participants_user_status` | "Your current game" |
| `ix_daily_attempts_challenge_status` | Daily statistics |
| `ix_game_auth_sessions_expires_at` | Session cleanup |
| `ix_users_guest_created` (partial, `WHERE is_guest`) | Guest cleanup |
| `ix_source_records_status`, `ix_ingestion_jobs_source_started` | Ingestion progress and resume |

## Migrations

Alembic migrations live in `backend/migrations/versions/`:

| Revision | Change |
|---|---|
| `0001` | Initial schema (both schemas, extensions, indexes) |
| `0002` | Reference data: continents, confederations, positions, data sources, achievements |
| `0003` | `player_club_history` uniqueness includes start/end years (repeated spells) |
| `0004` | `game.contact_messages` |
| `0005` | Guests (`users.is_guest`, nullable `email` and `password_hash` with check constraints) and `game.oauth_identities` for Google sign-in. Its downgrade deletes guests and password-less accounts first |

```bash
make migrate                             # docker compose exec backend alembic upgrade head
make migration MSG="describe the change" # autogenerate from model changes; review before committing
```

**Where migrations run:**
- **Development:** the backend container runs `alembic upgrade head` on start.
- **Production:** a one-shot `migrate` service runs first, and the API starts only after it succeeds.
- **Free hosting (Render):** `scripts/start-single.sh` runs `alembic upgrade head` before starting the API. `make cloud-migrate CLOUD_DATABASE_URL='…'` runs it against Neon from your computer.
- `DATABASE_URL` may be given in the plain form providers show (`postgres://` or `postgresql://…?sslmode=require`). The backend converts it for asyncpg (`postgresql+asyncpg://…?ssl=require`).

## Test database

The test suite uses a separate database, `gtf_test` (created by `database/sql/init/01-init.sql` on first start of the development volume), and Redis DB 15. Tests create and drop their own data, and never touch `gtf`.

## Backups and restore

```bash
make db-backup                                          # dev:  backups/dev-<timestamp>.dump
make prod-backup                                        # prod: backups/prod-<timestamp>.dump
make prod-restore FILE=backups/prod-….dump CONFIRM=yes  # stops API + worker, recreates the DB, restores, migrates, restarts
```

- Dumps use PostgreSQL's custom format (`pg_dump -Fc`), restored with `pg_restore --no-owner`.
- `backups/` is git-ignored. Store copies off the server, ideally encrypted, because dumps contain e-mail addresses and password hashes.
- The football data can be rebuilt from Wikidata, but the `game` schema cannot. Back it up regularly; see `DEPLOYMENT.md`.

## Data-quality reports

Every import writes a Markdown report to `database/documentation/reports/` (`LATEST.md` is the newest). It covers field coverage, eligible players by continent, difficulty tiers, errors and merge candidates. Regenerate it with `make data-report`.
