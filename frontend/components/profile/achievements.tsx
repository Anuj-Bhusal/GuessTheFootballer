import { Brain, Crown, Flame, Lock, Medal, Sparkles, Target, TrendingUp, Trophy, Users } from "lucide-react";
import type { Achievement } from "@/lib/types";
import { cn, formatDate } from "@/lib/utils";

const ICONS: Record<string, React.ComponentType<{ className?: string }>> = {
  spark: Sparkles,
  target: Target,
  flame: Flame,
  streak: TrendingUp,
  crown: Crown,
  users: Users,
  trophy: Trophy,
  brain: Brain,
  medal: Medal,
};

export function AchievementGrid({ achievements }: { achievements: Achievement[] }) {
  const unlocked = achievements.filter((a) => a.unlocked_at).length;
  return (
    <div>
      <p className="mb-3 text-sm text-muted">
        {unlocked} of {achievements.length} unlocked
      </p>
      <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {achievements.map((a) => {
          const Icon = ICONS[a.icon] ?? Medal;
          return (
          <li
            key={a.code}
            className={cn(
              "flex items-start gap-3 rounded-xl border p-4",
              a.unlocked_at ? "border-gold/40 bg-gold/5" : "border-line bg-surface opacity-60",
            )}
          >
            <span
              className={cn(
                "flex size-10 shrink-0 items-center justify-center rounded-xl",
                a.unlocked_at ? "bg-gold/15 text-gold" : "bg-surface-3 text-faint",
              )}
              aria-hidden
            >
              {a.unlocked_at ? <Icon className="size-5" /> : <Lock className="size-4" />}
            </span>
            <div className="min-w-0">
              <div className="font-semibold">{a.name}</div>
              <div className="text-xs text-muted">{a.description}</div>
              {a.unlocked_at && <div className="mt-1 text-[11px] text-gold">Unlocked {formatDate(a.unlocked_at)}</div>}
            </div>
          </li>
          );
        })}
      </ul>
    </div>
  );
}
