#!/usr/bin/env node
// SEO acceptance checks against a running build.
//
//   node scripts/seo-check.mjs <base-url> [canonical-origin]
//
// base-url:          where the site is running, e.g. http://127.0.0.1:3400
// canonical-origin:  the NEXT_PUBLIC_SITE_URL the build was made with (defaults to base-url)
//
// Exits non-zero if any check fails. No dependencies: HTML is inspected with small regexes,
// which is enough for markup we generate ourselves.

const base = (process.argv[2] ?? "http://127.0.0.1:3000").replace(/\/$/, "");
const origin = (process.argv[3] ?? base).replace(/\/$/, "");

const PUBLIC = [
  "/",
  "/how-to-play",
  "/daily-footballer-quiz",
  "/football-guessing-game",
  "/multiplayer-football-game",
  "/private-football-game",
  "/about",
  "/contact",
  "/privacy",
  "/terms",
];
const PRIVATE = ["/dashboard", "/daily", "/daily/easy", "/play", "/leaderboard", "/profile", "/settings", "/room/00000000-0000-0000-0000-000000000000", "/game/00000000-0000-0000-0000-000000000000", "/join/sample-token", "/u/someone"];
const AUTH = ["/login", "/register", "/forgot-password", "/reset-password", "/verify-email"];
// Strings that would indicate private game data in server-rendered HTML.
const LEAK_MARKERS = ["selection_task", "known_footballers", "pending_answer", "player_id", "\"answer\":{"];

let failures = 0;
const ok = (msg) => console.log(`  ✓ ${msg}`);
const fail = (msg) => {
  failures += 1;
  console.log(`  ✗ ${msg}`);
};
const check = (cond, msg) => (cond ? ok(msg) : fail(msg));

async function get(path, { cookie, redirect = "manual" } = {}) {
  const res = await fetch(`${base}${path}`, { redirect, headers: cookie ? { cookie } : {} });
  return { res, html: await res.text() };
}

