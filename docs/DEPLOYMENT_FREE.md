# Free hosting: Vercel + Render + Neon

This guide puts the whole site online at no cost. The other route is a single Docker server, described in [DEPLOYMENT.md](DEPLOYMENT.md).

```
Browser ──► Vercel (Hobby)  website: pages, assets, robots.txt, sitemap.xml
   │            │ /api/*  forwarded by frontend/proxy.ts with a shared secret + the visitor's IP
   │            ▼
   └─ wss ──► Render (free web service)  API + WebSocket + background jobs, one process
                 │                │
                 ▼                ▼
          Neon (free Postgres)   Render Key Value (free, in-memory)
```

- **The browser only ever talks to your Vercel address**, except for the live-game WebSocket, which connects to Render directly with a single-use ticket.
- Because `/api` stays on the same address as the site, the session cookie is first-party and the same CSRF and cookie rules apply as on the Docker stack.
- **The API rejects direct calls.** Every `/api` request without the shared `API_PROXY_SECRET` gets a 404. So nobody can call Render directly to dodge the per-IP rate limits. `/health` and `/ws` stay reachable.
- **Nothing secret is stored in the repository.** Every key is typed into the Vercel, Render, Neon, Google or Brevo dashboards.

## What you need

Free accounts, all created by you:

