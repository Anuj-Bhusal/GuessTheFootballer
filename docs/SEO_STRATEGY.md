# SEO strategy

This document covers how the public website is made discoverable and fast without exposing anything private. It covers keywords, page metadata, technical SEO, structured data, Search Console, analytics, performance, maintenance, and the acceptance checklist.

> **No ranking promises.** This work makes the site technically sound and easy for search engines to understand. Where the site ranks, and how much traffic it gets, depends on competition, links, content quality over time and search-engine decisions. None of that can be guaranteed.

---

## 1. Principles

1. **Only ten pages are public and indexable.**
   - These are the marketing and help pages listed in §3.
   - Everything personal or per-game is `noindex`: dashboard, daily play, multiplayer hub, rooms, games, invites, profiles, leaderboard, settings and the account forms.
2. **No footballer pages, ever.**
   - The football database is a private backend resource.
   - There are no player biographies, catalogues, directories or "answer of the day" pages.
   - Footballer names never appear in server-rendered HTML.
3. **SEO never weakens security.**
   - Every private page renders only in the browser, after the backend confirms the session.
   - Its prerendered HTML is a skeleton with no data in it.
   - `robots.txt` manages crawling, not access: the backend authorises every request regardless.
4. **One page per search intent.**
   - Each page owns a distinct topic, so the pages complement each other instead of competing (see §2).
   - There are no auto-generated, thin, or near-duplicate pages.
5. **Honest structured data.**
   - No ratings, reviews, prices, awards or invented organisation details.
   - Organisation data appears only when the operator configures it.

---

## 2. Keyword strategy

### Target terms

These are the terms from the project brief. They are hypotheses until checked against real data: search volumes and difficulty have **not** been measured.

1. After launch, validate them with Google Search Console (*Performance → Queries*) and a keyword tool such as Google Ads Keyword Planner.
2. Then adjust the copy toward the queries that actually bring impressions.

| Type | Terms |
|---|---|
| Primary | guess the footballer · footballer guessing game · football guessing game · guess the football player · football quiz game · daily football quiz · football player quiz · multiplayer football game · football trivia game · guess the soccer player |
| Long-tail | guess the footballer from clues · daily footballer guessing challenge · play football guessing games online · multiplayer football quiz with friends · football player yes or no guessing game · free online football trivia game |

### Keyword → page mapping

Each cluster has one "owner" page. Other pages may mention the terms naturally, but they link to the owner rather than compete with it.

| Page | Owns | Supporting terms used naturally |
|---|---|---|
| `/` | guess the footballer, footballer guessing game | free football trivia game, challenge friends |
| `/daily-footballer-quiz` | daily football quiz, daily footballer guessing challenge | football player quiz, streaks |
| `/football-guessing-game` | football guessing game, guess the footballer from clues, guess the football player | guess the soccer player (has a "Football or soccer" section), football trivia, football knowledge tips |
| `/multiplayer-football-game` | multiplayer football game, football player yes or no guessing game | play football guessing games online |
| `/private-football-game` | multiplayer football quiz with friends, private football quiz | game night, invite link |
| `/how-to-play` | how to play guess the footballer, football quiz rules | hints, scoring |
| `/about`, `/contact`, `/privacy`, `/terms` | brand and trust pages, not keyword targets | — |

**Writing rules:**
- Use each term where a person would naturally say it.
- Put the main term in the title, H1 or first paragraph only where it reads well.
- Never repeat terms to hit a density, never hide text, and never stuff alt text.
- "Football" is the primary spelling. "Soccer" is covered by one honest section on `/football-guessing-game`, not by duplicate "soccer" pages.

---

## 3. Page-level metadata

All copy lives in [`frontend/content/en/pages.ts`](../frontend/content/en/pages.ts), and metadata is built from it by `pageMetadata()` in [`frontend/lib/seo.ts`](../frontend/lib/seo.ts). Every page gets:
- a unique `<title>`
- a meta description
- a canonical URL
- Open Graph: type, URL, site name, locale and a 1200×630 image
- a Twitter/X `summary_large_image` card
- robots directives

