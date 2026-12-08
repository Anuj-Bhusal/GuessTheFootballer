"use client";

import { Radio } from "lucide-react";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { useCurrentGame, useCurrentRoom } from "@/lib/queries";

/** "You have a game in progress" banner shown on hub pages. */
export function ActiveBanner() {
  const { data: game } = useCurrentGame();
  const { data: room } = useCurrentRoom();
  const activeGame = game && (game.status === "selecting" || game.status === "playing") ? game : null;
  if (!activeGame && !room) return null;
  const href = activeGame ? `/game/${activeGame.id}` : `/room/${room!.id}`;
  return (
    <div className="flex flex-col gap-3 rounded-2xl border border-pitch/40 bg-pitch/8 p-4 sm:flex-row sm:items-center sm:justify-between">
      <div className="flex items-center gap-3">
        <span className="flex size-9 items-center justify-center rounded-full bg-pitch/20 text-pitch animate-pulse-ring">
          <Radio className="size-4" />
        </span>
        <div>
          <div className="font-semibold">{activeGame ? "You have a game in progress" : `You're in room ${room!.code}`}</div>
          <div className="text-sm text-muted">
            {activeGame
              ? activeGame.me.is_my_turn
                ? "It's your turn."
                : "Jump back in before your turn times out."
              : `${room!.members.length}/${room!.max_players} players in the lobby.`}
          </div>
        </div>
      </div>
      <Button asChild>
        <Link href={href}>{activeGame ? "Rejoin game" : "Open lobby"}</Link>
      </Button>
    </div>
  );
}
