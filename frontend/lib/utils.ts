import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

export function displayName(user: { display_name?: string | null; username: string }): string {
  return user.display_name?.trim() || user.username;
}

export function formatNumber(value: number): string {
  return new Intl.NumberFormat("en").format(value);
}

export function formatPercent(value: number): string {
  return `${Math.round(value * 100)}%`;
}

export function formatDate(value: string): string {
  return new Intl.DateTimeFormat("en", { day: "numeric", month: "short", year: "numeric" }).format(
    new Date(value.length === 10 ? `${value}T00:00:00Z` : value),
  );
}

export function formatDuration(totalSeconds: number): string {
  const seconds = Math.max(0, Math.floor(totalSeconds));
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  if (h > 0) return `${h}h ${String(m).padStart(2, "0")}m`;
  return `${m}:${String(s).padStart(2, "0")}`;
}

export const DIFFICULTY_LABEL: Record<string, string> = { easy: "Easy", normal: "Normal", hard: "Hard" };

export const TEMPERATURE: Record<string, { label: string; className: string; bar: string }> = {
  correct: { label: "Correct!", className: "text-pitch", bar: "bg-pitch" },
  on_fire: { label: "On fire", className: "text-[#ff5d3d]", bar: "bg-[#ff5d3d]" },
  hot: { label: "Hot", className: "text-[#ff9142]", bar: "bg-[#ff9142]" },
  warm: { label: "Warm", className: "text-[#f6c344]", bar: "bg-[#f6c344]" },
  cool: { label: "Cool", className: "text-[#6fb3ff]", bar: "bg-[#6fb3ff]" },
  cold: { label: "Cold", className: "text-[#7d93c4]", bar: "bg-[#7d93c4]" },
};

/** Width (0-100) of a rank bar: rank 1 is full, the bottom of the pool is near-empty. */
export function rankBarWidth(rank: number | null, poolSize: number): number {
  if (!rank || poolSize <= 1) return 4;
  const position = 1 - Math.log(rank) / Math.log(Math.max(poolSize, 2));
  return Math.max(4, Math.min(100, Math.round(position * 100)));
}