| Path | Title (chars) | Meta description (chars) | H1 |
|---|---|---|---|
| `/` | Guess the Footballer – Free Daily Football Guessing Game (56) | Think you know football? Guess legendary and current footballers, test your football knowledge, and challenge friends in multiplayer guessing games. (148) | Who's the footballer? |
| `/how-to-play` | How to Play Guess the Footballer – Rules, Hints & Scoring (57) | The complete rules of Guess the Footballer: how daily guesses are ranked, what the colour-coded hints mean, how multiplayer turns work and how points are scored. (161) | How to play Guess the Footballer |
| `/daily-footballer-quiz` | Daily Footballer Quiz – A New Mystery Player Every Day (54) | Play the daily footballer quiz: one hidden player per difficulty, every day. Each guess is ranked by similarity, so you can close in from clues and build a streak. (163) | The daily footballer quiz |
| `/football-guessing-game` | Football Guessing Game – Guess the Player from Clues (52) | A free online football guessing game. Work out the mystery footballer from nationality, position, clubs, leagues and era, plus tips to sharpen your knowledge. (158) | A football guessing game built on clues |
| `/multiplayer-football-game` | Multiplayer Football Game – Live Guessing for 2–5 Players (57) | Join a live multiplayer football guessing game. Get matched with 2–5 players, pick a secret footballer for an opponent and race to unmask your own with yes/no questions. (169) | A live multiplayer football game |
| `/private-football-game` | Private Football Quiz Rooms – Play with Friends (47) | Create a private football game room, share a code or invite link with up to four friends, and play a real-time footballer guessing game together. Free to play. (159) | Host a private football game for your friends |
| `/about` | About Guess the Footballer – The Game and Its Football Data (59) | What Guess the Footballer is, where its football data comes from, and how the game handles gaps in the data to stay fair and accurate. (134) | About Guess the Footballer |
| `/contact` | Contact Guess the Footballer – Feedback, Bugs & Data Fixes (58) | Get in touch about Guess the Footballer: report a bug, suggest a feature, flag a data mistake, or ask about your account and privacy. (133) | Contact us |
| `/privacy` | Privacy Policy – Guess the Footballer (37) | How Guess the Footballer collects, uses and protects your data: account details, cookies, gameplay statistics, contact messages and optional analytics. (151) | Privacy policy |
| `/terms` | Terms and Conditions – Guess the Footballer (43) | The terms for using Guess the Footballer: accounts, fair play, behaviour in multiplayer games, the football data, availability and liability. (141) | Terms and conditions |

**Limits:** titles are at most 65 characters and descriptions 70–170. These limits, and uniqueness, are enforced by `frontend/tests/seo.test.ts`.

**Search snippets:** search engines may rewrite titles and snippets, so treat these as strong suggestions.

**Non-indexed pages:**
- The `(app)` and `(auth)` route groups set `robots: noindex, nofollow, nocache` in their layouts.
- `next.config.ts` also sends `X-Robots-Tag: noindex, nofollow` on those paths.
- The backend sends the same header on every API response.

---

## 4. Technical SEO implementation

