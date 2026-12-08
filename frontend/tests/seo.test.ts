import { afterEach, describe, expect, it, vi } from "vitest";
import { PUBLIC_PAGE_KEYS, pages } from "@/content/en/pages";
import { AUTH_PATHS, CRAWL_BLOCKED, PRIVATE_PREFIXES } from "@/lib/routes";
import { pageMetadata } from "@/lib/seo";
import { breadcrumbSchema, serializeJsonLd, videoGameSchema, webPageSchema, websiteSchema } from "@/lib/structured-data";

const allPages = PUBLIC_PAGE_KEYS.map((key) => pages[key]);
const isPrivate = (path: string) =>
  [...PRIVATE_PREFIXES, ...AUTH_PATHS].some((prefix) => path === prefix || path.startsWith(`${prefix}/`));

describe("public page content", () => {
  it("has unique paths, titles and descriptions", () => {
    for (const field of ["path", "title", "description"] as const) {
      const values = allPages.map((page) => (field === "path" ? page.path : page.meta[field]));
      expect(new Set(values).size, field).toBe(values.length);
    }
  });

  it("keeps titles and descriptions within snippet lengths", () => {
    for (const page of allPages) {
      expect(page.meta.title.length, page.path).toBeLessThanOrEqual(65);
      expect(page.meta.description.length, page.path).toBeGreaterThanOrEqual(70);
      expect(page.meta.description.length, page.path).toBeLessThanOrEqual(170);
    }
  });

  it("uses the agreed homepage title", () => {
    expect(pages.home.meta.title).toBe("Guess the Footballer – Free Daily Football Guessing Game");
  });

  it("never publishes a page under a private or account route", () => {
    for (const page of allPages) expect(isPrivate(page.path), page.path).toBe(false);
  });

  it("relates only to existing pages, and links only to public pages or the app", () => {
    for (const page of allPages) {
      for (const key of page.related ?? []) expect(pages[key], `${page.path} → ${key}`).toBeDefined();
      for (const href of (page.ctas ?? []).map((cta) => cta.href)) {
        if (!href.startsWith("/")) continue;
        const target = href.split(/[?#]/)[0];
        const known = allPages.some((p) => p.path === target) || isPrivate(target);
        expect(known, `${page.path} → ${href}`).toBe(true);
      }
    }
  });
});

describe("page metadata", () => {
  it("sets a canonical, Open Graph and Twitter card for every page", () => {
    for (const page of allPages) {
      const meta = pageMetadata(page);
      expect(meta.alternates?.canonical).toBe(page.path);
      expect(String(meta.openGraph?.url)).toMatch(new RegExp(`^https?://[^/]+${page.path === "/" ? "/?" : page.path}$`));
      expect(meta.openGraph?.images).toBeTruthy();
      expect(meta.twitter && "card" in meta.twitter ? meta.twitter.card : null).toBe("summary_large_image");
    }
  });
});

describe("structured data", () => {
  it("escapes characters that could close the script element", () => {
    const json = serializeJsonLd({ name: "</script><script>alert(1)</script> & more" });
    expect(json).not.toContain("<");
    expect(json).not.toContain(">");
    expect(json).not.toMatch(/&(?!#)/);
    expect(JSON.parse(json).name).toBe("</script><script>alert(1)</script> & more");
  });

  it("never claims ratings, reviews, offers or prices", () => {
    const blobs = [websiteSchema(), ...allPages.flatMap((page) => [breadcrumbSchema(page), webPageSchema(page), videoGameSchema(page)])]
      .filter(Boolean)
      .map((schema) => JSON.stringify(schema));
    for (const blob of blobs) expect(blob).not.toMatch(/aggregateRating|"review|"offers|"price/i);
  });

  it("builds breadcrumbs with absolute URLs ending at the page", () => {
    const crumbs = breadcrumbSchema(pages.howToPlay) as unknown as { itemListElement: { item: string }[] };
    const last = crumbs.itemListElement.at(-1)!;
    expect(last.item).toMatch(/^https?:\/\/.+\/how-to-play$/);
  });
});

describe("robots.txt and sitemap", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.resetModules();
  });

  async function load(env: Record<string, string>) {
    vi.resetModules();
    for (const [key, value] of Object.entries(env)) vi.stubEnv(key, value);
    const robots = (await import("@/app/robots")).default();
    const sitemap = (await import("@/app/sitemap")).default();
    return { robots, sitemap };
  }

  it("lists exactly the public pages, with absolute canonical URLs", async () => {
    const { sitemap } = await load({ NEXT_PUBLIC_SITE_URL: "https://example.test/" });
    expect(sitemap.map((entry) => entry.url).sort()).toEqual(
      allPages.map((page) => `https://example.test${page.path}`).sort(),
    );
    for (const entry of sitemap) expect(isPrivate(new URL(entry.url).pathname)).toBe(false);
  });

  it("blocks the API, socket and per-game URLs and points at the sitemap", async () => {
    const { robots } = await load({ NEXT_PUBLIC_SITE_URL: "https://example.test" });
    const rule = Array.isArray(robots.rules) ? robots.rules[0] : robots.rules;
    expect(rule.disallow).toEqual([...CRAWL_BLOCKED]);
    expect(robots.sitemap).toBe("https://example.test/sitemap.xml");
  });

  it("blocks everything on non-production deployments", async () => {
    const { robots, sitemap } = await load({ NEXT_PUBLIC_SITE_URL: "https://staging.example.test", NEXT_PUBLIC_ALLOW_INDEXING: "false" });
    const rule = Array.isArray(robots.rules) ? robots.rules[0] : robots.rules;
    expect(rule.disallow).toBe("/");
    expect(sitemap).toEqual([]);
  });

  it("never lets a Vercel preview deployment be indexed", async () => {
    const { robots, sitemap } = await load({ NEXT_PUBLIC_SITE_URL: "https://example.test", NEXT_PUBLIC_VERCEL_ENV: "preview" });
    const rule = Array.isArray(robots.rules) ? robots.rules[0] : robots.rules;
    expect(rule.disallow).toBe("/");
    expect(sitemap).toEqual([]);
  });

  it("falls back to the Vercel production domain when no site URL is set", async () => {
    const { robots } = await load({
      NEXT_PUBLIC_SITE_URL: "",
      NEXT_PUBLIC_VERCEL_ENV: "production",
      NEXT_PUBLIC_VERCEL_PROJECT_PRODUCTION_URL: "gtf.vercel.app",
    });
    expect(robots.sitemap).toBe("https://gtf.vercel.app/sitemap.xml");
  });
});
