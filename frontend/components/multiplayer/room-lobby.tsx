"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, Copy, Crown, Link2, LogOut, Play, UserMinus, Users } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import * as React from "react";
import { toast } from "sonner";
import { useSignedInUser } from "@/components/app/auth-gate";
import { ErrorState, NotFoundState, PageSkeleton } from "@/components/app/states";
import { Avatar } from "@/components/avatar";
import { PageHeader } from "@/components/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Tooltip } from "@/components/ui/tooltip";
import { errorMessage, patch, post } from "@/lib/api";
import { keys, useRoom } from "@/lib/queries";
import { useRealtime } from "@/lib/realtime";
import type { Room } from "@/lib/types";
import { cn, displayName } from "@/lib/utils";

function useCopy() {
  const [copied, setCopied] = React.useState<string | null>(null);
  const copy = React.useCallback(async (key: string, value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(key);
      setTimeout(() => setCopied((current) => (current === key ? null : current)), 1500);
    } catch {
      toast.error("Couldn't copy. Select the text and copy it manually.");
    }
  }, []);
  return { copied, copy };
}

export function RoomLobby() {
  const { roomId } = useParams<{ roomId: string }>();
  const me = useSignedInUser();
  const router = useRouter();
  const queryClient = useQueryClient();
  const { data: room, isPending, isError, error, refetch } = useRoom(roomId);
  const removed = useRealtime((s) => s.roomRemoved);
  const { copied, copy } = useCopy();

  const setRoom = (next: Room) => {
    queryClient.setQueryData(keys.room(next.id), next);
    queryClient.setQueryData(keys.currentRoom, next);
  };

  // A game started (by us or the owner): everyone moves to the game screen.
  React.useEffect(() => {
    if (room?.status === "in_game" && room.active_session_id) router.replace(`/game/${room.active_session_id}`);
  }, [room?.status, room?.active_session_id, router]);

  React.useEffect(() => {
    if (removed?.room_id !== roomId) return;
    const message = { kicked: "You were removed from the room.", expired: "The room expired after a period of inactivity." }[
      removed.reason
    ];
    if (message) toast(message);
    queryClient.setQueryData(keys.room(roomId), null);
    router.replace("/play");
  }, [removed, roomId, router, queryClient]);

  const ready = useMutation({
    mutationFn: (value: boolean) => post<Room>(`/rooms/${roomId}/ready`, { ready: value }),
    onSuccess: setRoom,
    onError: (err) => toast.error(errorMessage(err)),
  });
  const resize = useMutation({
    mutationFn: (value: number) => patch<Room>(`/rooms/${roomId}`, { max_players: value }),
    onSuccess: setRoom,
    onError: (err) => toast.error(errorMessage(err)),
  });
  const kick = useMutation({
    mutationFn: (userId: string) => post<Room>(`/rooms/${roomId}/kick`, { user_id: userId }),
    onSuccess: setRoom,
    onError: (err) => toast.error(errorMessage(err)),
  });
  const start = useMutation({
    mutationFn: () => post<Room>(`/rooms/${roomId}/start`),
    onSuccess: (next) => {
      setRoom(next);
      if (next.active_session_id) router.push(`/game/${next.active_session_id}`);
    },
    onError: (err) => toast.error(errorMessage(err)),
  });
  const leave = useMutation({
    mutationFn: () => post(`/rooms/${roomId}/leave`),
    onSuccess: () => {
      queryClient.setQueryData(keys.currentRoom, null);
      queryClient.removeQueries({ queryKey: keys.room(roomId) });
      router.push("/play");
    },
    onError: (err) => toast.error(errorMessage(err)),
  });

  if (isPending) return <PageSkeleton />;
  if (isError) return <ErrorState error={error} onRetry={() => void refetch()} />;
  if (room?.status === "expired") {
    return (
      <NotFoundState
        title="This room has expired"
        body="Rooms close automatically after a period without activity. Create a new room to play again."
        href="/play#rooms"
        cta="Create a new room"
      />
    );
  }
  if (room?.status === "closed") {
    return <NotFoundState title="This room is closed" body="The game in this room has finished and the room was closed." href="/play" cta="Back to multiplayer" />;
  }
  if (!room) {
    return (
      <NotFoundState
        title="Room not found"
        body="This room doesn't exist or you're no longer a member. Check the code or ask for a new invite link."
        href="/play"
        cta="Back to multiplayer"
      />
    );
  }

  const self = room.members.find((m) => m.user.id === me.id);
  const isOwner = room.owner_id === me.id;
  const inviteUrl = `${window.location.origin}/join/${room.invite_token}`;
  const seats = Array.from({ length: room.max_players }, (_, i) => room.members[i] ?? null);
  const readyCount = room.members.filter((m) => m.is_ready).length;

  return (
    <div className="space-y-8">
      <PageHeader
        eyebrow={room.kind === "private" ? "Private room" : "Match lobby"}
        title="Lobby"
        description={
          isOwner
            ? "Share the code or link. Start when everyone is ready."
            : "Mark yourself ready. The room owner starts the game."
        }
        actions={
          <Button variant="ghost" onClick={() => leave.mutate()} loading={leave.isPending}>
            <LogOut /> Leave room
          </Button>
        }
      />

      {room.kind === "private" && (
        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-2xl border border-line bg-surface p-5">
            <div className="text-xs font-semibold tracking-widest text-faint uppercase">Room code</div>
            <div className="mt-2 flex items-center justify-between gap-3">
              <span className="font-mono text-4xl font-bold tracking-[0.3em] text-gold">{room.code}</span>
              <Button variant="secondary" size="sm" onClick={() => void copy("code", room.code)}>
                {copied === "code" ? <Check /> : <Copy />} {copied === "code" ? "Copied" : "Copy"}
              </Button>
            </div>
          </div>
          <div className="rounded-2xl border border-line bg-surface p-5">
            <div className="text-xs font-semibold tracking-widest text-faint uppercase">Invite link</div>
            <div className="mt-2 flex items-center justify-between gap-3">
              <span className="truncate font-mono text-sm text-muted">{inviteUrl}</span>
              <Button variant="secondary" size="sm" onClick={() => void copy("link", inviteUrl)}>
                {copied === "link" ? <Check /> : <Link2 />} {copied === "link" ? "Copied" : "Copy link"}
              </Button>
            </div>
          </div>
        </div>
      )}

      <section className="rounded-2xl border border-line bg-surface">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line p-5">
          <div className="flex items-center gap-2 font-display text-xl font-bold uppercase">
            <Users className="size-5 text-muted" /> Players {room.members.length}/{room.max_players}
            <Badge tone={readyCount === room.members.length && room.members.length >= 2 ? "pitch" : "neutral"}>
              {readyCount} ready
            </Badge>
          </div>
          {isOwner && room.kind === "private" && (
            <div className="flex items-center gap-1" role="radiogroup" aria-label="Room size">
              <span className="mr-2 text-sm text-muted">Size</span>
              {[2, 3, 4, 5].map((n) => (
                <button
                  key={n}
                  role="radio"
                  aria-checked={room.max_players === n}
                  disabled={n < room.members.length || resize.isPending}
                  onClick={() => resize.mutate(n)}
                  className={cn(
                    "size-8 rounded-lg text-sm font-semibold ring-1 ring-inset disabled:opacity-30",
                    room.max_players === n ? "bg-gold/15 text-gold ring-gold/50" : "text-muted ring-line-strong hover:text-fg",
                  )}
                >
                  {n}
                </button>
              ))}
            </div>
          )}
        </div>
        <ul className="divide-y divide-line">
          {seats.map((member, index) =>
            member ? (
              <li key={member.user.id} className="flex items-center gap-3 px-5 py-3.5">
                <div className="relative">
                  <Avatar preset={member.user.avatar_preset} color={member.user.avatar_color} />
                  <span
                    className={cn("absolute -right-0.5 -bottom-0.5 size-3 rounded-full ring-2 ring-surface", member.online ? "bg-pitch" : "bg-faint")}
                    title={member.online ? "Online" : "Offline"}
                  />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="truncate font-semibold">{displayName(member.user)}</span>
                    {member.is_owner && (
                      <Tooltip content="Room owner">
                        <Crown className="size-4 text-gold" />
                      </Tooltip>
                    )}
                    {member.user.id === me.id && <span className="text-xs text-muted">(you)</span>}
                  </div>
                  <div className="text-xs text-faint">@{member.user.username}</div>
                </div>
                {member.is_ready ? <Badge tone="pitch">Ready</Badge> : <Badge>Not ready</Badge>}
                {isOwner && member.user.id !== me.id && room.kind === "private" && (
                  <Tooltip content="Remove from room">
                    <Button variant="ghost" size="icon" aria-label={`Remove ${member.user.username}`} onClick={() => kick.mutate(member.user.id)}>
                      <UserMinus />
                    </Button>
                  </Tooltip>
                )}
              </li>
            ) : (
              <li key={`empty-${index}`} className="flex items-center gap-3 px-5 py-3.5 text-faint">
                <span className="size-9 rounded-full border border-dashed border-line-strong" />
                <span className="text-sm">Waiting for a player…</span>
              </li>
            ),
          )}
        </ul>
        <div className="flex flex-col gap-3 border-t border-line p-5 sm:flex-row sm:items-center sm:justify-between">
          {self && (
            <Button variant={self.is_ready ? "secondary" : "primary"} onClick={() => ready.mutate(!self.is_ready)} loading={ready.isPending}>
              {self.is_ready ? "I'm not ready" : "I'm ready"}
            </Button>
          )}
          {isOwner ? (
            <div className="flex items-center gap-3">
              {!room.can_start && (
                <span className="text-sm text-faint">Needs at least 2 players, all ready.</span>
              )}
              <Button variant="gold" size="lg" disabled={!room.can_start} loading={start.isPending} onClick={() => start.mutate()}>
                <Play /> Start game
              </Button>
            </div>
          ) : (
            <span className="text-sm text-muted">Waiting for the owner to start…</span>
          )}
        </div>
      </section>

      {room.last_session_id && (
        <p className="text-sm text-muted">
          Previous game:{" "}
          <Link href={`/game/${room.last_session_id}`} className="font-semibold text-pitch hover:underline">
            view results
          </Link>
        </p>
      )}
    </div>
  );
}
