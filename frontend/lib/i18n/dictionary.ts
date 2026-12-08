import { common as enCommon } from "@/content/en/common";
import { pages as enPages } from "@/content/en/pages";
import type { CommonContent, PageContent, PageKey } from "@/content/types";
import { defaultLocale, type Locale } from "@/lib/i18n/config";

const dictionaries: Record<Locale, { common: CommonContent; pages: Record<PageKey, PageContent> }> = {
  en: { common: enCommon, pages: enPages },
};

export function getDictionary(locale: Locale = defaultLocale) {
  return dictionaries[locale];
}

export function getPage(key: PageKey, locale: Locale = defaultLocale): PageContent {
  return getDictionary(locale).pages[key];
}
