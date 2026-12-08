"use client";

// TanStack Query hooks for every server resource the UI reads.

import { useQuery } from "@tanstack/react-query";
import { ApiError, get } from "./api";
import type {
  Achievement,
  AuthProviders,
  Board,
  DailyHistoryItem,
  DailyOverview,
  DailyState,
  Difficulty,
  GameState,
  Leaderboard,
  MatchmakingStatus,
  Me,
  Period,
  PublicProfile,
  Room,
  Statistics,
  TemplateCatalogue,
} from "./types";

export const keys = {
  me: ["me"] as const,
  dailyOverview: ["daily", "overview"] as const,
  daily: (difficulty: Difficulty, date?: string) => ["daily", difficulty, date ?? "today"] as const,
  dailyHistory: ["daily", "history"] as const,
  statistics: ["me", "statistics"] as const,
  achievements: ["me", "achievements"] as const,
  profile: (username: string) => ["profile", username.toLowerCase()] as const,
  leaderboard: (board: Board, period: Period) => ["leaderboard", board, period] as const,
  currentRoom: ["room", "current"] as const,
  room: (id: string) => ["room", id] as const,
  game: (id: string) => ["game", id] as const,
  currentGame: ["game", "current"] as const,
  matchmaking: ["matchmaking"] as const,
  templates: ["templates"] as const,
  authProviders: ["auth", "providers"] as const,
};

/** The signed-in user, or `null` when signed out (a 401 is not an error here). */
export function useMe() {
  return useQuery({
    queryKey: keys.me,
    // `/auth/session` answers anonymous visitors with 200 instead of 401, so signed-out page
    // views don't log a failed request in the browser console.
    queryFn: async ({ signal }) => {
      const session = await get<{ authenticated: boolean; user: Me | null }>("/auth/session", undefined, signal);
      return session.authenticated ? session.user : null;
    },
    staleTime: 60_000,
  });
}

/** Which sign-in methods the backend offers (the Google button only shows when it works). */
export const useAuthProviders = () =>
  useQuery({
    queryKey: keys.authProviders,
    queryFn: ({ signal }) => get<AuthProviders>("/auth/providers", undefined, signal),
    staleTime: Infinity,
  });

/** Returns `null` for a 404 instead of throwing (e.g. "you are not in a room"). */
async function orNull<T>(promise: Promise<T>): Promise<T | null> {
  try {
    return await promise;
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
}

export const useDailyOverview = () =>
  useQuery({ queryKey: keys.dailyOverview, queryFn: ({ signal }) => get<DailyOverview>("/daily", undefined, signal) });

export const useDailyState = (difficulty: Difficulty, date?: string) =>
  useQuery({
    queryKey: keys.daily(difficulty, date),
    queryFn: ({ signal }) => get<DailyState>(`/daily/${difficulty}`, { date }, signal),
  });

export const useDailyHistory = () =>
  useQuery({
    queryKey: keys.dailyHistory,
    queryFn: ({ signal }) => get<DailyHistoryItem[]>("/daily/history", { limit: 30 }, signal),
  });

export const useStatistics = () =>
  useQuery({ queryKey: keys.statistics, queryFn: ({ signal }) => get<Statistics>("/users/me/statistics", undefined, signal) });

export const useAchievements = () =>
  useQuery({
    queryKey: keys.achievements,
    queryFn: ({ signal }) => get<Achievement[]>("/users/me/achievements", undefined, signal),
  });

export const usePublicProfile = (username: string) =>
  useQuery({
    queryKey: keys.profile(username),
    queryFn: ({ signal }) => orNull(get<PublicProfile>(`/users/${encodeURIComponent(username)}`, undefined, signal)),
  });

export const useLeaderboard = (board: Board, period: Period) =>
  useQuery({
    queryKey: keys.leaderboard(board, period),
    queryFn: ({ signal }) => get<Leaderboard>(`/leaderboards/${board}`, { period, limit: 50 }, signal),
  });

export const useCurrentRoom = () =>
  useQuery({ queryKey: keys.currentRoom, queryFn: ({ signal }) => orNull(get<Room>("/rooms/current", undefined, signal)) });

export const useRoom = (id: string) =>
  useQuery({ queryKey: keys.room(id), queryFn: ({ signal }) => orNull(get<Room>(`/rooms/${id}`, undefined, signal)) });

export const useCurrentGame = () =>
  useQuery({
    queryKey: keys.currentGame,
    queryFn: ({ signal }) => orNull(get<GameState>("/games/current", undefined, signal)),
  });

export const useGame = (id: string) =>
  useQuery({
    queryKey: keys.game(id),
    queryFn: ({ signal }) => orNull(get<GameState>(`/games/${id}`, undefined, signal)),
    // Pushes keep this fresh; the interval is a safety net for missed events.
    refetchInterval: 15_000,
  });

export const useMatchmakingStatus = (enabled = true) =>
  useQuery({
    queryKey: keys.matchmaking,
    queryFn: ({ signal }) => get<MatchmakingStatus>("/matchmaking/status", undefined, signal),
    enabled,
  });

export const useTemplates = () =>
  useQuery({
    queryKey: keys.templates,
    queryFn: ({ signal }) => get<TemplateCatalogue>("/games/question-templates", undefined, signal),
    staleTime: Infinity,
  });
