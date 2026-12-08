"use client";

import { writeConsent } from "@/lib/consent";

/** Re-opens the analytics consent banner. */
export function CookieSettingsButton() {
  return (
    <button type="button" onClick={() => writeConsent(null)} className="text-muted transition-colors hover:text-fg">
      Cookie settings
    </button>
  );
}
