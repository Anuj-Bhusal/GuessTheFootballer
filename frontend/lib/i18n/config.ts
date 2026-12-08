// Locale configuration. English is the only language today; the content layer
// (content/<locale>/*) is keyed by locale so translations can be added without touching
// page components. Add hreflang alternates only once a real translation exists.

export const locales = ["en"] as const;
export type Locale = (typeof locales)[number];
export const defaultLocale: Locale = "en";

export const localeMeta: Record<Locale, { htmlLang: string; ogLocale: string }> = {
  en: { htmlLang: "en", ogLocale: "en_GB" },
};