| Concern | Implementation |
|---|---|
| Rendering | Public pages are React Server Components, **statically prerendered at build time**: full HTML with no client-side data fetching. Game and account pages are browser-only behind `<AuthGate>`, which starts a guest session for visitors without one. Their server HTML is a data-free skeleton. |
| Metadata base | `metadataBase` and every absolute URL come from `NEXT_PUBLIC_SITE_URL` ([`lib/site.ts`](../frontend/lib/site.ts)). On Vercel, if it is unset, the project's production domain is used. Set it explicitly once you add a custom domain. A title template adds the brand to page titles. |
| Clean URLs | Lowercase, hyphenated, descriptive paths. No query strings on public pages. |
| Canonicals | Every public page declares its own canonical URL. |
| Trailing slashes | `/how-to-play/` returns **308** → `/how-to-play`. |
| www vs apex | The reverse proxy redirects one host to the other (see `docs/DEPLOYMENT.md`), so only one host serves pages. |
| Redirects | Retired URLs get permanent redirects in `next.config.ts → redirects()`, e.g. `/about-data` → `/about` (**308**). |
| Status codes | **200** for public pages. **404** for unknown URLs: the branded `not-found` page is `noindex` and offers links back. **404** for invalid daily difficulties (`/daily/xyz`, answered in `proxy.ts` before streaming starts). **200** with a `noindex` skeleton for game and account pages, which anyone can open: visitors play as guests, so there is no redirect to sign-in. **500** errors go through `error.tsx` / `global-error.tsx`. Expired, closed or unknown rooms show their own explanatory states inside the noindex app. |
| Internal linking | Header navigation, a three-group footer on every page, breadcrumbs on inner pages, a "Keep exploring" block of three related pages per page, and contextual links inside the copy. |
| Semantic HTML | One `<h1>` per page, then `<h2>` sections and `<h3>` sub-items. Landmarks (`header`, `nav`, `main`, footer), breadcrumbs as `<nav aria-label="Breadcrumb">` with an `<ol>`, FAQs as headed question/answer pairs, a skip link, and `lang` on `<html>`. |
| i18n readiness | All public copy comes from the `content/en/*` dictionary via `getDictionary()`/`getPage()`. Locale settings live in `lib/i18n/config.ts` (`html lang`, `og:locale`). **No `hreflang` is emitted** because no translations exist yet; see §10. |
| Mobile | Responsive layouts, the viewport and `theme-color` set through the Metadata API, and a web app manifest. |
| Images | OG/Twitter/Apple icons are generated by `ImageResponse` at build time. Public pages contain no photographic images. Decorative icons are `aria-hidden`, and any meaningful image has `alt` text. |

### Crawl and privacy safeguards

- Private routes are listed once, in [`lib/routes.ts`](../frontend/lib/routes.ts). That list drives `robots.txt` and the `X-Robots-Tag` headers.
- Game pages create a guest only through a JavaScript API call (`POST /auth/guest`). The server never creates one when serving a page.
  - Google normally skips rendering pages whose HTML says `noindex`.
  - Any guests a crawler does create are capped by the rate limits and deleted after a day, because they never play.
- No private data is ever in server-rendered HTML. Private shells are skeletons, and footballer data, room details and selections only travel through authenticated API calls and WebSocket messages.
- `scripts/seo-check.mjs` scans every page for leak markers.
- No public page links to a specific room, game or invite. Invite links exist only inside the noindex game app.

---

## 5. Sitemap and robots configuration

### `sitemap.xml` ([`app/sitemap.ts`](../frontend/app/sitemap.ts))

- Lists exactly the ten public pages from `PUBLIC_PAGE_KEYS`, as absolute canonical URLs.
- Each URL's `lastModified` is the page's `updated` date, or else `CONTENT_UPDATED`. Bump these when copy changes meaningfully.
- Excludes private, account, room, game, invite and profile URLs. A unit test enforces this.
- Is empty when `NEXT_PUBLIC_ALLOW_INDEXING=false`.

### `robots.txt` ([`app/robots.ts`](../frontend/app/robots.ts))

```
User-Agent: *
Allow: /
Disallow: /api/
Disallow: /ws
Disallow: /join/
Disallow: /room/
Disallow: /game/

Sitemap: https://<your-site>/sitemap.xml
```

- **The other private pages are intentionally *not* disallowed.** Crawlers must be able to fetch them to see their `noindex`. A URL blocked by `robots.txt` can still be indexed if it is linked from elsewhere.
- Per-entity URLs (rooms, games, invites) and the API/WebSocket are blocked because crawlers have no reason to spend crawl budget there.
- With `NEXT_PUBLIC_ALLOW_INDEXING=false` (staging), the whole file is `Disallow: /`, the sitemap is empty and every page is `noindex`.
- The same happens automatically on **Vercel preview deployments**, which Vercel marks with `NEXT_PUBLIC_VERCEL_ENV=preview`. Only the production deployment can be indexed.
- **Security reminder:** `robots.txt` is public and advisory. Nothing relies on it for protection.

---

## 6. Structured data

JSON-LD is built with typed helpers in [`lib/structured-data.ts`](../frontend/lib/structured-data.ts) using `schema-dts` types. It is serialised with `<`, `>` and `&` escaped so content can never break out of the `<script>` tag.

