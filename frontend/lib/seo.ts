import type { Metadata } from "next";
import type { PageContent } from "@/content/types";
import { defaultLocale, localeMeta } from "@/lib/i18n/config";
import { getDictionary } from "@/lib/i18n/dictionary";
import { absoluteUrl, site } from "@/lib/site";

/** Robots directives for pages that must never appear in search results. */
export const NOINDEX: Metadata["robots"] = { index: false, follow: false, nocache: true, googleBot: { index: false, follow: false } };

/** Metadata for a public, indexable page: unique title/description, canonical URL, OG and Twitter cards. */
export function pageMetadata(page: PageContent): Metadata {
  const url = absoluteUrl(page.path);
  const { ogLocale } = localeMeta[defaultLocale];
  // A page-level openGraph object replaces the inherited file-based image, so reference the
  // generated social card (app/opengraph-image.tsx) explicitly.
  const image = { url: "/opengraph-image", width: 1200, height: 630, alt: getDictionary().common.ogImageAlt };
  return {
    title: { absolute: page.meta.title },
    description: page.meta.description,
    alternates: { canonical: page.path },
    openGraph: {
      type: "website",
      url,
      siteName: site.name,
      title: page.meta.title,
      description: page.meta.description,
      locale: ogLocale,
      images: [image],
    },
    twitter: {
      card: "summary_large_image",
      title: page.meta.title,
      description: page.meta.description,
      images: [{ url: "/twitter-image", alt: image.alt }],
      ...(site.twitterHandle ? { site: site.twitterHandle } : {}),
    },
    robots: site.indexable ? { index: true, follow: true } : NOINDEX,
  };
}

/** Site-wide defaults, set once in the root layout. */
export function rootMetadata(): Metadata {
  const { common } = getDictionary();
  const verificationOther: Record<string, string> = {};
  if (site.bingSiteVerification) verificationOther["msvalidate.01"] = site.bingSiteVerification;
  return {
    metadataBase: new URL(site.url),
    applicationName: site.name,
    title: { default: site.name, template: `%s · ${site.name}` },
    description: common.siteTagline,
    referrer: "strict-origin-when-cross-origin",
    formatDetection: { telephone: false, email: false, address: false },
    robots: site.indexable ? { index: true, follow: true } : NOINDEX,
    verification: {
      ...(site.googleSiteVerification ? { google: site.googleSiteVerification } : {}),
      ...(Object.keys(verificationOther).length ? { other: verificationOther } : {}),
    },
  };
}
