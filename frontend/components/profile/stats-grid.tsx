import { Flame, Gauge, Medal, MessageCircleQuestion, Swords, Target, Trophy, Zap } from "lucide-react";
import { Tile } from "@/components/app/dashboard";
import type { Statistics } from "@/lib/types";
import { formatNumber, formatPercent } from "@/lib/utils";

export function StatsGrid({ stats }: { stats: Statistics }) {
  return (
    <div className="space-y-6">
      <div>
        <h3 className="mb-3 text-xs font-semibold tracking-widest text-faint uppercase">Daily challenge</h3>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Tile icon={<Target />} label="Played" value={formatNumber(stats.daily_played)} hint={`${stats.daily_won} won · ${stats.daily_lost} lost`} />
          <Tile icon={<Gauge />} label="Win rate" value={formatPercent(stats.daily_completion_rate)} />
          <Tile
            icon={<Zap />}
            label="Avg. guesses"
            value={stats.daily_average_guesses != null ? stats.daily_average_guesses.toFixed(1) : "—"}
            hint="per solved puzzle"
          />
          <Tile icon={<Flame />} label="Streak" value={String(stats.daily_current_streak)} hint={`Best ${stats.daily_best_streak}`} />
        </div>
      </div>
      <div>
        <h3 className="mb-3 text-xs font-semibold tracking-widest text-faint uppercase">Multiplayer</h3>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Tile icon={<Swords />} label="Games" value={formatNumber(stats.mp_played)} />
          <Tile icon={<Trophy />} label="Wins" value={formatNumber(stats.mp_won)} hint={formatPercent(stats.mp_win_rate)} />
          <Tile icon={<Medal />} label="Solved" value={formatNumber(stats.mp_correct_guesses)} />
          <Tile icon={<MessageCircleQuestion />} label="Questions" value={formatNumber(stats.mp_questions_asked)} />
        </div>
      </div>
    </div>
  );
}