| Type | Where | Notes |
|---|---|---|
| `WebSite` | `/` | Name, URL, language. No `SearchAction`, because there is no public site search. |
| `Organization` | `/`, only if `NEXT_PUBLIC_SITE_OPERATOR` is set | Uses the operator's name and the contact e-mail, if configured. Nothing is invented. |
| `WebPage` / `AboutPage` / `ContactPage` | Every public page | Name, description, URL, `inLanguage`, `isPartOf` the WebSite, plus `dateModified` on pages that carry an update date (the legal pages). |
| `BreadcrumbList` | Every inner page | Home → page, with absolute URLs. |
| `VideoGame` | `/`, `/daily-footballer-quiz`, `/football-guessing-game`, `/multiplayer-football-game`, `/private-football-game` | Genre, `gamePlatform: "Web browser"`, play modes, player count, `isAccessibleForFree: true`. **No `aggregateRating`, `review` or `offers`**, because none exist. |

**Deliberately not used:**
- **`FAQPage`**: since August 2023 Google shows FAQ rich results only for well-known government and health websites, so the markup would bring no benefit here. The FAQs remain visible as normal page content, which is what actually helps users.
- **`HowTo`**: its rich results have been retired.
- **Ratings, reviews, prices, offers and awards**: none exist, and inventing them would break search-engine guidelines and the project's rules.

`VideoGame` has no dedicated Google rich result. It is there to describe the entity accurately, not to win a special snippet.

**Validation:**
- Paste a deployed URL into Google's [Rich Results Test](https://search.google.com/test/rich-results) and the [Schema Markup Validator](https://validator.schema.org/).
- `scripts/seo-check.mjs` parses every JSON-LD block and fails on invalid JSON or on any rating, review or offer.

---

## 7. Search Console and Bing Webmaster Tools setup

The site owner provides all IDs and tokens; none are committed.

### Google Search Console

1. Add a property:
   - **Domain property (recommended):** verify with a DNS TXT record at your DNS provider. This covers `www`, the apex, `http` and `https`, and needs no code change.
   - **URL-prefix property:** choose *HTML tag* and copy only the `content` value into `NEXT_PUBLIC_GOOGLE_SITE_VERIFICATION`, then rebuild and redeploy the frontend.
2. Submit `https://<your-site>/sitemap.xml` under *Sitemaps*.
3. Use *URL Inspection* on `/` and the key pages, then *Request indexing* once.
4. Expected indexing state:
   - The ten public URLs are *Indexed*.
   - Private URLs, if discovered, appear as *Excluded by 'noindex' tag* or *Blocked by robots.txt*. Both are correct and need no action.
5. Monitor *Performance* (queries, CTR), *Pages* (indexing problems), *Core Web Vitals* (field data, which appears once there is enough Chrome traffic) and *Enhancements* (breadcrumbs).

### Bing Webmaster Tools

1. Either import the site from Google Search Console, or verify with the meta-tag method: put the `msvalidate.01` content value into `NEXT_PUBLIC_BING_SITE_VERIFICATION`, then rebuild.
2. Submit the sitemap.

### Lighthouse / PageSpeed Insights

