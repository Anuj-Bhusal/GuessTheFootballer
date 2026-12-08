"use client";

import { useParams, useSearchParams } from "next/navigation";
import { NotFoundState } from "@/components/app/states";
import { DailyBoard } from "@/components/daily/daily-board";
import type { Difficulty } from "@/lib/types";

const DIFFICULTIES: Difficulty[] = ["easy", "normal", "hard"];

export function DailyPlay() {
  const { difficulty } = useParams<{ difficulty: string }>();
  const date = useSearchParams().get("date") ?? undefined;
  if (!DIFFICULTIES.includes(difficulty as Difficulty)) {
    return <NotFoundState title="Unknown difficulty" body="Choose Easy, Normal or Hard." href="/daily" cta="Today's puzzles" />;
  }
  const validDate = date && /^\d{4}-\d{2}-\d{2}$/.test(date) ? date : undefined;
  return <DailyBoard key={`${difficulty}-${validDate ?? "today"}`} difficulty={difficulty as Difficulty} date={validDate} />;
}
