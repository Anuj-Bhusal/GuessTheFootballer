"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Flag, ListOrdered, History } from "lucide-react";
import Link from "next/link";
import * as React from "react";
import { toast } from "sonner";
import { ErrorState, NotFoundState } from "@/components/app/states";
import { AnswerCard } from "@/components/daily/answer-card";
import { ResetCountdown } from "@/components/daily/countdown";
import { GuessRow } from "@/components/daily/guess-row";
import { PlayerSearch } from "@/components/game/player-search";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { LiveRegion } from "@/components/ui/live-region";
import { Skeleton } from "@/components/ui/skeleton";
import { announceAchievements } from "@/lib/achievements";
import { ApiError, errorMessage, post } from "@/lib/api";
import { keys, useDailyState } from "@/lib/queries";
import type { DailyState, Difficulty, GuessResult, PlayerSuggestion } from "@/lib/types";
import { DIFFICULTY_LABEL, TEMPERATURE, cn, formatDate, formatNumber } from "@/lib/utils";

const HINT_NOTE = {
  full: "Full hints: what each guess shares with the answer.",
  partial: "Partial hints: match / close / different, plus the era direction.",
  minimal: "Hard mode: only the rank and temperature.",
};

export function DailyBoard({ difficulty, date }: { difficulty: Difficulty; date?: string }) {
  const queryClient = useQueryClient();
  const { data: state, isPending, isError, error, refetch } = useDailyState(difficulty, date);
  const [sort, setSort] = React.useState<"rank" | "recent">("rank");
  const [lastGuess, setLastGuess] = React.useState<number | null>(null);
  const [giveUpOpen, setGiveUpOpen] = React.useState(false);
  const [announcement, setAnnouncement] = React.useState<string | null>(null);

  const setState = (next: DailyState) => {
    queryClient.setQueryData(keys.daily(difficulty, date), next);
    void queryClient.invalidateQueries({ queryKey: keys.dailyOverview });
  };

  const guess = useMutation({
    mutationFn: (player: PlayerSuggestion) => post<GuessResult>(`/daily/${difficulty}/guess`, { player_id: player.id }),
    onSuccess: (result) => {
      setState(result.state);
      setLastGuess(result.guess.guess_number);
      const g = result.guess;
      const temp = TEMPERATURE[g.temperature]?.label ?? g.temperature;
      const hints = g.attributes
        .filter((a) => a.status !== "unknown")
        .map((a) => `${a.label} ${a.status === "miss" ? "different" : a.status}`)
        .join(", ");
      setAnnouncement(
        g.is_correct
          ? `${g.name} is correct! You solved it in ${g.guess_number} ${g.guess_number === 1 ? "guess" : "guesses"}.`
          : `${g.name}: rank ${g.rank ?? "unknown"}, ${temp}.${hints ? ` ${hints}.` : ""} ${result.state.guesses_left} guesses left.`,
      );
      if (result.guess.is_correct) toast.success("Correct! You found today's footballer.");
      else if (result.state.status === "lost") toast("Out of guesses. Here's today's answer.");
      void announceAchievements(queryClient, result.unlocked_achievements);
      if (result.state.status !== "in_progress") {
        void queryClient.invalidateQueries({ queryKey: keys.statistics });
        void queryClient.invalidateQueries({ queryKey: keys.dailyHistory });
      }
    },
    onError: (err) => {
      if (err instanceof ApiError && err.code === "daily_finished") void refetch();
      toast.error(errorMessage(err));
    },
  });

  const giveUp = useMutation({
    mutationFn: () => post<DailyState>(`/daily/${difficulty}/give-up`),
    onSuccess: (next) => {
      setState(next);
      setGiveUpOpen(false);
      void queryClient.invalidateQueries({ queryKey: keys.statistics });
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  const guessedIds = React.useMemo(() => new Set(state?.guesses.map((g) => g.player_id)), [state?.guesses]);
  const sorted = React.useMemo(() => {
    const list = [...(state?.guesses ?? [])];
    if (sort === "recent") return list.sort((a, b) => b.guess_number - a.guess_number);
    return list.sort((a, b) => (a.rank ?? Number.MAX_SAFE_INTEGER) - (b.rank ?? Number.MAX_SAFE_INTEGER));
  }, [state?.guesses, sort]);

  if (isPending) return <BoardSkeleton />;
  if (isError) {
    if (error instanceof ApiError && (error.status === 404 || error.status === 400)) {
      return <NotFoundState title="No puzzle here" body={error.message} href="/daily" cta="Today's puzzles" />;
    }
    return <ErrorState error={error} onRetry={() => void refetch()} />;
  }
  if (!state) return null;

  const finished = state.status === "won" || state.status === "lost" || state.status === "gave_up";
  const latest = lastGuess ? state.guesses.find((g) => g.guess_number === lastGuess) : undefined;
  const used = state.max_attempts - state.guesses_left;

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_300px]">
      <LiveRegion message={announcement} />
      <div className="min-w-0 space-y-5">
        <h1 className="sr-only">
          {DIFFICULTY_LABEL[difficulty]} daily footballer puzzle
        </h1>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={difficulty === "easy" ? "pitch" : difficulty === "normal" ? "gold" : "danger"}>
            {DIFFICULTY_LABEL[difficulty]}
          </Badge>
          <Badge>{formatDate(state.date)}</Badge>
          {state.status === "won" && <Badge tone="pitch">Solved</Badge>}
          {state.status === "lost" && <Badge tone="danger">Out of guesses</Badge>}
          {state.status === "gave_up" && <Badge>Gave up</Badge>}
        </div>

        {state.playable && !finished ? (
          <div className="space-y-2">
            <PlayerSearch
              endpoint="/daily/search"
              onPick={(player) => guess.mutateAsync(player).then(() => undefined, () => undefined)}
              pending={guess.isPending}
              excludeIds={guessedIds}
              autoFocus
            />
            <p className="text-xs text-faint">{HINT_NOTE[state.hint_detail]}</p>
          </div>
        ) : !finished ? (
          <p className="rounded-xl border border-line bg-surface p-4 text-sm text-muted">
            This puzzle is no longer playable. Past puzzles show their answers.
          </p>
        ) : null}

        {state.answer && <AnswerCard answer={state.answer} won={state.status === "won"} />}

        {latest && !latest.is_correct && sort === "rank" && (
          <div>
            <div className="mb-2 text-xs font-semibold tracking-widest text-muted uppercase">Latest guess</div>
            <ul>
              <GuessRow guess={latest} poolSize={state.pool_size} highlight />
            </ul>
          </div>
        )}

        {state.guesses.length > 0 ? (
          <div>
            <div className="mb-2 flex items-center justify-between">
              <span className="text-xs font-semibold tracking-widest text-muted uppercase">
                {state.guesses.length} {state.guesses.length === 1 ? "guess" : "guesses"}
              </span>
              <div className="flex gap-1">
                <Button size="sm" variant={sort === "rank" ? "secondary" : "ghost"} onClick={() => setSort("rank")}>
                  <ListOrdered /> Closest
                </Button>
                <Button size="sm" variant={sort === "recent" ? "secondary" : "ghost"} onClick={() => setSort("recent")}>
                  <History /> Latest
                </Button>
              </div>
            </div>
            <ul className="space-y-2">
              {sorted.map((g) => (
                <GuessRow key={g.guess_number} guess={g} poolSize={state.pool_size} highlight={g.guess_number === lastGuess && sort === "recent"} />
              ))}
            </ul>
          </div>
        ) : (
          !finished && (
            <div className="rounded-2xl border border-dashed border-line-strong p-8 text-center text-sm text-muted">
              Start with any footballer you know. Every guess is ranked against today&apos;s hidden player among{" "}
              {formatNumber(state.pool_size)} footballers.
            </div>
          )
        )}
      </div>

      <aside className="space-y-4 lg:sticky lg:top-24 lg:self-start">
        <div className="rounded-2xl border border-line bg-surface p-5">
          <div className="grid grid-cols-2 gap-4">
            <Stat label="Guesses" value={`${used}/${state.max_attempts}`} />
            <Stat label="Best rank" value={state.best_rank ? formatNumber(state.best_rank) : "—"} />
            <Stat label="Score" value={formatNumber(state.score)} accent={state.status === "won"} />
            <Stat label="Pool" value={formatNumber(state.pool_size)} />
          </div>
          <div className="mt-4 h-1.5 overflow-hidden rounded-full bg-surface-3">
            <div className="h-full rounded-full bg-pitch" style={{ width: `${(used / state.max_attempts) * 100}%` }} />
          </div>
          {state.playable && !finished && (
            <Button variant="danger" size="sm" className="mt-5 w-full" onClick={() => setGiveUpOpen(true)} disabled={state.guess_count === 0}>
              <Flag /> Give up
            </Button>
          )}
        </div>
        <div className="rounded-2xl border border-line bg-surface p-5 text-sm">
          <div className="text-xs font-semibold tracking-widest text-muted uppercase">Next footballer in</div>
          <ResetCountdown at={state.next_reset_at} className="mt-1 block font-display text-3xl font-bold tabular-nums" />
          <Link href="/daily" className="mt-3 inline-block text-pitch hover:underline">
            Other difficulties →
          </Link>
        </div>
      </aside>

      <Dialog open={giveUpOpen} onOpenChange={setGiveUpOpen}>
        <DialogContent>
          <DialogTitle>Give up?</DialogTitle>
          <DialogDescription>
            The answer will be revealed and today&apos;s {DIFFICULTY_LABEL[difficulty].toLowerCase()} puzzle will count as a loss. Streaks
            count a win on any difficulty, so another puzzle today can still keep yours alive.
          </DialogDescription>
          <div className="mt-6 flex justify-end gap-2">
            <DialogClose asChild>
              <Button variant="ghost">Keep playing</Button>
            </DialogClose>
            <Button variant="danger" loading={giveUp.isPending} onClick={() => giveUp.mutate()}>
              Reveal answer
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function Stat({ label, value, accent }: { label: string; value: string; accent?: boolean }) {
  return (
    <div>
      <div className="text-xs font-semibold tracking-wider text-faint uppercase">{label}</div>
      <div className={cn("font-display text-2xl font-bold tabular-nums", accent && "text-pitch")}>{value}</div>
    </div>
  );
}

function BoardSkeleton() {
  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_300px]">
      <div className="space-y-4">
        <Skeleton className="h-6 w-40" />
        <Skeleton className="h-12" />
        <Skeleton className="h-24" />
        <Skeleton className="h-24" />
      </div>
      <Skeleton className="h-56" />
    </div>
  );
}
