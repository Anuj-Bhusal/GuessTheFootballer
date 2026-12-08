import { Check, Crown, LogOut, X } from "lucide-react";
import { Avatar } from "@/components/avatar";
import type { GameState, Participant } from "@/lib/types";
import { cn, displayName } from "@/lib/utils";

const STATUS: Record<Participant["status"], { label: string; className: string }> = {
  playing: { label: "Playing", className: "text-muted" },
  solved: { label: "Solved", className: "text-pitch" },
  failed: { label: "Out of guesses", className: "text-danger" },
  forfeited: { label: "Forfeited", className: "text-danger" },
  left: { label: "Left", className: "text-faint" },
};

export function PlayersPanel({ game, meId }: { game: GameState; meId: string }) {
  const selecting = game.status === "selecting";
  return (
    <ul className="space-y-1.5">
      {game.participants.map((p) => {
        const status = STATUS[p.status];
        return (
          <li
            key={p.user.id}
            className={cn(
              "flex items-center gap-3 rounded-xl px-3 py-2.5 ring-1 ring-inset transition-colors",
              p.is_turn && !selecting ? "bg-pitch/10 ring-pitch/40" : "ring-transparent",
            )}
          >
            <div className="relative">
              <Avatar preset={p.user.avatar_preset} color={p.user.avatar_color} size="sm" />
              <span className={cn("absolute -right-0.5 -bottom-0.5 size-2.5 rounded-full ring-2 ring-surface", p.online ? "bg-pitch" : "bg-faint")} />
            </div>
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-1.5 text-sm font-semibold">
                <span className="truncate">{displayName(p.user)}</span>
                {p.user.id === meId && <span className="text-xs font-normal text-faint">(you)</span>}
                {p.solved_order === 1 && <Crown className="size-3.5 text-gold" />}
              </div>
              <div className={cn("text-xs", status.className)}>
                {selecting ? (
                  p.has_selected ? (
                    <span className="flex items-center gap-1 text-pitch">
                      <Check className="size-3" /> Picked
                    </span>
                  ) : (
                    <span className="text-muted">Picking…</span>
                  )
                ) : p.is_turn ? (
                  <span className="font-semibold text-pitch">Their turn</span>
                ) : (
                  <span className="flex items-center gap-1">
                    {p.status === "left" && <LogOut className="size-3" />}
                    {(p.status === "failed" || p.status === "forfeited") && <X className="size-3" />}
                    {status.label}
                  </span>
                )}
              </div>
            </div>
            <div className="text-right text-xs text-faint tabular-nums">
              <div title="Questions asked">{p.questions_asked} Q</div>
              <div title="Wrong guesses">{p.wrong_guesses} ✗</div>
            </div>
            {p.score > 0 && <div className="w-12 text-right font-display text-lg font-bold text-gold tabular-nums">{p.score}</div>}
          </li>
        );
      })}
    </ul>
  );
}
