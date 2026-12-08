import type { Metadata } from "next";
import { ContactForm } from "@/components/marketing/contact-form";
import { ContentPage } from "@/components/marketing/content-page";
import { getPage } from "@/lib/i18n/dictionary";
import { pageMetadata } from "@/lib/seo";
import { site } from "@/lib/site";

const page = getPage("contact");

export const metadata: Metadata = pageMetadata(page);

export default function ContactPage() {
  return (
    <ContentPage page={page}>
      <ContactForm />
      {site.contactEmail && (
        <p className="mt-4 text-sm text-muted">
          Prefer e-mail? Write to{" "}
          <a className="font-semibold text-pitch underline-offset-4 hover:underline" href={`mailto:${site.contactEmail}`}>
            {site.contactEmail}
          </a>
          .
        </p>
      )}
    </ContentPage>
  );
}
