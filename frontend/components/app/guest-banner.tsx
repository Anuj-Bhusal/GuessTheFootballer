"use client";

import { Flame } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useSignedInUser } from "@/components/app/auth-gate";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/** Invites a guest to save their progress. Renders nothing for signed-in accounts. */
export function GuestBanner({ reason = "streak", className }: { reason?: "streak" | "leaderboard"; className?: string }) {
  const me = useSignedInUser();
  const pathname = usePathname();
  if (!me.is_guest) return null;
  const next = encodeURIComponent(pathname);
  return (
    <div
      className={cn(
        "flex flex-col gap-3 rounded-xl border border-gold/40 bg-gold/10 px-4 py-3 text-sm sm:flex-row sm:items-center sm:justify-between",
        className,
      )}
    >
      <p className="flex items-start gap-2 text-fg">
        <Flame aria-hidden className="mt-0.5 size-4 shrink-0 text-[#ff9142]" />
        <span>
          You&apos;re playing as <strong>{me.profile.display_name ?? me.username}</strong>.{" "}
          {reason === "streak"
            ? "Create a free account (or continue with Google) to save your daily streak. Everything you've played as a guest comes with you."
            : "Guests aren't ranked. Create a free account (or continue with Google) to get on the leaderboards, and keep your guest results."}
        </span>
      </p>
      <div className="flex shrink-0 gap-2">
        <Button asChild size="sm">
          <Link href={`/register?next=${next}`}>Save progress</Link>
        </Button>
        <Button asChild size="sm" variant="secondary">
          <Link href={`/login?next=${next}`}>Sign in</Link>
        </Button>
      </div>
    </div>
  );
}
