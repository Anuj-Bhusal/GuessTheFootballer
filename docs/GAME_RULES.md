# Game rules

These are the rules as implemented. All numbers are defaults from `backend/app/core/game_config.py` and can be overridden with `GAME_CONFIG_JSON`. The player-facing explanation is the `/how-to-play` page.

## Daily challenge ("Daily Contexto")

There is one hidden footballer per difficulty per day. Days roll over at midnight **UTC**.

| | Easy | Normal | Hard |
|---|---|---|---|
| Maximum guesses | 25 | 20 | 15 |
| Who can be the answer | The ~200 most famous (popularity rank ≤ 200), profile completeness ≥ 0.7, career ending 1995 or later | Popularity rank 1–800 (so legends who retired before 1995 can appear), completeness ≥ 0.6 | Popularity rank 200–3,000, completeness ≥ 0.55 |
| Hints per guess | **Full**: rank, temperature, a status per attribute, and the shared values by name (clubs, leagues, nationalities, awards) | **Partial**: rank, temperature, a status per attribute (match, close, miss or unknown), and whether the answer's career was earlier or later | **Minimal**: similarity, rank and temperature only |
| Score multiplier | ×1 | ×1.5 | ×2 |

### Who can be guessed, and who can be the answer

- **Guessable** (found by search, accepted as a guess, can be a multiplayer secret): a nationality, a birth year or career start, at least one senior football club, and at least one of: a known position, a national team, or a second club. This asks for evidence of a real football career, so an actor or writer whose only football fact is one amateur club is left out. A well-documented player whose position Wikidata does not record is still guessable; their position feedback is "unknown", never "no".
- **Possible daily answer**: guessable, a known position, and either two clubs or a senior national team.
- **Popularity rank** counts down from the possible answer with the most Wikipedia language editions (rank 1). Ranks keep Easy limited to household names however many players are imported.
- With fewer than 1,000 possible answers (`daily.rank_bands_min_pool`, e.g. a fresh development database), the bands use popularity percentiles instead: Easy ≥ 85%, Normal 55–97%, Hard 10–80%.

### Choosing the answer

The answer is deterministic for a given day, which keeps every server in agreement, but unpredictable without the server secret:
- Eligible candidates are ordered by an HMAC of (date, difficulty, player id).
- Players used as any daily answer in the last 90 days are skipped.
- Once stored, a day's answer never changes.

### Ranking

1. Every guess is compared with the answer using weighted, explainable similarity:

   | Attribute | Weight |
   |---|---|
   | Club history (years spent, weighted by league tier, loans × 0.6) | 0.20 |
   | League history (same weighting) | 0.20 |
   | Position | 0.15 |
   | Nationality | 0.15 |
   | Era (career mid-points; a 10-year gap scores about 0.37) | 0.10 |
   | International career | 0.10 |
   | Continent | 0.05 |
   | Honours | 0.05 |

2. An attribute that is **unknown for either player is left out**, and the remaining weights are renormalised. Missing data never counts as a mismatch.
3. The guess is ranked among all eligible players. Rank 1 is the answer.

### Temperature

The thresholds scale with the pool size N:

| Temperature | Rank |
|---|---|
| Correct | 1 |
| On fire | ≤ 10 |
| Hot | ≤ max(50, 3% of N) |
| Warm | ≤ max(150, 15% of N) |
| Cool | ≤ 50% of N |
| Cold | below that |

### Scoring and finishing

- **Score for a win:** `max(100, 1000 − 40 × (guesses − 1)) × multiplier`.
- **Finishing:** the attempt ends when you guess the answer, use your last guess, or give up. Only then is the answer revealed.
- **Streak:** consecutive calendar days with at least one daily win, at any difficulty. It breaks once a full day passes without a win. Streaks are kept for **accounts only**, not for guests (see below).

## Multiplayer (quick match and private rooms)

Quick match and private rooms are **the same game on the same engine**. They differ only in how the 2–5 players get together:

- **Quick match.** Join the queue. A match forms as soon as 5 players are waiting. Once the longest-waiting player has waited 15 s, a smaller match forms with at least 2 players. Queue tickets expire after 5 minutes.
- **Private room.**
  - The host creates a room for 2–5 players and shares the 6-character code or the invite link.
  - Everyone marks themselves ready, then the host starts the game.
  - Idle rooms expire after 60 minutes.
  - The host can remove players before the game starts. If the host leaves, the lowest remaining seat becomes host.

### 1. Selection (120 s)

- A random **derangement** decides who picks for whom. Every player picks a secret footballer for exactly one other player, and nobody picks their own.
- A selector who does not pick in time gets an automatic pick.
- Two selectors may pick the same footballer for different targets. Each target only ever learns about their own footballer, so this is allowed.

### 2. Play: turn by turn

On your turn (90 s) you do **one** of these:

**Ask a question about your own hidden footballer.**
- **Structured questions** are answered instantly from the database. They cover:
  - identity: nationality, continent, confederation, country of birth, born before a year, born in a decade, taller than, left-footed;
  - position: group or specific position;
  - career: club, league, country of club football, active in a decade;
  - status: retired, still playing, deceased;
  - international: international, caps over;
  - honours: individual award.
- A structured question gets **Yes** only from a recorded fact, and **No** only when the data is known to exclude it. Otherwise the answer is **Unknown**. Unknown is never a disguised "No".
- **Free-text questions** (3–280 characters) are answered by the player who picked your footballer: Yes, No or Unknown, within 60 s. If they don't answer in time, the answer is **Unknown**.

**Make a final guess.**
- A correct guess solves your footballer.
- After **3** wrong guesses you are out (*failed*).

**Limits:**
- Each player can ask up to **20** questions. After that only final guesses remain.
- Missing **3** turns in a row forfeits.
- A game ends after at most **40** rounds.

### 3. End and scoring

The game ends when everyone has solved, failed, forfeited or left, or the round cap is reached.

**Solver score:**

```
max(100, 1000 − 30 × questions asked − 100 × wrong guesses)  +  bonus for solve order: 1st +300, 2nd +200, 3rd +100
```

- A player who did not solve scores 0.
- Ranking is by score, with equal scores sharing a place. The winner is the top-ranked solver.
- Selections are revealed to everyone when the game ends. During the game, a player can see what others picked *for other people*, but never their own footballer.

### Fair play

**Secrecy is enforced on the server.**
- The game state sent to each player is built for that player.
- It never contains your own footballer's identity, facts or the evidence behind database answers until the game ends.
- Inspecting the page or the network traffic reveals nothing extra.

**Other protections:**
- Every action is validated against the current phase and turn, and rate-limited.
- Retried actions are de-duplicated with `client_action_id`.

## Guests and accounts

- **No sign-up needed.** A visitor plays every mode at once as a guest named after a footballer plus a number, e.g. "Zidane #48213". This covers the daily challenge, quick match and private rooms, both hosting and joining.
  - The names come from a fixed list of famous players in the code, never from the game's football database, so they hint at no answer.
  - The number keeps each guest name unique.
- **An account is needed only to save daily streaks** and to appear on leaderboards. Guests still get scores, statistics and achievements other than streak milestones.
- **Signing up keeps everything.** If a guest creates an account (e-mail and password) or signs in with Google:
  - The guest becomes that account, with the same games and statistics.
  - The streak is rebuilt from the guest's daily wins, so winning today and then signing up starts a streak of 1.
- **Signing in to an existing account** from a guest session switches to that account. The guest's games stay with the guest.
- **Guest sessions** last 30 days in that browser. A guest cannot sign back in from another device, because there is no password.
- **Cleanup.** A guest that never played is deleted a day after it was created; that covers bounced visits and crawlers. If that visitor returns, they simply get a new guest name. Other guests are deleted once their session ends. Guests who played a multiplayer game are kept, so other players' game history stays complete.

## Achievements and leaderboards

- **Achievements** unlock inside the same transaction as the result that earns them, e.g. first daily win, quick solves, daily streak milestones, multiplayer wins.
- **Leaderboards** (`daily_score`, `daily_wins`, `daily_streak`, `multiplayer_wins`, `multiplayer_score`, each all-time and weekly) are rebuilt every 5 minutes. They show usernames, display names and avatars only, and never include guests.
