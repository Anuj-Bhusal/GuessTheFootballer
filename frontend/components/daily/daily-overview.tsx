"use client";

import { CalendarDays, Check, Flame, X } from "lucide-react";
import Link from "next/link";
import { useSignedInUser } from "@/components/app/auth-gate";
import { GuestBanner } from "@/components/app/guest-banner";
import { ErrorState } from "@/components/app/states";
import { ResetCountdown } from "@/components/daily/countdown";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { useDailyHistory, useDailyOverview } from "@/lib/queries";
import type { DailySummary } from "@/lib/types";
import { DIFFICULTY_LABEL, cn, formatDate, formatNumber } from "@/lib/utils";

const BLURB = {
  easy: "Well-known modern stars. Full hints.",
  normal: "A wider pool. Match / close hints.",
  hard: "Deep cuts. Rank and temperature only.",
};

const STATUS_LABEL: Record<string, string> = {
  not_started: "Not started",
  in_progress: "In progress",
  won: "Solved",
  lost: "Out of guesses",
  gave_up: "Gave up",
};

export function DifficultyCard({ summary }: { summary: DailySummary }) {
  const done = summary.status === "won" || summary.status === "lost" || summary.status === "gave_up";
  return (
    <Link
      href={`/daily/${summary.difficulty}`}
      className={cn(
        "group flex flex-col rounded-2xl border bg-surface p-5 transition-[border-color,transform] hover:-translate-y-0.5",
        summary.status === "won" ? "border-pitch/50" : "border-line hover:border-line-strong",
      )}
    >
      <div className="flex items-center justify-between">
        <span className="font-display text-2xl font-extrabold uppercase">{DIFFICULTY_LABEL[summary.difficulty]}</span>
        {summary.status === "won" ? (
          <Badge tone="pitch">
            <Check /> Solved
          </Badge>
        ) : done ? (
          <Badge tone="danger">
            <X /> {STATUS_LABEL[summary.status]}
          </Badge>
        ) : summary.status === "in_progress" ? (
          <Badge tone="gold">In progress</Badge>
        ) : (
          <Badge>New</Badge>
        )}
      </div>
      <p className="mt-1 text-sm text-muted">{BLURB[summary.difficulty]}</p>
      <div className="mt-5 grid grid-cols-3 gap-2 text-center">
        <Mini label="Guesses" value={`${summary.guess_count}/${summary.max_attempts}`} />
        <Mini label="Best" value={summary.best_rank ? formatNumber(summary.best_rank) : "—"} />
        <Mini label="Score" value={formatNumber(summary.score)} />
      </div>
      <span className="mt-5 text-sm font-semibold text-pitch">
        {done ? "Review →" : summary.status === "in_progress" ? "Continue →" : "Play →"}
      </span>
    </Link>
  );
}

function Mini({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl bg-surface-2 px-2 py-2">
      <div className="font-display text-lg font-bold tabular-nums">{value}</div>
      <div className="text-[11px] tracking-wider text-faint uppercase">{label}</div>
    </div>
  );
}

export function DailyOverviewPanel() {
  const me = useSignedInUser();
  const { data, isPending, isError, error, refetch } = useDailyOverview();
  if (isPending) {
    return (
      <div className="grid gap-4 md:grid-cols-3">
        <Skeleton className="h-60" />
        <Skeleton className="h-60" />
        <Skeleton className="h-60" />
      </div>
    );
  }
  if (isError) return <ErrorState error={error} onRetry={() => void refetch()} />;
  return (
    <div className="space-y-4">
      <GuestBanner />
      <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-sm text-muted">
        <span className="flex items-center gap-2">
          <CalendarDays className="size-4" /> {formatDate(data.date)}
        </span>
        <span className="flex items-center gap-2">
          <Flame className={cn("size-4", data.current_streak > 0 && "text-[#ff9142]")} /> Streak:{" "}
          {me.is_guest ? <span>saved once you sign in</span> : <strong className="text-fg">{data.current_streak}</strong>}
        </span>
        <span>
          New footballers in <ResetCountdown at={data.next_reset_at} className="font-semibold text-fg tabular-nums" />
        </span>
      </div>
      <div className="grid gap-4 md:grid-cols-3">
        {data.difficulties.map((summary) => (
          <DifficultyCard key={summary.difficulty} summary={summary} />
        ))}
      </div>
    </div>
  );
}

export function DailyHistoryList() {
  const { data, isPending } = useDailyHistory();
  if (isPending) return <Skeleton className="h-40" />;
  if (!data?.length) return <p className="text-sm text-muted">Your finished daily puzzles will appear here.</p>;
  return (
    <div className="overflow-hidden rounded-2xl border border-line">
      <table className="w-full text-sm">
        <thead className="bg-surface-2 text-left text-xs tracking-wider text-faint uppercase">
          <tr>
            <th className="px-4 py-2.5 font-semibold">Date</th>
            <th className="px-4 py-2.5 font-semibold">Mode</th>
            <th className="hidden px-4 py-2.5 font-semibold sm:table-cell">Answer</th>
            <th className="px-4 py-2.5 text-right font-semibold">Guesses</th>
            <th className="px-4 py-2.5 text-right font-semibold">Score</th>
          </tr>
        </thead>
        <tbody>
          {data.map((item) => (
            <tr key={`${item.date}-${item.difficulty}`} className="border-t border-line">
              <td className="px-4 py-2.5 whitespace-nowrap">{formatDate(item.date)}</td>
              <td className="px-4 py-2.5">
                <span className="flex items-center gap-2">
                  {DIFFICULTY_LABEL[item.difficulty]}
                  {item.status === "won" ? <Check className="size-3.5 text-pitch" /> : <X className="size-3.5 text-danger" />}
                </span>
              </td>
              <td className="hidden px-4 py-2.5 text-muted sm:table-cell">{item.answer_name ?? "—"}</td>
              <td className="px-4 py-2.5 text-right tabular-nums">{item.guess_count}</td>
              <td className="px-4 py-2.5 text-right font-semibold tabular-nums">{formatNumber(item.score)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
