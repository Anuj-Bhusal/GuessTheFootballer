"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useParams, useRouter } from "next/navigation";
import * as React from "react";
import { NotFoundState } from "@/components/app/states";
import { ApiError, errorMessage, post } from "@/lib/api";
import { keys } from "@/lib/queries";
import type { Room } from "@/lib/types";

/** Opening an invite link joins the room and moves to the lobby. */
export function JoinInvite() {
  const { token } = useParams<{ token: string }>();
  const router = useRouter();
  const queryClient = useQueryClient();
  const [error, setError] = React.useState<string | null>(null);
  const [existingRoom, setExistingRoom] = React.useState<string | null>(null);
  const started = React.useRef(false);

  React.useEffect(() => {
    if (started.current) return;
    started.current = true;
    post<Room>("/rooms/join", { invite_token: token })
      .then((room) => {
        queryClient.setQueryData(keys.room(room.id), room);
        queryClient.setQueryData(keys.currentRoom, room);
        router.replace(`/room/${room.id}`);
      })
      .catch((err: unknown) => {
        if (err instanceof ApiError && err.code === "already_in_room") {
          const roomId = (err.details as { room_id?: string } | undefined)?.room_id;
          if (roomId) setExistingRoom(roomId);
        }
        setError(errorMessage(err));
      });
  }, [token, router, queryClient]);

  if (error) {
    return existingRoom ? (
      <NotFoundState title="You're already in a room" body={error} href={`/room/${existingRoom}`} cta="Open your room" />
    ) : (
      <NotFoundState title="Couldn't join" body={error} href="/play" cta="Back to multiplayer" />
    );
  }
  return (
    <div className="my-24 flex flex-col items-center gap-4 text-muted">
      <span className="size-8 animate-spin rounded-full border-2 border-pitch border-r-transparent" />
      Joining the room…
    </div>
  );
}