| Service | Used for | Required |
|---|---|---|
| GitHub | Holds the code; Vercel and Render deploy from it. A private repository is fine | ✓ |
| [Neon](https://neon.com) | PostgreSQL database | ✓ |
| [Render](https://render.com) | API, WebSocket, background jobs, Key Value (Redis) | ✓ |
| [Vercel](https://vercel.com) | The website | ✓ |
| [Google Cloud](https://console.cloud.google.com) | "Continue with Google" | optional |
| [Brevo](https://www.brevo.com) (or [Resend](https://resend.com)) | Verification and password-reset e-mails | optional, recommended |

You also need Docker on your own computer, to load the football data into Neon (step 2).

None of the steps below needs a paid plan. Check each provider's current free-plan terms before you launch, because they change from time to time.

## 1. Push the code to GitHub

The project folder is already a git repository. `.gitignore` keeps `.env` files, dumps and football data snapshots out of it.

1. Create an empty repository on GitHub (private is recommended).
2. Push the code:
   ```bash
   git add .
   git commit -m "Initial commit"
   git remote add origin https://github.com/<you>/<repo>.git
   git push -u origin main
   ```
3. Check that `git status` lists no `.env` file before you push.

## 2. Database: Neon

1. Create a Neon project.
   - Pick the region that matches the Render region (step 3). `render.yaml` uses **Singapore**, which matches Neon's **AWS Asia Pacific 1 (Singapore)**, `ap-southeast-1`.
   - For Europe, use Render **Frankfurt** with Neon **AWS Europe Central 1 (Frankfurt)**.
   - Each database query crosses between the two services, so a region mismatch makes every page slower.
2. Open **Connect** and turn **Connection pooling off**, then copy the connection string. It looks like `postgresql://user:password@ep-xxxx.region.aws.neon.tech/neondb?sslmode=require…`.
   - It must be the *direct* string: its host has **no** `-pooler` in it. The API keeps its own connection pool, and its prepared statements do not work through Neon's pooler.
   - Paste the string exactly as shown. The API converts it for its driver itself.
3. Load the football data. Use the local stack, which already has the data (see [ENVIRONMENT_SETUP.md](ENVIRONMENT_SETUP.md)):
   ```bash
   make snapshot-export                                    # writes database/seeds/wikidata_snapshot.jsonl.gz
   make cloud-import CLOUD_DATABASE_URL='<Neon direct connection string>'
   ```
   `cloud-import` creates the tables (migrations), loads the snapshot and builds the game features in Neon. It does not print the connection string, and the string is not saved anywhere.

   Without `make` (for example in Windows PowerShell), run these from the project folder:
   ```powershell
   docker compose exec backend python -m ingestion.run_import export-snapshot --path /database/seeds/wikidata_snapshot.jsonl.gz
   $env:DATABASE_URL = '<Neon direct connection string>'
   docker compose run --rm -e DATABASE_URL backend alembic upgrade head
   docker compose run --rm -e DATABASE_URL backend python -m ingestion.run_import import-snapshot --path /database/seeds/wikidata_snapshot.jsonl.gz
   docker compose run --rm -e DATABASE_URL backend python -m ingestion.run_import features
   Remove-Item Env:DATABASE_URL    # important: otherwise the local stack would use Neon too
   ```
   - The snapshot holds the whole football database. Never commit it or share it. `.gitignore` already excludes it.
   - The current data (about 6,400 players) takes roughly 145 MB, inside Neon's free storage.

## 3. API: Render

1. In Render, choose **New → Blueprint**, connect your GitHub repository and select it. Render reads [`render.yaml`](../render.yaml) from the repository root.
   - It creates the web service **gtf-api**, built from `backend/Dockerfile`, and the Key Value instance **gtf-redis**.
   - Both services run in **Singapore**. For another region, change `region:` on **both** entries in `render.yaml` (`oregon`, `ohio`, `virginia`, `frankfurt` or `singapore`) and push before creating the Blueprint. The API and Key Value must share a region, and it should match Neon's.
2. Render asks for the values marked `sync: false`:

   | Variable | Value |
   |---|---|
   | `DATABASE_URL` | The Neon direct connection string from step 2 |
   | `FRONTEND_URL` | Your site's address, e.g. `https://guess-the-footballer.vercel.app` (no trailing slash). Decide the Vercel project name now. A project named `X` gets `https://X.vercel.app` if that name is free; correct the value later if Vercel gives a different address |
   | `CORS_ORIGINS` | The same address as `FRONTEND_URL` (add your own domain later, comma-separated) |
   | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Leave empty for now (step 5) |
   | `EMAIL_API_KEY`, `EMAIL_FROM` | Leave empty for now (step 6) |
   | `WIKIMEDIA_USER_AGENT` | Optional here: only data imports from Wikidata use it. If set: `GuessTheFootballer/1.0 (https://<your site>; <your contact e-mail>)` |

   - `SECRET_KEY`, `DAILY_SEED_SECRET` and `API_PROXY_SECRET` are generated by Render.
   - `REDIS_URL` is wired to the Key Value instance automatically.
3. Create the Blueprint. The first deploy builds the image. Each start runs the database migrations and then the API, with the background jobs inside the same process.
4. Open the service page and copy:
   - its address, e.g. `https://gtf-api.onrender.com`;
   - **Environment → `API_PROXY_SECRET`**: you need its value in Vercel.
5. Check the service:
   ```bash
   curl https://gtf-api.onrender.com/health                  # {"status":"ok"}
   curl -i https://gtf-api.onrender.com/api/v1/auth/session  # 404: direct API calls are refused
   ```

## 4. Website: Vercel

1. In Vercel, choose **Add New → Project** and import the same GitHub repository.
2. Set **Root Directory** to `frontend`. The framework is detected as Next.js; keep the default build settings.
3. Before deploying, add these **Environment Variables**. Tick only **Production**, so preview deployments never reach the production API:

   | Variable | Value |
   |---|---|
   | `BACKEND_INTERNAL_URL` | The Render address, e.g. `https://gtf-api.onrender.com` |
   | `API_PROXY_SECRET` | The value copied from Render |
   | `NEXT_PUBLIC_WS_URL` | `wss://gtf-api.onrender.com/ws` |
   | `NEXT_PUBLIC_SITE_URL` | Your site's address, the same as `FRONTEND_URL` on Render. If left empty, the project's production `vercel.app` address is used |
   | `NEXT_PUBLIC_SITE_OPERATOR`, `NEXT_PUBLIC_CONTACT_EMAIL` | Who runs the site and how to reach you. Shown on the legal pages; recommended before launch |

   Optional variables work exactly as in [DEPLOYMENT.md](DEPLOYMENT.md#configuration-reference-production):
   - `NEXT_PUBLIC_GOOGLE_SITE_VERIFICATION` and `NEXT_PUBLIC_BING_SITE_VERIFICATION`
   - `NEXT_PUBLIC_GA_MEASUREMENT_ID` or `NEXT_PUBLIC_GTM_ID`
   - `NEXT_PUBLIC_TWITTER_HANDLE`
   - `NEXT_PUBLIC_ALLOW_INDEXING=false`, to keep the site out of search engines until launch.
4. Deploy. If Vercel's address differs from the `FRONTEND_URL` you gave Render, fix `FRONTEND_URL` and `CORS_ORIGINS` on Render. Render redeploys when you save.
5. `NEXT_PUBLIC_*` values are built into the pages. After changing one, **redeploy** the Vercel project.

**Preview deployments.** Vercel builds a preview for every branch and pull request.
- They are never indexed: the site detects them and serves `Disallow: /` and `noindex`.
- They have no `API_PROXY_SECRET`, so the API refuses them, and their games will not load. That is intended.
- To stop building previews, use the **Ignored Build Step** option in the Vercel project's settings.

## 5. Sign in with Google (optional)

1. In the [Google Cloud Console](https://console.cloud.google.com), create a project.
2. Open **Google Auth Platform** (formerly the OAuth consent screen).
   - Fill in the app name, a support e-mail and your site's address.
   - Audience: **External**.
   - The app asks only for the `openid` and `email` scopes, which are non-sensitive.
   - While the app's publishing status is **Testing**, only the test users you list can sign in. Choose **Publish app** to open it to everyone.
3. Go to **Clients → Create client** and choose **Web application**.
   - **Authorised JavaScript origins:** `https://<your site>`.
   - **Authorised redirect URIs:** `https://<your site>/api/v1/auth/google/callback`.
   - Use your Vercel address, not Render's: Google sends the visitor back to the site, which forwards the request to the API.
4. Copy the client ID and secret into `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` on Render, then save.
   - The "Continue with Google" button appears on the sign-in and sign-up pages once the API reports Google as available. No Vercel change is needed.
5. To use a custom domain later, add its origin and redirect URI to the same client.

How sign-in behaves:
- A guest who signs in with Google keeps their games, and their daily streak starts.
- An existing account with the same, verified e-mail address is linked to the Google sign-in.
- An unverified account with that address is taken over safely: its password is removed and all its sessions end, so whoever registered the address first cannot keep access.

## 6. E-mail (optional, recommended)

Render's free plan blocks the SMTP ports, so the API sends e-mail through an HTTPS API instead. `render.yaml` already sets `EMAIL_PROVIDER=brevo`.

**Brevo** (free plan: 300 e-mails a day):
1. Add and verify a sender address under **Senders, Domains & Dedicated IPs**.
2. Create an API key under **SMTP & API → API Keys**.
3. On Render, set:
   - `EMAIL_API_KEY` to the key;
   - `EMAIL_FROM` to `Guess the Footballer <the verified address>`.

**Resend** instead:
- Set `EMAIL_PROVIDER=resend` and use a Resend API key.
- Resend only delivers to other people once you verify a domain you own.

Without e-mail the site still works:
- Guests and Google sign-in need no e-mail.
- E-mail verification is off by default (`REQUIRE_EMAIL_VERIFICATION=false`).
- But password-reset e-mails cannot be sent, and contact-form messages are only stored in the database.

## 7. Verify

```bash
curl -s https://<your site>/api/v1/auth/session      # {"authenticated":false,"user":null}
curl -s https://<your site>/robots.txt               # Sitemap: https://<your site>/sitemap.xml
cd frontend && node scripts/seo-check.mjs https://<your site>
```

Then in a browser:
1. Open `/daily` in a private window. You play straight away as a guest named after a footballer (e.g. "Zidane #48213"). The banner explains that streaks are saved only with an account.
2. Make a guess. The first request after a quiet period can take up to a minute while Render wakes the API ("Waking up the game server…").
3. Create an account, or use **Continue with Google**. Your guest games are kept and the streak starts.
4. The dot next to your name in the header turns **green** ("Live connection"), which confirms the WebSocket. Open a private room in a second browser and play a short game.

## Free-plan limits

| Limit | What it means here |
|---|---|
| **Render free web service sleeps** after about 15 minutes without requests | The first visitor after a quiet spell waits up to about a minute; the site says "Waking up the game server…". Background jobs run only while the API is awake. Daily puzzles are created on demand, so nothing is missed |
| **Render: 750 free instance hours per workspace per month** | Enough for one service awake around the clock. Don't run other free services in the same workspace if you keep this one awake |
| **Render: 512 MB memory, one instance** | Fine for this API and data set. That is why `WEB_CONCURRENCY=1` |
| **Render free Key Value keeps nothing on restart** (in-memory, small, one per workspace) | It only holds short-lived state: rate limits, WebSocket tickets, the matchmaking queue. Sessions, accounts and games live in Postgres. After a restart, players waiting in quick match simply queue again |
| **Neon free: 1 GB storage and 100 compute-hours per project per month**; the database sleeps after 5 minutes idle | Health checks never touch the database. The background jobs run only after real visits (`activity:site`) or live games (`activity:multiplayer`), so Neon can sleep when nobody plays. Waking takes well under a second |
| **GitHub Actions:** free for public repositories; private ones get 2,000 minutes a month | The monthly football data update takes roughly 15–60 minutes and keeps Neon awake only while it runs |
| **Vercel Hobby is for non-commercial use only** | Ads, sponsorship or paid features require Vercel Pro. That costs money, so decide before you monetise |
| **E-mail:** Brevo 300 a day, Resend 100 a day | Plenty for verification and password resets |

**Keeping the API awake (optional).**
- An uptime monitor that calls `https://gtf-api.onrender.com/health` every 10 minutes removes the cold start. UptimeRobot's free plan works.
- It spends about 744 of the 750 monthly hours.
- Ping only `/health`. It does not touch the database or count as site activity, so Neon still sleeps.

## Updating

- **Code:** push to `main`. Vercel and Render deploy automatically, and migrations run when the API starts. If a migration fails, PostgreSQL rolls it back and the deploy is marked as failed in Render.
- **Football data, automatically:** the GitHub Actions workflow *Update football data* (`.github/workflows/discover-players.yml`) runs on the 2nd of every month and can be started by hand (**Actions → Update football data → Run workflow**). It:
  1. imports footballers who have newly reached the bar (30 Wikipedia language editions by default; you can change it when you start a run);
  2. re-checks every known footballer and re-imports those whose Wikidata entry changed (transfers, retirements, new caps);
  3. asks Render to redeploy the API, so it loads the new players.

  Add these in GitHub under **Settings → Secrets and variables → Actions → New repository secret**:

  | Secret | Value |
  |---|---|
  | `NEON_DATABASE_URL` | Required. Neon's **direct** connection string (not the `-pooler` one) |
  | `WIKIMEDIA_USER_AGENT` | Required. `GuessTheFootballer/1.0 (https://<your site>; <your contact e-mail>)`. Wikimedia asks automated clients to identify themselves |
  | `RENDER_DEPLOY_HOOK_URL` | Optional. Render → `gtf-api` → **Settings → Deploy Hook**. Without it, restart the service yourself after a run |

  Without the two required secrets the workflow does nothing and says so in the run summary. The run summary shows only counts, never footballer names.
- **Football data, by hand:** refresh your local data, then run `make snapshot-export` and `make cloud-import CLOUD_DATABASE_URL='…'`. Restart the Render service (**Manual Deploy → Restart service**) so the API reloads the players.
- **Secrets:**
  - To rotate `API_PROXY_SECRET`, generate a new value on Render, put the same value in Vercel, then redeploy both.
  - `SECRET_KEY` signs nothing long-lived: sessions are stored server-side.
  - Changing `DAILY_SEED_SECRET` changes which footballers future daily puzzles pick.

## Backups

Neon keeps a short restore history on the free plan. For your own copies, dump the database with Docker (the `postgres:17` image includes `pg_dump`):

```bash
mkdir -p backups
docker run --rm -e DATABASE_URL postgres:17 sh -c 'pg_dump "$DATABASE_URL" -Fc' > backups/neon-$(date +%Y%m%d).dump
```

- Set `DATABASE_URL` in your shell first, as in step 2.
- The dump contains e-mail addresses and password hashes. Keep it private, off shared drives and out of git: `backups/` is git-ignored.

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Game pages say "Couldn't start a guest game" | Vercel cannot reach the API. Check `BACKEND_INTERNAL_URL` (no trailing `/api`) and that `API_PROXY_SECRET` is identical on both sides. A direct `curl …/health` on Render should work |
| Render deploy fails at `alembic upgrade head` | `DATABASE_URL` is wrong, or it is the `-pooler` string. Use Neon's direct connection string |
| Errors mentioning prepared statements | Same cause: the pooled Neon string. Switch to the direct one |
| Header dot stays amber ("Reconnecting…") | `NEXT_PUBLIC_WS_URL` is missing or not `wss://…/ws` (redeploy Vercel after fixing it), or `FRONTEND_URL`/`CORS_ORIGINS` on Render don't match the address in the browser. The WebSocket origin check refuses other sites |
| Google says `redirect_uri_mismatch` | The redirect URI in the Google client must be exactly `https://<your site>/api/v1/auth/google/callback`, the same address as `FRONTEND_URL` |
| No "Continue with Google" button | `GOOGLE_CLIENT_ID` or `GOOGLE_CLIENT_SECRET` is missing on Render |
| Only some people can use Google sign-in | The Google app is still in **Testing**. Publish it (step 5) |
| No e-mails arrive | `EMAIL_API_KEY` or `EMAIL_FROM` is missing, or the sender is not verified. The Render logs show `email_not_sent_api_key_missing`, or `email_send_failed` with the provider's HTTP status (never the message or the address) |
| Daily page says no footballers are available | Step 2's import was skipped or failed. Run `make cloud-import …`, then restart the Render service |
| A custom domain was added | Update `FRONTEND_URL`, `CORS_ORIGINS` (Render) and `NEXT_PUBLIC_SITE_URL` (Vercel), plus the Google client's URIs, then redeploy |
