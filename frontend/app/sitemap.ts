import type { MetadataRoute } from "next";
import { PUBLIC_PAGE_KEYS, pages, CONTENT_UPDATED } from "@/content/en/pages";
import { absoluteUrl, site } from "@/lib/site";

// Only canonical, public, indexable pages. Game sessions, rooms, invites and anything
// personal are never listed.
export default function sitemap(): MetadataRoute.Sitemap {
  if (!site.indexable) return [];
  return PUBLIC_PAGE_KEYS.map((key) => ({
    url: absoluteUrl(pages[key].path),
    lastModified: pages[key].updated ?? CONTENT_UPDATED,
  }));
}
