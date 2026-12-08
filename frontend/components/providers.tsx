"use client";

import { MutationCache, QueryCache, QueryClient, QueryClientProvider, useQueryClient } from "@tanstack/react-query";
import * as React from "react";
import { ApiError } from "@/lib/api";
import { keys, useMe } from "@/lib/queries";
import { realtime, useRealtime } from "@/lib/realtime";
import type { GameState } from "@/lib/types";

function makeClient(): QueryClient {
  // A 401 anywhere means the session ended (expired, revoked, or an unused guest was cleaned
  // up): re-check it at once, so the app shows the signed-out state or starts a new guest.
  const onError = (error: unknown) => {
    if (error instanceof ApiError && error.status === 401) void client.invalidateQueries({ queryKey: keys.me });
  };
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({ onError }),
    mutationCache: new MutationCache({ onError }),
    defaultOptions: {
      queries: {
        staleTime: 10_000,
        refetchOnWindowFocus: true,
        retry: (count, error) => {
          if (error instanceof ApiError && error.status >= 400 && error.status < 500) return false;
          return count < 2;
        },
      },
      mutations: { retry: false },
    },
  });
  return client;
}

/**
 * Keeps one WebSocket open while there is a player (guest or account) and mirrors pushed snapshots into the query
 * cache, so components only ever read from TanStack Query.
 */
function RealtimeBridge() {
  const queryClient = useQueryClient();
  const { data: me } = useMe();
  const userId = me?.id ?? null;

  // Keyed on the player, so the socket reconnects (with a fresh ticket) if the player changes.
  React.useEffect(() => {
    if (!userId) return;
    realtime.start();
    return () => realtime.stop();
  }, [userId]);

  React.useEffect(() => {
    return useRealtime.subscribe((state, previous) => {
      if (state.room && state.room !== previous.room) {
        queryClient.setQueryData(keys.room(state.room.id), state.room);
        queryClient.setQueryData(keys.currentRoom, state.room);
      }
      if (state.roomRemoved && state.roomRemoved !== previous.roomRemoved) {
        queryClient.setQueryData(keys.currentRoom, null);
        void queryClient.invalidateQueries({ queryKey: keys.room(state.roomRemoved.room_id) });
      }
      if (state.games !== previous.games) {
        for (const game of Object.values(state.games)) {
          if (previous.games[game.id] === game) continue;
          queryClient.setQueryData<GameState | null>(keys.game(game.id), (current) =>
            current && current.version > game.version ? current : game,
          );
          if (game.status === "completed" || game.status === "abandoned") {
            void queryClient.invalidateQueries({ queryKey: keys.statistics });
            void queryClient.invalidateQueries({ queryKey: keys.achievements });
          }
        }
      }
      if (state.status === "open" && previous.status !== "open") {
        // Reconnected: anything may have changed while we were away.
        void queryClient.invalidateQueries({ queryKey: ["room"] });
        void queryClient.invalidateQueries({ queryKey: ["game"] });
      }
    });
  }, [queryClient]);

  return null;
}

export function Providers({ children }: { children: React.ReactNode }) {
  const [client] = React.useState(makeClient);
  return (
    <QueryClientProvider client={client}>
      {children}
      <RealtimeBridge />
    </QueryClientProvider>
  );
}
