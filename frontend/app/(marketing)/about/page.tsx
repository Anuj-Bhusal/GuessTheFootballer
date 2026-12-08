import type { Metadata } from "next";
import { ContentPage } from "@/components/marketing/content-page";
import { getPage } from "@/lib/i18n/dictionary";
import { pageMetadata } from "@/lib/seo";

const page = getPage("about");

export const metadata: Metadata = pageMetadata(page);

export default function AboutPage() {
  return <ContentPage page={page} />;
}
