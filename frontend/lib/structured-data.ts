// Schema.org JSON-LD builders. Only facts that are true of the site are emitted: no ratings,
// reviews, prices or organisation details that haven't been configured.

import type { BreadcrumbList, Organization, VideoGame, WebPage, WebSite, WithContext } from "schema-dts";
import type { PageContent } from "@/content/types";
import { defaultLocale, localeMeta } from "@/lib/i18n/config";
import { getDictionary } from "@/lib/i18n/dictionary";
import { absoluteUrl, site } from "@/lib/site";

const WEBSITE_ID = `${site.url}/#website`;
const ORG_ID = `${site.url}/#organization`;

export function websiteSchema(): WithContext<WebSite> {
  return {
    "@context": "https://schema.org",
    "@type": "WebSite",
    "@id": WEBSITE_ID,
    name: site.name,
    url: absoluteUrl("/"),
    inLanguage: localeMeta[defaultLocale].htmlLang,
    ...(site.operator ? { publisher: { "@id": ORG_ID } } : {}),
  };
}

/** Only emitted when the operator is configured, so no organisation details are invented. */
export function organizationSchema(): WithContext<Organization> | null {
  if (!site.operator) return null;
  return {
    "@context": "https://schema.org",
    "@type": "Organization",
    "@id": ORG_ID,
    name: site.operator,
    url: absoluteUrl("/"),
    logo: absoluteUrl("/icon.svg"),
    ...(site.contactEmail ? { email: site.contactEmail } : {}),
  };
}

export function breadcrumbSchema(page: PageContent): WithContext<BreadcrumbList> {
  const { common } = getDictionary();
  const items = [{ name: common.breadcrumbHome, path: "/" }];
  if (page.path !== "/") items.push({ name: page.label, path: page.path });
  return {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: items.map((item, index) => ({
      "@type": "ListItem",
      position: index + 1,
      name: item.name,
      item: absoluteUrl(item.path),
    })),
  };
}

export function webPageSchema(page: PageContent): WithContext<WebPage> {
  return {
    "@context": "https://schema.org",
    "@type": page.path === "/about" ? "AboutPage" : page.path === "/contact" ? "ContactPage" : "WebPage",
    "@id": `${absoluteUrl(page.path)}#webpage`,
    url: absoluteUrl(page.path),
    name: page.meta.title,
    description: page.meta.description,
    inLanguage: localeMeta[defaultLocale].htmlLang,
    isPartOf: { "@id": WEBSITE_ID },
    ...(page.updated ? { dateModified: page.updated } : {}),
  } as WithContext<WebPage>;
}

export function videoGameSchema(page: PageContent): WithContext<VideoGame> | null {
  if (!page.gameSchema) return null;
  return {
    "@context": "https://schema.org",
    "@type": "VideoGame",
    name: site.name,
    url: absoluteUrl(page.path),
    description: page.meta.description,
    genre: ["Quiz", "Puzzle", "Sports"],
    gamePlatform: "Web browser",
    applicationCategory: "Game",
    operatingSystem: "Any",
    playMode: page.gameSchema.playModes.map((mode) => `https://schema.org/${mode}`) as VideoGame["playMode"],
    numberOfPlayers: page.gameSchema.playModes.includes("MultiPlayer")
      ? { "@type": "QuantitativeValue", minValue: page.gameSchema.playModes.includes("SinglePlayer") ? 1 : 2, maxValue: 5 }
      : { "@type": "QuantitativeValue", value: 1 },
    isAccessibleForFree: true,
    inLanguage: localeMeta[defaultLocale].htmlLang,
  };
}

/** Serialize for a <script type="application/ld+json"> tag without allowing HTML injection. */
export function serializeJsonLd(data: unknown): string {
  return JSON.stringify(data).replace(/</g, "\\u003c").replace(/>/g, "\\u003e").replace(/&/g, "\\u0026");
}
