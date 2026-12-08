"use client";

import { Trophy } from "lucide-react";
import Link from "next/link";
import * as React from "react";
import { useSignedInUser } from "@/components/app/auth-gate";
import { GuestBanner } from "@/components/app/guest-banner";
import { EmptyState, ErrorState } from "@/components/app/states";
import { Avatar } from "@/components/avatar";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useLeaderboard } from "@/lib/queries";
import type { Board, LeaderboardEntry, Period } from "@/lib/types";
import { cn, displayName, formatNumber } from "@/lib/utils";

const BOARDS: { id: Board; label: string; unit: string }[] = [
  { id: "daily_score", label: "Daily score", unit: "pts" },
  { id: "daily_wins", label: "Daily wins", unit: "wins" },
  { id: "daily_streak", label: "Streaks", unit: "days" },
  { id: "multiplayer_wins", label: "MP wins", unit: "wins" },
  { id: "multiplayer_score", label: "MP score", unit: "pts" },
];

export function LeaderboardView() {
  const me = useSignedInUser();
  const [board, setBoard] = React.useState<Board>("daily_score");
  const [period, setPeriod] = React.useState<Period>("all_time");
  const { data, isPending, isError, error, refetch } = useLeaderboard(board, period);
  const unit = BOARDS.find((b) => b.id === board)?.unit ?? "";
  const meListed = data?.entries.some((e) => e.user.id === me.id);

  return (
    <div className="space-y-5">
      <GuestBanner reason="leaderboard" />
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <Tabs value={board} onValueChange={(v) => setBoard(v as Board)}>
          <TabsList className="flex-wrap">
            {BOARDS.map((b) => (
              <TabsTrigger key={b.id} value={b.id}>
                {b.label}
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
        <Tabs value={period} onValueChange={(v) => setPeriod(v as Period)}>
          <TabsList>
            <TabsTrigger value="all_time">All time</TabsTrigger>
            <TabsTrigger value="weekly">This week</TabsTrigger>
          </TabsList>
        </Tabs>
      </div>

      {isPending ? (
        <div className="space-y-2">
          {Array.from({ length: 6 }, (_, i) => (
            <Skeleton key={i} className="h-14" />
          ))}
        </div>
      ) : isError ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : data.entries.length === 0 ? (
        <EmptyState icon={<Trophy />} title="No entries yet" body="Leaderboards refresh every few minutes. Play a game to get on the board!" />
      ) : (
        <ol className="space-y-1.5">
          {data.entries.map((entry) => (
            <Row key={entry.user.id} entry={entry} unit={unit} isMe={entry.user.id === me.id} />
          ))}
          {!meListed && data.me && (
            <>
              <li className="py-1 text-center text-faint">⋯</li>
              <Row entry={data.me} unit={unit} isMe />
            </>
          )}
        </ol>
      )}
      {board === "daily_streak" && <p className="text-xs text-faint">All time ranks each player&apos;s best daily-win streak; this week ranks streaks that are still alive.</p>}
    </div>
  );
}

function Row({ entry, unit, isMe }: { entry: LeaderboardEntry; unit: string; isMe: boolean }) {
  const podium = ["text-gold", "text-[#c9d3e0]", "text-[#d08a4e]"][entry.rank - 1];
  return (
    <li
      className={cn(
        "flex items-center gap-4 rounded-xl border px-4 py-2.5",
        isMe ? "border-pitch/50 bg-pitch/8" : "border-line bg-surface",
      )}
    >
      <span className={cn("w-8 text-center font-display text-2xl font-extrabold tabular-nums", podium ?? "text-faint")}>{entry.rank}</span>
      <Avatar preset={entry.user.avatar_preset} color={entry.user.avatar_color} size="sm" />
      <Link href={`/u/${encodeURIComponent(entry.user.username)}`} className="min-w-0 flex-1 truncate font-semibold hover:text-pitch">
        {displayName(entry.user)}
        {isMe && <span className="ml-1.5 text-xs font-normal text-muted">(you)</span>}
      </Link>
      <span className="font-display text-xl font-bold tabular-nums">
        {formatNumber(entry.score)} <span className="text-xs font-normal text-faint">{unit}</span>
      </span>
    </li>
  );
}
