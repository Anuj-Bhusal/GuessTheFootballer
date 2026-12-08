import { ArrowDown, ArrowUp, Check, CircleHelp, Minus, Equal } from "lucide-react";
import type { AttributeFeedback, DailyGuess } from "@/lib/types";
import { TEMPERATURE, cn, formatNumber, rankBarWidth } from "@/lib/utils";

const STATUS_STYLE: Record<AttributeFeedback["status"], string> = {
  match: "bg-pitch/12 text-pitch ring-pitch/30",
  close: "bg-gold/12 text-gold ring-gold/30",
  miss: "bg-surface-3 text-muted ring-line-strong",
  unknown: "bg-transparent text-faint ring-line border-dashed",
};

const STATUS_ICON = { match: Check, close: Equal, miss: Minus, unknown: CircleHelp };

function DirectionIcon({ direction }: { direction?: AttributeFeedback["direction"] }) {
  if (direction === "earlier") return <ArrowDown className="size-3" aria-label="the answer played earlier" />;
  if (direction === "later") return <ArrowUp className="size-3" aria-label="the answer played later" />;
  return null;
}

export function AttributeChip({ attribute }: { attribute: AttributeFeedback }) {
  const Icon = STATUS_ICON[attribute.status];
  return (
    <span
      title={attribute.hint ?? undefined}
      className={cn(
        "inline-flex max-w-full items-center gap-1.5 rounded-lg px-2 py-1 text-xs font-semibold ring-1 ring-inset",
        STATUS_STYLE[attribute.status],
      )}
    >
      <Icon className="size-3 shrink-0" aria-hidden />
      <span className="shrink-0">{attribute.label}</span>
      <DirectionIcon direction={attribute.direction} />
      {attribute.hint && <span className="truncate font-normal opacity-90">· {attribute.hint}</span>}
    </span>
  );
}

export function GuessRow({ guess, poolSize, highlight }: { guess: DailyGuess; poolSize: number; highlight?: boolean }) {
  const temp = TEMPERATURE[guess.temperature] ?? TEMPERATURE.cold;
  return (
    <li
      className={cn(
        "rounded-xl border bg-surface-2/80 p-3.5 transition-colors",
        guess.is_correct ? "border-pitch/60 bg-pitch/10" : highlight ? "border-line-strong" : "border-line",
        highlight && "animate-rise",
      )}
    >
      <div className="flex items-center gap-3">
        <span className="w-8 shrink-0 text-xs text-faint tabular-nums">#{guess.guess_number}</span>
        <span className="min-w-0 flex-1 truncate font-semibold">{guess.name}</span>
        <span className={cn("shrink-0 font-display text-lg font-bold tracking-wide uppercase tabular-nums", temp.className)}>
          {guess.rank ? formatNumber(guess.rank) : "—"}
        </span>
      </div>
      <div className="mt-2 flex items-center gap-3">
        <div className="h-2 flex-1 overflow-hidden rounded-full bg-surface-3">
          <div
            className={cn("h-full rounded-full transition-[width] duration-700", temp.bar)}
            style={{ width: `${guess.is_correct ? 100 : rankBarWidth(guess.rank, poolSize)}%` }}
          />
        </div>
        <span className={cn("w-16 shrink-0 text-right text-xs font-semibold uppercase", temp.className)}>{temp.label}</span>
      </div>
      {guess.attributes.length > 0 && (
        <div className="mt-2.5 flex flex-wrap gap-1.5">
          {guess.attributes.map((attribute) => (
            <AttributeChip key={attribute.key} attribute={attribute} />
          ))}
        </div>
      )}
    </li>
  );
}
