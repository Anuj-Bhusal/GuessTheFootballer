"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname } from "next/navigation";
import * as React from "react";
import { use } from "react";
import { browser } from "react-dom";
import { ErrorState } from "@/components/app/states";
import { Button } from "@/components/ui/button";
import { ApiError, errorMessage, post } from "@/lib/api";
import { keys, useMe } from "@/lib/queries";
import type { Me } from "@/lib/types";

const MeContext = React.createContext<Me | null>(null);

/** The current player: a guest or a signed-in account. Only usable below <AuthGate>. */
export function useSignedInUser(): Me {
  const me = React.useContext(MeContext);
  if (!me) throw new Error("useSignedInUser must be used inside <AuthGate>");
  return me;
}

/**
 * Renders the game pages in the browser once there is a player.
 *
 * Signing in is optional: a visitor without a session gets a guest account (named after a
 * footballer) on the spot, so every mode can be played straight away. The backend decides
 * what a guest may do; this only creates the session.
 */
export function AuthGate({ children, fallback }: { children: React.ReactNode; fallback: React.ReactNode }) {
  use(browser("Game pages are rendered for the current player."));
  const { data: me, isPending, isError, error, refetch } = useMe();
  const queryClient = useQueryClient();
  const { mutate: startGuest, isError: guestFailed, error: guestError, reset } = useMutation({
    mutationFn: () => post<Me>("/auth/guest"),
    onSuccess: (guest) => queryClient.setQueryData(keys.me, guest),
  });
  const requested = React.useRef(false);

  React.useEffect(() => {
    // Once there is a player again, a later loss of the session may start a new guest.
    if (me) requested.current = false;
    else if (!isPending && me === null && !requested.current) {
      requested.current = true;
      startGuest();
    }
  }, [isPending, me, startGuest]);

  if (isError) return <ErrorState error={error} onRetry={() => void refetch()} />;
  if (guestFailed) {
    return (
      <GuestUnavailable
        error={guestError}
        onRetry={() => {
          reset();
          startGuest();
        }}
      />
    );
  }
  if (!me) return <SlowStartNotice>{fallback}</SlowStartNotice>;
  return <MeContext.Provider value={me}>{children}</MeContext.Provider>;
}

/** Free hosting puts the API to sleep when idle; say so if the first request takes a while. */
function SlowStartNotice({ children }: { children: React.ReactNode }) {
  const [slow, setSlow] = React.useState(false);
  React.useEffect(() => {
    const timer = window.setTimeout(() => setSlow(true), 5000);
    return () => window.clearTimeout(timer);
  }, []);
  return (
    <>
      {slow && (
        <p role="status" className="mx-auto mt-6 max-w-xl px-4 text-center text-sm text-muted">
          Waking up the game server… This can take up to a minute when nobody has played for a while.
        </p>
      )}
      {children}
    </>
  );
}

function GuestUnavailable({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const pathname = usePathname();
  const next = encodeURIComponent(pathname);
  const limited = error instanceof ApiError && error.code === "rate_limited";
  return (
    <div className="mx-auto my-16 flex max-w-md flex-col items-center gap-4 px-4 text-center">
      <h2 className="font-display text-2xl font-bold uppercase">Couldn&apos;t start a guest game</h2>
      <p className="text-sm text-muted">
        {limited
          ? "Lots of new guests are arriving from your network right now. Sign in, or try again in a little while."
          : errorMessage(error, "We couldn't reach the game server. Check your connection and try again.")}
      </p>
      <div className="flex flex-wrap justify-center gap-2">
        <Button variant="secondary" onClick={onRetry}>
          Try again
        </Button>
        <Button asChild>
          <Link href={`/login?next=${next}`}>Sign in</Link>
        </Button>
      </div>
    </div>
  );
}
