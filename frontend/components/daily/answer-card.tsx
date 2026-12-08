import { Trophy } from "lucide-react";
import type { DailyAnswer } from "@/lib/types";

export function AnswerCard({ answer, won }: { answer: DailyAnswer; won: boolean }) {
  const rows: [string, string[]][] = [
    ["Nationality", answer.nationalities],
    ["Positions", answer.positions],
    ["Clubs", answer.clubs],
    ["National teams", answer.national_teams],
    ["Individual awards", answer.awards],
  ];
  return (
    <div className="overflow-hidden rounded-2xl border border-gold/40 bg-linear-to-br from-gold/10 via-surface to-surface">
      <div className="flex items-start gap-4 p-5">
        <span className="flex size-12 shrink-0 items-center justify-center rounded-xl bg-gold/15 text-gold">
          <Trophy className="size-6" />
        </span>
        <div className="min-w-0">
          <div className="text-xs font-semibold tracking-widest text-gold uppercase">
            {won ? "You found the footballer" : "Today's footballer was"}
          </div>
          <h2 className="mt-1 font-display text-3xl font-extrabold uppercase">{answer.name}</h2>
          {answer.description && <p className="mt-1 text-sm text-muted">{answer.description}</p>}
          {answer.born && <p className="mt-1 text-sm text-muted">Born {answer.born}</p>}
        </div>
      </div>
      <dl className="grid gap-x-6 gap-y-3 border-t border-line px-5 py-4 text-sm sm:grid-cols-2">
        {rows
          .filter(([, values]) => values.length > 0)
          .map(([label, values]) => (
            <div key={label}>
              <dt className="text-xs font-semibold tracking-wider text-faint uppercase">{label}</dt>
              <dd className="mt-0.5 text-fg">{values.join(", ")}</dd>
            </div>
          ))}
      </dl>
    </div>
  );
}
