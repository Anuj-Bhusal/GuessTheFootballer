import { Crown } from "lucide-react";
import { Avatar } from "@/components/avatar";
import type { GameResult } from "@/lib/types";
import { cn, displayName } from "@/lib/utils";

export function ResultsTable({ results, meId }: { results: GameResult[]; meId: string }) {
  return (
    <ol className="space-y-2">
      {results.map((r) => (
        <li
          key={r.user.id}
          className={cn(
            "grid grid-cols-[2.5rem_1fr_auto] items-center gap-3 rounded-xl border px-4 py-3",
            r.is_winner ? "border-gold/50 bg-gold/8" : "border-line bg-surface-2/60",
            r.user.id === meId && "ring-1 ring-pitch/40",
          )}
        >
          <span className={cn("font-display text-2xl font-extrabold tabular-nums", r.is_winner ? "text-gold" : "text-faint")}>
            <span className="sr-only">Rank {r.rank}</span>
            {r.is_winner ? <Crown aria-hidden className="size-6" /> : <span aria-hidden>{r.rank}</span>}
          </span>
          <div className="flex min-w-0 items-center gap-3">
            <Avatar preset={r.user.avatar_preset} color={r.user.avatar_color} size="sm" />
            <div className="min-w-0">
              <div className="truncate font-semibold">
                {displayName(r.user)}
                {r.user.id === meId && <span className="ml-1 text-xs font-normal text-faint">(you)</span>}
              </div>
              <div className="truncate text-xs text-muted">
                {r.footballer ? (
                  <>
                    Footballer: <span className="text-fg">{r.footballer.name}</span>
                    {r.selected_by && <> · picked by {displayName(r.selected_by)}</>}
                  </>
                ) : (
                  "Footballer hidden"
                )}
              </div>
            </div>
          </div>
          <div className="text-right">
            <div className="font-display text-2xl font-bold text-gold tabular-nums">{r.score}</div>
            <div className="text-xs text-faint">
              {r.solved ? "Solved" : "Not solved"} · {r.questions_asked} Q · {r.wrong_guesses} ✗
            </div>
          </div>
        </li>
      ))}
    </ol>
  );
}
