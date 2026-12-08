"use client";

import Link from "next/link";
import Script from "next/script";
import * as React from "react";
import { use } from "react";
import { browser } from "react-dom";
import { Button } from "@/components/ui/button";
import { type Consent, onConsentChange, readConsent, writeConsent } from "@/lib/consent";
import { getDictionary } from "@/lib/i18n/dictionary";
import { site } from "@/lib/site";

/**
 * Consent-gated analytics. Only rendered when NEXT_PUBLIC_GA_MEASUREMENT_ID or
 * NEXT_PUBLIC_GTM_ID is configured. No analytics script is requested until the visitor
 * accepts; rejecting (or ignoring the banner) loads nothing.
 */
export function Analytics() {
  use(browser("Consent is stored in this browser."));
  const [consent, setConsent] = React.useState<Consent | null>(() => readConsent());
  React.useEffect(() => onConsentChange(setConsent), []);
  const { consent: text } = getDictionary().common;

  if (consent === null) {
    return (
      <section
        aria-label="Cookie consent"
        className="fixed inset-x-3 bottom-3 z-50 mx-auto flex max-w-3xl flex-col gap-3 rounded-2xl border border-line-strong bg-surface-2 p-4 shadow-2xl sm:flex-row sm:items-center"
      >
        <p className="flex-1 text-sm text-muted">
          {text.text}{" "}
          <Link href="/privacy#cookies" className="font-semibold text-pitch underline-offset-4 hover:underline">
            {text.policy}
          </Link>
        </p>
        <div className="flex shrink-0 gap-2">
          <Button variant="secondary" size="sm" onClick={() => writeConsent("denied")}>
            {text.reject}
          </Button>
          <Button size="sm" onClick={() => writeConsent("granted")}>
            {text.accept}
          </Button>
        </div>
      </section>
    );
  }
  if (consent !== "granted") return null;

  return (
    <>
      {site.gaMeasurementId && (
        <>
          <Script src={`https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(site.gaMeasurementId)}`} strategy="afterInteractive" />
          <Script id="ga4-init" strategy="afterInteractive">
            {`window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}gtag('consent','default',{ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied',analytics_storage:'granted'});gtag('js',new Date());gtag('config',${JSON.stringify(site.gaMeasurementId)},{anonymize_ip:true});`}
          </Script>
        </>
      )}
      {site.gtmId && (
        <Script id="gtm-init" strategy="afterInteractive">
          {`(function(w,d,s,l,i){w[l]=w[l]||[];w[l].push({'gtm.start':new Date().getTime(),event:'gtm.js'});var f=d.getElementsByTagName(s)[0],j=d.createElement(s),dl=l!='dataLayer'?'&l='+l:'';j.async=true;j.src='https://www.googletagmanager.com/gtm.js?id='+i+dl;f.parentNode.insertBefore(j,f);})(window,document,'script','dataLayer',${JSON.stringify(site.gtmId)});`}
        </Script>
      )}
    </>
  );
}
