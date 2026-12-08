"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { DoorOpen, Plus, Shuffle, Users, X } from "lucide-react";
import { useRouter } from "next/navigation";
import * as React from "react";
import { toast } from "sonner";
import { ActiveBanner } from "@/components/app/active-banner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { errorMessage, post } from "@/lib/api";
import { useNow } from "@/lib/hooks";
import { keys, useCurrentGame, useCurrentRoom, useMatchmakingStatus } from "@/lib/queries";
import { useRealtime } from "@/lib/realtime";
import type { MatchmakingStatus, Room } from "@/lib/types";
import { cn, formatDuration } from "@/lib/utils";

const CODE_CHARS = /[^ABCDEFGHJKLMNPQRSTUVWXYZ2345679]/g;

export function PlayHub() {
  const { data: room } = useCurrentRoom();
  const { data: game } = useCurrentGame();
  const busy = Boolean(room) || Boolean(game && (game.status === "selecting" || game.status === "playing"));
  return (
    <div className="space-y-6">
      <ActiveBanner />
      <div className="grid gap-6 lg:grid-cols-[1.2fr_1fr]">
        <QuickMatch disabled={busy} />
        <div id="rooms" className="space-y-6">
          <CreateRoom disabled={busy} />
          <JoinRoom disabled={busy} />
        </div>
      </div>
    </div>
  );
}

function QuickMatch({ disabled }: { disabled: boolean }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { data: status } = useMatchmakingStatus();
  const matched = useRealtime((s) => s.matched);
  const expired = useRealtime((s) => s.matchmakingExpired);
  const clearMatched = useRealtime((s) => s.clearMatched);
  const waiting = status?.status === "waiting";

  // Poll while queued in case a push is missed.
  React.useEffect(() => {
    if (!waiting) return;
    const id = setInterval(() => void queryClient.invalidateQueries({ queryKey: keys.matchmaking }), 3000);
    return () => clearInterval(id);
  }, [waiting, queryClient]);

  React.useEffect(() => {
    const sessionId = matched?.session_id ?? (status?.status === "matched" ? status.session_id : null);
    if (sessionId) {
      clearMatched();
      toast.success("Match found!");
      router.push(`/game/${sessionId}`);
    }
  }, [matched, status, router, clearMatched]);

  React.useEffect(() => {
    if (expired) {
      clearMatched();
      toast("Your place in the queue expired. Try again when you're ready.");
      void queryClient.invalidateQueries({ queryKey: keys.matchmaking });
    }
  }, [expired, clearMatched, queryClient]);

  const join = useMutation({
    mutationFn: () => post<MatchmakingStatus>("/matchmaking/join"),
    onSuccess: (next) => queryClient.setQueryData(keys.matchmaking, next),
    onError: (err) => toast.error(errorMessage(err)),
  });
  const cancel = useMutation({
    mutationFn: () => post<MatchmakingStatus>("/matchmaking/cancel"),
    onSuccess: (next) => queryClient.setQueryData(keys.matchmaking, next),
    onError: (err) => toast.error(errorMessage(err)),
  });

  return (
    <section className="relative overflow-hidden rounded-2xl border border-line bg-surface p-6 sm:p-8">
      <div className="absolute -top-24 -right-24 size-72 rounded-full bg-info/10 blur-3xl" aria-hidden />
      <div className="relative">
        <span className="flex size-12 items-center justify-center rounded-xl bg-info/10 text-info">
          <Shuffle className="size-6" />
        </span>
        <h2 className="mt-5 font-display text-3xl font-extrabold uppercase">Quick match</h2>
        <p className="mt-2 max-w-md text-muted">
          We&apos;ll put you in a game with up to four other players. A full lobby starts right away; otherwise a
          smaller game starts after a short wait.
        </p>
        {waiting ? (
          <Waiting status={status} onCancel={() => cancel.mutate()} cancelling={cancel.isPending} />
        ) : (
          <Button size="lg" className="mt-6" onClick={() => join.mutate()} loading={join.isPending} disabled={disabled}>
            <Shuffle /> Find a match
          </Button>
        )}
        {disabled && !waiting && (
          <p className="mt-3 text-sm text-faint">Leave your current room or game before joining the queue.</p>
        )}
      </div>
    </section>
  );
}

