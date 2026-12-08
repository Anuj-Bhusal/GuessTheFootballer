"use client";

// Analytics consent, stored locally. Analytics scripts are only loaded after "granted".

export type Consent = "granted" | "denied";
const KEY = "gtf_consent";
const EVENT = "gtf:consent-change";

export function readConsent(): Consent | null {
  try {
    const value = window.localStorage.getItem(KEY);
    return value === "granted" || value === "denied" ? value : null;
  } catch {
    return null;
  }
}

export function writeConsent(value: Consent | null): void {
  try {
    if (value) window.localStorage.setItem(KEY, value);
    else window.localStorage.removeItem(KEY);
  } catch {
    // Storage unavailable (private mode): the choice lasts for this page view only.
  }
  if (value !== "granted") {
    // If analytics already loaded in this page view, tell it to stop storing data right away.
    const gtag = (window as unknown as { gtag?: (...args: unknown[]) => void }).gtag;
    gtag?.("consent", "update", { analytics_storage: "denied" });
  }
  window.dispatchEvent(new CustomEvent(EVENT, { detail: value }));
}

export function onConsentChange(listener: (value: Consent | null) => void): () => void {
  const handler = (event: Event) => listener((event as CustomEvent<Consent | null>).detail);
  window.addEventListener(EVENT, handler);
  return () => window.removeEventListener(EVENT, handler);
}
