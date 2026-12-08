"use client";

import { Timer } from "lucide-react";
import { useSecondsLeft } from "@/lib/hooks";
import { cn } from "@/lib/utils";

export function PhaseTimer({ deadline, className }: { deadline: string | null; className?: string }) {
  const seconds = useSecondsLeft(deadline);
  if (seconds === null) return null;
  const urgent = seconds <= 10;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-sm font-semibold tabular-nums ring-1 ring-inset",
        urgent ? "bg-danger/15 text-danger ring-danger/40" : "bg-surface-3 text-fg ring-line-strong",
        className,
      )}
      aria-live={urgent ? "polite" : "off"}
    >
      <Timer className="size-3.5" />
      {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, "0")}
    </span>
  );
}
