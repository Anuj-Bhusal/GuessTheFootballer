import type { Metadata } from "next";
import { Suspense } from "react";
import { AppProviders } from "@/components/app/app-providers";
import { AuthGate } from "@/components/app/auth-gate";
import { PageSkeleton } from "@/components/app/states";
import { NOINDEX } from "@/lib/seo";

// Personal pages: never indexed (also sent as an X-Robots-Tag header, see next.config.ts).
export const metadata: Metadata = { robots: NOINDEX };

// Everything below is personal to the signed-in player, so it renders in the browser after
// the session check. The prerendered shell is just the skeleton.
export default function AppLayout({ children }: LayoutProps<"/">) {
  return (
    <AppProviders>
      <Suspense fallback={<PageSkeleton />}>
        <AuthGate fallback={<PageSkeleton />}>{children}</AuthGate>
      </Suspense>
    </AppProviders>
  );
}