const attr = (tag, name) => tag.match(new RegExp(`${name}="([^"]*)"`))?.[1];
const metaContent = (html, key, value) => {
  for (const tag of html.match(/<meta\b[^>]*>/g) ?? []) if (attr(tag, key) === value) return attr(tag, "content");
  return undefined;
};
const decode = (s) => s?.replace(/&amp;/g, "&").replace(/&#x27;|&#39;/g, "'").replace(/&quot;/g, '"').replace(/&lt;/g, "<").replace(/&gt;/g, ">");

async function main() {
  console.log(`SEO checks: ${base} (canonical origin ${origin})\n`);
  const titles = new Map();
  const descriptions = new Map();

  console.log("Public pages");
  for (const path of PUBLIC) {
    const { res, html } = await get(path);
    check(res.status === 200, `${path} → 200 (got ${res.status})`);
    const title = decode(html.match(/<title>([^<]*)<\/title>/)?.[1]);
    const description = decode(metaContent(html, "name", "description"));
    const canonical = html.match(/<link[^>]*rel="canonical"[^>]*>/)?.[0];
    const robots = metaContent(html, "name", "robots");
    const h1s = html.match(/<h1\b/g)?.length ?? 0;
    check(Boolean(title) && title.length <= 65, `${path} title (${title?.length} chars): ${title}`);
    check(Boolean(description) && description.length >= 70 && description.length <= 170, `${path} description length ${description?.length}`);
    check(attr(canonical ?? "", "href") === `${origin}${path === "/" ? "" : path}` || attr(canonical ?? "", "href") === `${origin}${path}`, `${path} canonical ${attr(canonical ?? "", "href")}`);
    check(!robots || !/noindex/.test(robots), `${path} indexable (robots: ${robots ?? "default"})`);
    check(h1s === 1, `${path} has exactly one <h1> (found ${h1s})`);
    check(Boolean(metaContent(html, "property", "og:title")) && Boolean(metaContent(html, "property", "og:image")), `${path} Open Graph title + image`);
    check(metaContent(html, "name", "twitter:card") === "summary_large_image", `${path} Twitter card`);
    check(/<html[^>]*lang="en"/.test(html), `${path} <html lang="en">`);
    const imgs = html.match(/<img\b[^>]*>/g) ?? [];
    check(imgs.every((img) => /\balt="/.test(img)), `${path} all ${imgs.length} <img> have alt`);
    const ld = [...html.matchAll(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/g)].map((m) => m[1]);
    let ldOk = ld.length > 0;
    for (const doc of ld) {
      try {
        const parsed = JSON.parse(doc);
        if (parsed["@context"] !== "https://schema.org" || !parsed["@type"]) ldOk = false;
        if (/aggregateRating|review|offers/i.test(doc)) ldOk = false;
      } catch {
        ldOk = false;
      }
    }
    check(ldOk, `${path} JSON-LD valid (${ld.length} blocks: ${ld.map((d) => JSON.parse(d)["@type"]).join(", ")})`);
    if (title) titles.set(title, [...(titles.get(title) ?? []), path]);
    if (description) descriptions.set(description, [...(descriptions.get(description) ?? []), path]);
    check(!LEAK_MARKERS.some((m) => html.includes(m)), `${path} contains no game data`);
  }
  check([...titles.values()].every((p) => p.length === 1), "titles are unique across public pages");
  check([...descriptions.values()].every((p) => p.length === 1), "descriptions are unique across public pages");

  console.log("\nPrivate pages");
  // Anyone can play as a guest, so app pages answer 200 with a skeleton shell; the player's
  // data is only fetched by the browser afterwards. They must never be indexable.
  for (const path of PRIVATE) {
    const { res, html } = await get(path);
    check(res.status === 200, `${path} → 200 shell (got ${res.status})`);
    check(/noindex/.test(metaContent(html, "name", "robots") ?? ""), `${path} <meta robots noindex>`);
    check(/noindex/.test(res.headers.get("x-robots-tag") ?? ""), `${path} X-Robots-Tag noindex`);
    check(!LEAK_MARKERS.some((m) => html.includes(m)), `${path} server HTML has no game data`);
  }

  console.log("\nAccount pages");
  for (const path of AUTH) {
    const { res, html } = await get(path);
    check(res.status === 200, `${path} → 200`);
    check(/noindex/.test(metaContent(html, "name", "robots") ?? ""), `${path} noindex`);
  }

  console.log("\nCrawl controls");
  const robots = await get("/robots.txt");
  check(robots.res.status === 200, "robots.txt → 200");
  check(robots.html.includes(`Sitemap: ${origin}/sitemap.xml`), "robots.txt points at the sitemap");
  for (const rule of ["/api/", "/join/", "/game/", "/room/"]) check(robots.html.includes(`Disallow: ${rule}`), `robots.txt disallows ${rule}`);
  const sitemap = await get("/sitemap.xml");
  check(sitemap.res.status === 200, "sitemap.xml → 200");
  const locs = [...sitemap.html.matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1]);
  const expected = PUBLIC.map((p) => `${origin}${p === "/" ? "" : p}`);
  check(
    locs.length === PUBLIC.length && expected.every((url) => locs.includes(url) || locs.includes(`${url}/`)),
    `sitemap lists exactly the ${PUBLIC.length} public pages`,
  );
  check(!locs.some((u) => PRIVATE.concat(AUTH).some((p) => u.endsWith(p))), "sitemap contains no private or account URLs");

  console.log("\nStatus codes");
  const missing = await get("/this-page-does-not-exist");
  check(missing.res.status === 404, `unknown page → 404 (got ${missing.res.status})`);
  check(/noindex/.test(metaContent(missing.html, "name", "robots") ?? ""), "404 page is noindex");
  const badDifficulty = await get("/daily/legendary", { cookie: "gtf_session=placeholder" });
  check(badDifficulty.res.status === 404, `unknown daily difficulty → 404 (got ${badDifficulty.res.status})`);
  const moved = await get("/about-data");
  check(moved.res.status === 308 && moved.res.headers.get("location")?.endsWith("/about"), "/about-data → 308 /about");
  const slash = await get("/about/");
  check(slash.res.status === 308 && slash.res.headers.get("location")?.endsWith("/about"), "trailing slash → 308 canonical URL");
  for (const asset of ["/manifest.webmanifest", "/opengraph-image", "/icon.svg", "/apple-icon"]) {
    const { res } = await get(asset);
    check(res.status === 200, `${asset} → 200`);
  }

  console.log(failures ? `\n${failures} check(s) failed.` : "\nAll SEO checks passed.");
  process.exit(failures ? 1 : 0);
}

main().catch((error) => {
  console.error(error);
  process.exit(2);
});
