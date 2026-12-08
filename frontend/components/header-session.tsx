"use client";

import { lazy, Suspense, use } from "react";
import { browser } from "react-dom";
import { useMe } from "@/lib/queries";

// Code-split: only signed-in visitors download the account menu.
const HeaderAccount = lazy(() => import("@/components/header-account"));

export function HeaderSession({ publicNav, signedOut }: { publicNav: React.ReactNode; signedOut: React.ReactNode }) {
  use(browser("The header depends on the signed-in session."));
  const { data: me, isPending } = useMe();

  // Until the session (and, when signed in, the menu chunk) is ready, show the same
  // server-rendered public header, so nothing shifts.
  const publicHeader = (
    <>
      {publicNav}
      {signedOut}
    </>
  );
  if (isPending || !me) return publicHeader;
  return (
    <Suspense fallback={publicHeader}>
      <HeaderAccount me={me} />
    </Suspense>
  );
}
