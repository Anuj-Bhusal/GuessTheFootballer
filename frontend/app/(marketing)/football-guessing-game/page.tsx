import type { Metadata } from "next";
import { ContentPage } from "@/components/marketing/content-page";
import { getPage } from "@/lib/i18n/dictionary";
import { pageMetadata } from "@/lib/seo";

const page = getPage("guessingGame");

export const metadata: Metadata = pageMetadata(page);

export default function FootballGuessingGamePage() {
  return <ContentPage page={page} />;
}
