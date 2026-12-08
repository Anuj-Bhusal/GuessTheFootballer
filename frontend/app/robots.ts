import type { MetadataRoute } from "next";
import { CRAWL_BLOCKED } from "@/lib/routes";
import { absoluteUrl, site } from "@/lib/site";

// robots.txt manages crawling, not security: private data is protected by the backend.
export default function robots(): MetadataRoute.Robots {
  if (!site.indexable) return { rules: [{ userAgent: "*", disallow: "/" }] };
  return {
    rules: [{ userAgent: "*", allow: "/", disallow: [...CRAWL_BLOCKED] }],
    sitemap: absoluteUrl("/sitemap.xml"),
  };
}
