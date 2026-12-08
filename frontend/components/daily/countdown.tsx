"use client";

import { useSecondsLeft } from "@/lib/hooks";

export function ResetCountdown({ at, className }: { at: string; className?: string }) {
  const seconds = useSecondsLeft(at) ?? 0;
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  return (
    <time dateTime={at} className={className}>
      {String(h).padStart(2, "0")}:{String(m).padStart(2, "0")}:{String(s).padStart(2, "0")}
    </time>
  );
}