Run [PageSpeed Insights](https://pagespeed.web.dev/) against the production URL after each significant release. Locally, see §9.

---

## 8. Analytics setup (consent-aware)

- **Off by default.** With neither ID set, there is no cookie banner and no analytics code at all, and the app needs no external service to run locally.
- **Configuration:** set **one** of these and rebuild the frontend:
  - `NEXT_PUBLIC_GA_MEASUREMENT_ID` (GA4, loads `gtag.js`), or
  - `NEXT_PUBLIC_GTM_ID` (Google Tag Manager; configure GA4 inside GTM).
- **Consent first:**
  - When an ID is set, a banner asks for consent, and **no analytics script is requested before the visitor accepts**.
  - The choice is stored in `localStorage` (`gtf_consent`).
  - "Cookie settings" in the footer reopens the choice. Withdrawing consent updates Consent Mode to `denied`.
  - Advertising signals (`ad_storage`, `ad_user_data`, `ad_personalization`) are always `denied`.
- **Page views:**
  - GA4 records the first page view on load.
  - Client-side navigations are counted by GA4 *Enhanced measurement → Page changes based on browser history events*, which is on by default. Keep it enabled.
- **No personal data is sent.** There are no user IDs, e-mail addresses, usernames or game contents, and no custom events. GA4 never stores full IP addresses.
- **Privacy policy:** `/privacy` already describes the optional analytics. Review it if you add tools or events.

---

## 9. Performance optimisation (Core Web Vitals)

### Techniques in place

- **Static HTML:** public pages are prerendered and need no data fetching, and their text is in the initial HTML.
- **Fonts** (`next/font`, self-hosted, `display: swap`, size-adjusted fallbacks so there is no layout shift):
  - Only the Latin subset is preloaded: Inter variable, plus Barlow Condensed 700 and 800.
  - Latin-extended and other subsets stay declared with `unicode-range`, so they download only when a page needs them (for example accented player names in the app).
- **JavaScript kept off public pages:**
  - The signed-in header (account menu, avatar icons, socket status) is a lazily loaded chunk that anonymous visitors never download.
  - Tooltip and toast providers live only in the game app layout.
  - Analytics is loaded only after consent.
- **Session check:** `GET /api/v1/auth/session` answers anonymous visitors with `200 {"authenticated": false}`. That avoids a failed request, and a console error, on every page view.
- **Caching:** hashed `/_next/static` assets are served `immutable`. Responses are compressed (zstd/gzip) by the reverse proxy.
- **Layout stability:** the header renders the same server-side markup until the session is known, and fixed-size elements are used throughout.

### Measured results

Lighthouse mobile preset (emulated mid-range phone, throttled network and CPU), against the production build:

| Page | Perf | Accessibility | Best practices | SEO | LCP | TBT | CLS |
|---|---|---|---|---|---|---|---|
| `/` | 99 | 100 | 100 | 100 | 0.8 s | 102 ms | 0 |
| `/daily-footballer-quiz` | 100 | 100 | 100 | 100 | 0.8 s | 66 ms | 0 |
| `/football-guessing-game` | 100 | 100 | 100 | 100 | 0.8 s | 66 ms | 0 |
| `/how-to-play` | 100 | 100 | 100 | 100 | 0.8 s | 91 ms | 0 |
| `/contact` | 100 | 100 | 100 | 100 | 0.8 s | 76 ms | 0 |
| `/privacy` | 99 | 100 | 100 | 100 | 0.8 s | 93 ms | 0 |

**Before optimisation:** performance was 84–87, with an LCP of about 4.2 s, caused by eight preloaded font files (205 KB) competing with the critical path. Best practices was 96 because of a 401 console error on the session check.

**What the numbers mean:**
- These are lab numbers from a local machine.
- Real-user (field) data appears in Search Console and PageSpeed Insights once there is traffic, and that is what search engines use.
- The account forms score lower on "SEO" only because they are intentionally `noindex`.

### Reproducing the measurements

```bash
cd frontend
NEXT_PUBLIC_SITE_URL=https://www.example.com npx next build
cp -r .next/static .next/standalone/.next/static && cp -r public .next/standalone/public
PORT=3400 node .next/standalone/server.js &
npx lighthouse http://127.0.0.1:3400/ --view          # mobile preset by default
node scripts/seo-check.mjs http://127.0.0.1:3400 https://www.example.com
```

---

## 10. Ongoing SEO maintenance

**Monthly:**
- Review Search Console *Pages* (new exclusions or errors), *Core Web Vitals* and *Performance*.
- Improve titles and descriptions for pages with many impressions but a low CTR. Write for people, without stuffing.

**On every release:**
- Run `npm test` (includes `tests/seo.test.ts`) and `node scripts/seo-check.mjs` against the build.
- After UI changes, run Lighthouse on `/` and one inner page.

**Adding a public page:**
1. Add a `PageKey` and its copy to `content/en/pages.ts`, with a unique title, description, H1, sections and related links.
2. Create `app/(marketing)/<slug>/page.tsx` using `<ContentPage>` and `pageMetadata()`.
3. Add it to the footer or to related links so it is internally linked. The sitemap includes it automatically.
4. Add the path to `PUBLIC` in `scripts/seo-check.mjs`.
5. Only add a page that has genuinely distinct, useful content.

**Changing a URL:** add a permanent redirect in `next.config.ts → redirects()` and update internal links. Never leave the old URL serving duplicate content.

**Adding a private area:**
- Add the prefix to `PRIVATE_PREFIXES` in `lib/routes.ts` and to the `matcher` in `proxy.ts`.
- Add per-entity URL patterns to `CRAWL_BLOCKED`.
- Put the page under the `(app)` route group so it inherits `noindex` and `<AuthGate>`.

**Translations:**
1. Add the locale to `lib/i18n/config.ts`.
2. Add `content/<locale>/…`.
3. Route by locale.
4. Only then add `alternates.languages` (hreflang) for pages that are really translated.

**Content freshness:** bump a page's `updated` date, or `CONTENT_UPDATED`, when its copy changes meaningfully. Don't bump it for trivial edits.

**Legal pages:** `/privacy` and `/terms` are a reasonable starting point, but the operator must review them, ideally with legal advice for their jurisdiction. Set `NEXT_PUBLIC_SITE_OPERATOR` before launch.

**Never:**
- add footballer pages, answer pages or "today's answer" content;
- buy links or publish fabricated reviews or ratings;
- add structured data for things that do not exist.

---

## 11. SEO acceptance checklist

| # | Requirement | How it is verified | Status |
|---|---|---|---|
| 1 | Every public page has a unique title and description | `tests/seo.test.ts` (uniqueness and length); `seo-check.mjs` (rendered HTML) | ✅ |
| 2 | Canonical URLs are correct | `seo-check.mjs` compares each rendered canonical with `NEXT_PUBLIC_SITE_URL` + path; unit test checks metadata | ✅ |
| 3 | Sitemap is generated successfully | `seo-check.mjs` fetches `/sitemap.xml` and checks it lists exactly the public pages; unit test checks the output | ✅ |
| 4 | Robots.txt is correct | `seo-check.mjs` and unit tests (production rules, staging and Vercel-preview `Disallow: /`) | ✅ |
| 5 | Private pages are not indexable | `seo-check.mjs`: game and account pages return a data-free shell with meta `noindex` and an `X-Robots-Tag` header, with or without a cookie. Account pages are `noindex`; the API sends `X-Robots-Tag` (backend test) | ✅ |
| 6 | Structured data is valid | `seo-check.mjs` parses every JSON-LD block and rejects ratings, reviews and offers; unit test checks escaping. **Manual:** Rich Results Test after deploy | ✅ / manual after deploy |
| 7 | Open Graph metadata works | `seo-check.mjs` checks `og:title`, `og:image` and the Twitter card; the OG image route returns 200. **Manual:** a social card validator after deploy | ✅ / manual after deploy |
| 8 | Heading hierarchy is appropriate | `seo-check.mjs` requires exactly one `<h1>`; content uses h2 sections and h3 items; Lighthouse accessibility 100 | ✅ |
| 9 | Images have appropriate alt text | `seo-check.mjs` fails on any `<img>` without `alt`; Lighthouse "image-alt" passes | ✅ |
| 10 | No accidental duplicate public pages | Unique paths, titles and descriptions (unit test); trailing slashes and legacy URLs 308-redirect (`seo-check.mjs`); www/apex redirect at the proxy | ✅ |
| 11 | Pages return appropriate HTTP status codes | `seo-check.mjs`: 200 public, 404 unknown, 404 invalid difficulty, 200 noindex shell for private pages, 308 redirects, 200 assets | ✅ |
| 12 | The website works on mobile | Responsive layouts; Lighthouse mobile emulation (scores above). **Manual:** check on a real phone before launch | ✅ / manual |
| 13 | Core Web Vitals are measured and optimised | §9: lab LCP 0.8 s, CLS 0, TBT ≤ 102 ms. **Ongoing:** field data in Search Console | ✅ |
| 14 | Private footballer data is never exposed through SEO content or page source | No footballer pages exist; private pages are browser-only skeletons; `seo-check.mjs` scans every public and private page for leak markers; the backend projects game state per viewer (`backend/tests`) | ✅ |

**Run the automated parts:**

```bash
cd frontend && npm test                                   # unit tests, including tests/seo.test.ts
node scripts/seo-check.mjs <base-url> <canonical-origin>  # against a running production build
cd ../backend && pytest                                   # API noindex header, session endpoint, game-state secrecy
```
