import { Bot, Check, Clock, Database, HelpCircle, Target, User, X } from "lucide-react";
import * as React from "react";
import { Avatar } from "@/components/avatar";
import type { AnswerValue, LogEntry, PublicUser } from "@/lib/types";
import { cn, displayName } from "@/lib/utils";

const ANSWER_STYLE: Record<AnswerValue, string> = {
  yes: "bg-pitch/15 text-pitch ring-pitch/40",
  no: "bg-danger/15 text-danger ring-danger/40",
  unknown: "bg-surface-3 text-muted ring-line-strong",
};

const SOURCE: Record<string, { label: string; icon: React.ComponentType<{ className?: string }> }> = {
  database: { label: "from the data", icon: Database },
  selector: { label: "answered by the picker", icon: User },
  timeout: { label: "no answer in time", icon: Clock },
  system: { label: "automatic", icon: Bot },
};

export function AnswerBadge({ value }: { value: AnswerValue }) {
  return (
    <span className={cn("rounded-md px-2 py-0.5 text-xs font-bold tracking-wider uppercase ring-1 ring-inset", ANSWER_STYLE[value])}>
      {value === "unknown" ? <HelpCircle className="inline size-3.5" /> : null} {value}
    </span>
  );
}

export function GameLog({ entries, users, meId }: { entries: LogEntry[]; users: Map<string, PublicUser>; meId: string }) {
  const [filter, setFilter] = React.useState<"mine" | "all">("mine");
  const visible = (filter === "mine" ? entries.filter((e) => e.user_id === meId) : entries).slice().reverse();
  return (
    <div>
      <div className="mb-3 flex items-center justify-between">
        <h3 className="font-display text-lg font-bold uppercase">Questions &amp; guesses</h3>
        <div className="flex gap-1 rounded-lg bg-surface-2 p-0.5 ring-1 ring-line">
          {(["mine", "all"] as const).map((f) => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              className={cn("rounded-md px-2.5 py-1 text-xs font-semibold", filter === f ? "bg-surface-3 text-fg" : "text-muted")}
            >
              {f === "mine" ? "Mine" : "Everyone"}
            </button>
          ))}
        </div>
      </div>
      {visible.length === 0 ? (
        <p className="rounded-xl border border-dashed border-line-strong p-6 text-center text-sm text-muted">
          {filter === "mine" ? "You haven't asked anything yet." : "No questions yet."}
        </p>
      ) : (
        <ol className="space-y-2">
          {visible.map((entry) => (
            <LogItem key={entry.id} entry={entry} asker={users.get(entry.user_id)} mine={entry.user_id === meId} />
          ))}
        </ol>
      )}
    </div>
  );
}

function LogItem({ entry, asker, mine }: { entry: LogEntry; asker?: PublicUser; mine: boolean }) {
  const name = asker ? (mine ? "You" : displayName(asker)) : "Someone";
  if (entry.kind === "guess") {
    return (
      <li className={cn("flex items-center gap-3 rounded-xl border px-3.5 py-2.5", entry.is_correct ? "border-pitch/40 bg-pitch/8" : "border-line bg-surface-2/60")}>
        <Target className={cn("size-4 shrink-0", entry.is_correct ? "text-pitch" : "text-muted")} />
        <div className="min-w-0 flex-1 text-sm">
          <span className="font-semibold">{name}</span> guessed{" "}
          <span className="font-semibold">{entry.guessed_name ?? "a footballer"}</span>
        </div>
        {entry.is_correct ? <Check className="size-4 text-pitch" /> : <X className="size-4 text-danger" />}
      </li>
    );
  }
  const source = entry.answer_source ? SOURCE[entry.answer_source] : undefined;
  const SourceIcon = source?.icon;
  return (
    <li className="rounded-xl border border-line bg-surface-2/60 px-3.5 py-2.5">
      <div className="flex items-start gap-3">
        {asker && <Avatar preset={asker.avatar_preset} color={asker.avatar_color} size="sm" />}
        <div className="min-w-0 flex-1">
          <div className="text-xs text-faint">
            {name} · turn {entry.turn_number}
            {entry.question_kind === "free_text" && " · own words"}
          </div>
          <p className="text-sm font-medium">{entry.text}</p>
          {source && SourceIcon && (
            <div className="mt-1 flex items-center gap-1 text-xs text-faint">
              <SourceIcon className="size-3" /> {source.label}
            </div>
          )}
        </div>
        {entry.status === "pending" || !entry.answer ? (
          <span className="flex items-center gap-1 text-xs text-gold">
            <Clock className="size-3.5" /> waiting
          </span>
        ) : (
          <AnswerBadge value={entry.answer} />
        )}
      </div>
    </li>
  );
}
