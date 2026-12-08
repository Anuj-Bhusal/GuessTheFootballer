// Site-wide configuration for URLs, metadata and integrations.
//
// NEXT_PUBLIC_* values are inlined at build time, so set them as build arguments for the
// production image. Everything optional stays disabled when unset: the site never needs
// analytics or verification codes to run.

function clean(value: string | undefined): string | undefined {
  const trimmed = value?.trim();
  return trimmed ? trimmed : undefined;
}

// On Vercel these system variables are exposed to the build automatically: the project's
// production domain (the fallback when NEXT_PUBLIC_SITE_URL is unset) and the deployment kind.
const vercelDomain = clean(process.env.NEXT_PUBLIC_VERCEL_PROJECT_PRODUCTION_URL);
const vercelPreview = clean(process.env.NEXT_PUBLIC_VERCEL_ENV) === "preview";

export const site = {
  name: "Guess the Footballer",
  /** Canonical origin, e.g. https://www.example.com — used for canonical URLs, sitemap and OG tags. */
  url: (
    clean(process.env.NEXT_PUBLIC_SITE_URL) ?? (vercelDomain ? `https://${vercelDomain}` : "http://localhost:3000")
  ).replace(/\/+$/, ""),
  /** Who runs the site (shown in legal pages and structured data only when configured). */
  operator: clean(process.env.NEXT_PUBLIC_SITE_OPERATOR),
  contactEmail: clean(process.env.NEXT_PUBLIC_CONTACT_EMAIL),
  twitterHandle: clean(process.env.NEXT_PUBLIC_TWITTER_HANDLE),
  googleSiteVerification: clean(process.env.NEXT_PUBLIC_GOOGLE_SITE_VERIFICATION),
  bingSiteVerification: clean(process.env.NEXT_PUBLIC_BING_SITE_VERIFICATION),
  gaMeasurementId: clean(process.env.NEXT_PUBLIC_GA_MEASUREMENT_ID),
  gtmId: clean(process.env.NEXT_PUBLIC_GTM_ID),
  /** "false" on staging deployments so they are never indexed; Vercel preview deployments never are. */
  indexable: clean(process.env.NEXT_PUBLIC_ALLOW_INDEXING) !== "false" && !vercelPreview,
  themeColor: "#060910",
} as const;

export function absoluteUrl(path = "/"): string {
  return `${site.url}${path.startsWith("/") ? path : `/${path}`}`;
}