function Waiting({ status, onCancel, cancelling }: { status?: MatchmakingStatus; onCancel: () => void; cancelling: boolean }) {
  const now = useNow(1000);
  const since = status?.waiting_since ? new Date(status.waiting_since).getTime() : now;
  return (
    <div className="mt-6 flex flex-col gap-4 rounded-xl border border-info/30 bg-info/5 p-4 sm:flex-row sm:items-center sm:justify-between">
      <div className="flex items-center gap-4">
        <span className="relative flex size-10 items-center justify-center">
          <span className="absolute inset-0 animate-ping rounded-full bg-info/30" />
          <span className="size-3 rounded-full bg-info" />
        </span>
        <div>
          <div className="font-semibold">Searching for players…</div>
          <div className="text-sm text-muted tabular-nums">
            {formatDuration((now - since) / 1000)} · {status?.players_waiting ?? 1} in queue
          </div>
        </div>
      </div>
      <Button variant="outline" onClick={onCancel} loading={cancelling}>
        <X /> Cancel
      </Button>
    </div>
  );
}

function CreateRoom({ disabled }: { disabled: boolean }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [size, setSize] = React.useState(5);
  const create = useMutation({
    mutationFn: () => post<Room>("/rooms", { max_players: size }),
    onSuccess: (room) => {
      queryClient.setQueryData(keys.room(room.id), room);
      queryClient.setQueryData(keys.currentRoom, room);
      router.push(`/room/${room.id}`);
    },
    onError: (err) => toast.error(errorMessage(err)),
  });
  return (
    <section className="rounded-2xl border border-line bg-surface p-6">
      <div className="flex items-center gap-3">
        <span className="flex size-10 items-center justify-center rounded-xl bg-gold/10 text-gold">
          <Plus className="size-5" />
        </span>
        <div>
          <h2 className="font-display text-2xl font-bold uppercase">Create a room</h2>
          <p className="text-sm text-muted">Invite friends with a code or link.</p>
        </div>
      </div>
      <div className="mt-5">
        <Label>Players</Label>
        <div className="mt-2 flex gap-2" role="radiogroup" aria-label="Maximum players">
          {[2, 3, 4, 5].map((n) => (
            <button
              key={n}
              type="button"
              role="radio"
              aria-checked={size === n}
              onClick={() => setSize(n)}
              className={cn(
                "flex h-10 flex-1 items-center justify-center gap-1 rounded-xl text-sm font-semibold ring-1 ring-inset transition-colors",
                size === n ? "bg-gold/15 text-gold ring-gold/50" : "bg-surface-2 text-muted ring-line-strong hover:text-fg",
              )}
            >
              <Users className="size-3.5" /> {n}
            </button>
          ))}
        </div>
      </div>
      <Button variant="gold" className="mt-5 w-full" onClick={() => create.mutate()} loading={create.isPending} disabled={disabled}>
        Create room
      </Button>
    </section>
  );
}

function JoinRoom({ disabled }: { disabled: boolean }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [code, setCode] = React.useState("");
  const join = useMutation({
    mutationFn: () => post<Room>("/rooms/join", { code }),
    onSuccess: (room) => {
      queryClient.setQueryData(keys.room(room.id), room);
      queryClient.setQueryData(keys.currentRoom, room);
      router.push(`/room/${room.id}`);
    },
    onError: (err) => toast.error(errorMessage(err)),
  });
  return (
    <section className="rounded-2xl border border-line bg-surface p-6">
      <div className="flex items-center gap-3">
        <span className="flex size-10 items-center justify-center rounded-xl bg-pitch/10 text-pitch">
          <DoorOpen className="size-5" />
        </span>
        <div>
          <h2 className="font-display text-2xl font-bold uppercase">Join with a code</h2>
          <p className="text-sm text-muted">Got a code from a friend? Enter it here.</p>
        </div>
      </div>
      <form
        className="mt-5 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (code.length >= 4) join.mutate();
        }}
      >
        <Input
          aria-label="Room code"
          value={code}
          onChange={(e) => setCode(e.target.value.toUpperCase().replace(CODE_CHARS, "").slice(0, 6))}
          placeholder="K7MP2Q"
          className="h-11 text-center font-mono text-lg tracking-[0.4em] uppercase"
          autoComplete="off"
          disabled={disabled}
        />
        <Button type="submit" className="h-11" loading={join.isPending} disabled={disabled || code.length < 4}>
          Join
        </Button>
      </form>
    </section>
  );
}
