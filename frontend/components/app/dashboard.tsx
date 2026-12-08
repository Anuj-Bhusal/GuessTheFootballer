"use client";

import { ArrowRight, Flame, Shuffle, Target, Trophy, Users } from "lucide-react";
import Link from "next/link";
import { ActiveBanner } from "@/components/app/active-banner";
import { useSignedInUser } from "@/components/app/auth-gate";
import { DailyOverviewPanel } from "@/components/daily/daily-overview";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useStatistics } from "@/lib/queries";
import { displayName, formatNumber, formatPercent } from "@/lib/utils";

export function Dashboard() {
  const me = useSignedInUser();
  const { data: stats } = useStatistics();
  return (
    <div className="space-y-10">
      <PageHeader
        eyebrow="Dashboard"
        title={`Hi, ${displayName({ display_name: me.profile.display_name, username: me.username })}`}
        description="Your daily puzzles, live games and form at a glance."
      />
      {!me.is_guest && !me.email_verified && (
        <p className="rounded-xl border border-gold/40 bg-gold/10 px-4 py-3 text-sm text-gold">
          Please verify your e-mail address. Check your inbox for the link, or resend it from{" "}
          <Link href="/settings" className="font-semibold underline">
            settings
          </Link>
          .
        </p>
      )}
      <ActiveBanner />

      <section>
        <div className="mb-4 flex items-end justify-between">
          <h2 className="font-display text-2xl font-bold uppercase">Daily challenge</h2>
          <Link href="/daily" className="text-sm font-semibold text-pitch hover:underline">
            History →
          </Link>
        </div>
        <DailyOverviewPanel />
      </section>

      <section className="grid gap-4 md:grid-cols-2">
        <div className="flex flex-col rounded-2xl border border-line bg-surface p-6">
          <span className="flex size-11 items-center justify-center rounded-xl bg-info/10 text-info">
            <Shuffle className="size-5" />
          </span>
          <h3 className="mt-4 font-display text-2xl font-bold uppercase">Quick match</h3>
          <p className="mt-1 flex-1 text-sm text-muted">Get matched with 2–5 players and race to unmask your footballer.</p>
          <Button asChild className="mt-5 self-start">
            <Link href="/play">
              Find a match <ArrowRight />
            </Link>
          </Button>
        </div>
        <div className="flex flex-col rounded-2xl border border-line bg-surface p-6">
          <span className="flex size-11 items-center justify-center rounded-xl bg-gold/10 text-gold">
            <Users className="size-5" />
          </span>
          <h3 className="mt-4 font-display text-2xl font-bold uppercase">Private room</h3>
          <p className="mt-1 flex-1 text-sm text-muted">Create a room and invite up to four friends with a code or link.</p>
          <Button asChild variant="secondary" className="mt-5 self-start">
            <Link href="/play#rooms">
              Create or join <ArrowRight />
            </Link>
          </Button>
        </div>
      </section>

      <section>
        <div className="mb-4 flex items-end justify-between">
          <h2 className="font-display text-2xl font-bold uppercase">Your form</h2>
          <Link href="/profile" className="text-sm font-semibold text-pitch hover:underline">
            All stats →
          </Link>
        </div>
        {stats ? (
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Tile icon={<Flame />} label="Daily streak" value={String(stats.daily_current_streak)} hint={`Best ${stats.daily_best_streak}`} />
            <Tile icon={<Target />} label="Daily win rate" value={formatPercent(stats.daily_completion_rate)} hint={`${stats.daily_won}/${stats.daily_played} solved`} />
            <Tile icon={<Trophy />} label="Multiplayer wins" value={formatNumber(stats.mp_won)} hint={`${stats.mp_played} played`} />
            <Tile icon={<Users />} label="Total score" value={formatNumber(stats.daily_total_score + stats.mp_total_score)} hint="Daily + multiplayer" />
          </div>
        ) : (
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-28" />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

export function Tile({ icon, label, value, hint }: { icon?: React.ReactNode; label: string; value: string; hint?: string }) {
  return (
    <div className="rounded-2xl border border-line bg-surface p-4">
      <div className="flex items-center gap-2 text-xs font-semibold tracking-wider text-faint uppercase [&_svg]:size-3.5">
        {icon}
        {label}
      </div>
      <div className="mt-2 font-display text-3xl font-bold tabular-nums">{value}</div>
      {hint && <div className="text-xs text-muted">{hint}</div>}
    </div>
  );
}
