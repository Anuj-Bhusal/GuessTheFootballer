"use client";

import { CalendarDays, Heart, MapPin } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useSignedInUser } from "@/components/app/auth-gate";
import { ErrorState, NotFoundState, PageSkeleton } from "@/components/app/states";
import { Avatar } from "@/components/avatar";
import { AchievementGrid } from "@/components/profile/achievements";
import { StatsGrid } from "@/components/profile/stats-grid";
import { Button } from "@/components/ui/button";
import { useAchievements, usePublicProfile, useStatistics } from "@/lib/queries";
import type { Achievement, PublicUser, Statistics } from "@/lib/types";
import { displayName, formatDate } from "@/lib/utils";

function regionName(code: string): string {
  try {
    return new Intl.DisplayNames(["en"], { type: "region" }).of(code) ?? code;
  } catch {
    return code;
  }
}

function ProfileLayout({
  user,
  bio,
  country,
  club,
  memberSince,
  stats,
  achievements,
  actions,
}: {
  user: PublicUser;
  bio?: string | null;
  country?: string | null;
  club?: string | null;
  memberSince: string;
  stats?: Statistics;
  achievements?: Achievement[];
  actions?: React.ReactNode;
}) {
  return (
    <div className="space-y-10">
      <div className="flex flex-col gap-5 rounded-2xl border border-line bg-surface p-6 sm:flex-row sm:items-center">
        <Avatar preset={user.avatar_preset} color={user.avatar_color} size="xl" />
        <div className="min-w-0 flex-1">
          <h1 className="font-display text-4xl font-extrabold uppercase">{displayName(user)}</h1>
          <div className="text-sm text-muted">@{user.username}</div>
          {bio && <p className="mt-2 max-w-xl text-sm">{bio}</p>}
          <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted">
            {country && (
              <span className="flex items-center gap-1.5">
                <MapPin className="size-3.5" /> {regionName(country)}
              </span>
            )}
            {club && (
              <span className="flex items-center gap-1.5">
                <Heart className="size-3.5" /> {club}
              </span>
            )}
            <span className="flex items-center gap-1.5">
              <CalendarDays className="size-3.5" /> Joined {formatDate(memberSince)}
            </span>
          </div>
        </div>
        {actions}
      </div>
      <section>
        <h2 className="mb-4 font-display text-2xl font-bold uppercase">Statistics</h2>
        {stats ? <StatsGrid stats={stats} /> : <div className="h-40 animate-pulse rounded-2xl bg-surface-3/50" />}
      </section>
      <section>
        <h2 className="mb-4 font-display text-2xl font-bold uppercase">Achievements</h2>
        {achievements ? <AchievementGrid achievements={achievements} /> : <div className="h-40 animate-pulse rounded-2xl bg-surface-3/50" />}
      </section>
    </div>
  );
}

export function MyProfile() {
  const me = useSignedInUser();
  const { data: stats } = useStatistics();
  const { data: achievements } = useAchievements();
  return (
    <ProfileLayout
      user={{
        id: me.id,
        username: me.username,
        display_name: me.profile.display_name,
        avatar_preset: me.profile.avatar_preset,
        avatar_color: me.profile.avatar_color,
      }}
      bio={me.profile.bio}
      country={me.profile.country_code}
      club={me.profile.favorite_club}
      memberSince={me.created_at}
      stats={stats}
      achievements={achievements}
      actions={
        <Button asChild variant="secondary">
          <Link href="/settings">Edit profile</Link>
        </Button>
      }
    />
  );
}

export function PublicProfileView() {
  const { username } = useParams<{ username: string }>();
  const { data, isPending, isError, error, refetch } = usePublicProfile(decodeURIComponent(username));
  if (isPending) return <PageSkeleton />;
  if (isError) return <ErrorState error={error} onRetry={() => void refetch()} />;
  if (!data) return <NotFoundState title="Player not found" body="No player has that username." href="/leaderboard" cta="Leaderboards" />;
  return (
    <ProfileLayout
      user={data.user}
      bio={data.bio}
      country={data.country_code}
      club={data.favorite_club}
      memberSince={data.member_since}
      stats={data.statistics}
      achievements={data.achievements}
    />
  );
}
