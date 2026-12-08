import { beforeEach, describe, expect, it } from "vitest";
import { useRealtime } from "@/lib/realtime";
import type { GameState, Room } from "@/lib/types";

const game = (version: number) => ({ id: "g1", version, status: "playing" }) as unknown as GameState;
const room = { id: "r1", code: "K7MP2Q", members: [] } as unknown as Room;

describe("realtime store", () => {
  beforeEach(() => useRealtime.setState({ room: null, roomRemoved: null, games: {}, matched: null, matchmakingExpired: false }));

  it("ignores stale game snapshots", () => {
    const { handle } = useRealtime.getState();
    handle({ type: "game.state", data: game(5) });
    handle({ type: "game.state", data: game(3) });
    expect(useRealtime.getState().games.g1.version).toBe(5);
    handle({ type: "game.state", data: game(6) });
    expect(useRealtime.getState().games.g1.version).toBe(6);
  });

  it("clears the room only when removed from that room", () => {
    const { handle } = useRealtime.getState();
    handle({ type: "room.state", data: room });
    handle({ type: "room.left", data: { room_id: "other", reason: "kicked" } });
    expect(useRealtime.getState().room?.id).toBe("r1");
    handle({ type: "room.left", data: { room_id: "r1", reason: "kicked" } });
    expect(useRealtime.getState().room).toBeNull();
    expect(useRealtime.getState().roomRemoved).toEqual({ room_id: "r1", reason: "kicked" });
  });

  it("records matchmaking results", () => {
    const { handle } = useRealtime.getState();
    handle({ type: "matchmaking.matched", data: { room_id: "r9", session_id: "s9" } });
    expect(useRealtime.getState().matched?.session_id).toBe("s9");
    useRealtime.getState().clearMatched();
    expect(useRealtime.getState().matched).toBeNull();
  });
});
