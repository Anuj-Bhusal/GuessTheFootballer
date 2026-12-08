"use client";

import type { QueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { get } from "./api";
import { keys } from "./queries";
import type { Achievement } from "./types";

function humanize(code: string): string {
  return code.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

/** Toast newly unlocked achievements by their display names. */
export async function announceAchievements(queryClient: QueryClient, codes: string[]): Promise<void> {
  if (!codes.length) return;
  let catalogue: Achievement[] | undefined;
  try {
    catalogue = await queryClient.fetchQuery({
      queryKey: keys.achievements,
      queryFn: () => get<Achievement[]>("/users/me/achievements"),
      staleTime: 0,
    });
  } catch {
    catalogue = undefined;
  }
  for (const code of codes) {
    const achievement = catalogue?.find((a) => a.code === code);
    toast.success(`Achievement unlocked: ${achievement?.name ?? humanize(code)}`, {
      description: achievement?.description,
    });
  }
}
