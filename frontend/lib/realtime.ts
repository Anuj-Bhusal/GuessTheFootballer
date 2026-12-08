"use client";

// Realtime connection: one WebSocket per signed-in browser tab.
//
// The socket authenticates with a short-lived single-use ticket fetched over the API, and
// reconnects with backoff. Pushed `room.state` / `game.state` snapshots are stored in a
// Zustand store; stale snapshots (lower `version`) are ignored.

import { create } from "zustand";
import { post } from "./api";
import type { GameState, Room } from "./types";

export type ConnectionStatus = "idle" | "connecting" | "open" | "closed";

interface PushEvent {
  type: string;
  data: unknown;
  ts?: number;
}

interface RealtimeState {
  status: ConnectionStatus;
  room: Room | null;
  roomRemoved: { room_id: string; reason: string } | null;
  games: Record<string, GameState>;
  matched: { room_id: string; session_id: string } | null;
  matchmakingExpired: boolean;
  setStatus: (status: ConnectionStatus) => void;
  setRoom: (room: Room | null) => void;
  setGame: (game: GameState) => void;
  clearMatched: () => void;
  handle: (event: PushEvent) => void;
}

export const useRealtime = create<RealtimeState>((set, get) => ({
  status: "idle",
  room: null,
  roomRemoved: null,
  games: {},
  matched: null,
  matchmakingExpired: false,
  setStatus: (status) => set({ status }),
  setRoom: (room) => set({ room, roomRemoved: null }),
  setGame: (game) => {
    const current = get().games[game.id];
    if (current && current.version > game.version) return;
    set({ games: { ...get().games, [game.id]: game } });
  },
  clearMatched: () => set({ matched: null, matchmakingExpired: false }),
  handle: (event) => {
    switch (event.type) {
      case "room.state":
        set({ room: event.data as Room, roomRemoved: null });
        break;
      case "room.left": {
        const data = event.data as { room_id: string; reason: string };
        if (get().room?.id === data.room_id) set({ room: null, roomRemoved: data });
        break;
      }
      case "game.state":
        get().setGame(event.data as GameState);
        break;
      case "matchmaking.matched":
        set({ matched: event.data as { room_id: string; session_id: string } });
        break;
      case "matchmaking.expired":
        set({ matchmakingExpired: true });
        break;
      default:
        break;
    }
  },
}));

function socketUrl(ticket: string): string {
  const configured = process.env.NEXT_PUBLIC_WS_URL;
  if (configured) return `${configured}?ticket=${encodeURIComponent(ticket)}`;
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}/ws?ticket=${encodeURIComponent(ticket)}`;
}

type Pending = { resolve: (value: unknown) => void; reject: (reason: unknown) => void };

class RealtimeClient {
  private socket: WebSocket | null = null;
  private stopped = true;
  private attempts = 0;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private heartbeat: ReturnType<typeof setInterval> | null = null;
  private pending = new Map<string, Pending>();
  private counter = 0;

  start(): void {
    if (!this.stopped) return;
    this.stopped = false;
    void this.connect();
  }

  stop(): void {
    this.stopped = true;
    if (this.timer) clearTimeout(this.timer);
    if (this.heartbeat) clearInterval(this.heartbeat);
    this.socket?.close(1000);
    this.socket = null;
    useRealtime.getState().setStatus("closed");
  }

  private async connect(): Promise<void> {
    if (this.stopped) return;
    useRealtime.getState().setStatus("connecting");
    let ticket: string;
    try {
      ticket = (await post<{ ticket: string }>("/auth/ws-ticket")).ticket;
    } catch {
      this.scheduleReconnect();
      return;
    }
    const socket = new WebSocket(socketUrl(ticket));
    this.socket = socket;
    socket.onopen = () => {
      this.attempts = 0;
      useRealtime.getState().setStatus("open");
      if (this.heartbeat) clearInterval(this.heartbeat);
      this.heartbeat = setInterval(() => this.send("ping", {}).catch(() => undefined), 25_000);
    };
    socket.onmessage = (message) => {
      let event: PushEvent;
      try {
        event = JSON.parse(message.data as string) as PushEvent;
      } catch {
        return;
      }
      if (event.type === "ack") {
        const data = event.data as { id: string; ok: boolean; result?: unknown; error?: { message: string } };
        const waiter = this.pending.get(String(data.id));
        if (waiter) {
          this.pending.delete(String(data.id));
          if (data.ok) waiter.resolve(data.result);
          else waiter.reject(new Error(data.error?.message ?? "Action failed"));
        }
        return;
      }
      useRealtime.getState().handle(event);
    };
    socket.onclose = () => {
      if (this.heartbeat) clearInterval(this.heartbeat);
      for (const waiter of this.pending.values()) waiter.reject(new Error("Connection closed"));
      this.pending.clear();
      if (this.socket === socket) this.socket = null;
      useRealtime.getState().setStatus("closed");
      this.scheduleReconnect();
    };
  }

  private scheduleReconnect(): void {
    if (this.stopped) return;
    const delay = Math.min(30_000, 500 * 2 ** this.attempts) + Math.floor(Math.random() * 400);
    this.attempts += 1;
    this.timer = setTimeout(() => void this.connect(), delay);
  }

  send<T = unknown>(type: string, data: Record<string, unknown>): Promise<T> {
    const socket = this.socket;
    if (!socket || socket.readyState !== WebSocket.OPEN) return Promise.reject(new Error("Not connected"));
    const id = `${Date.now()}-${(this.counter += 1)}`;
    return new Promise<T>((resolve, reject) => {
      this.pending.set(id, { resolve: resolve as (v: unknown) => void, reject });
      socket.send(JSON.stringify({ type, id, data }));
      setTimeout(() => {
        if (this.pending.delete(id)) reject(new Error("Timed out"));
      }, 10_000);
    });
  }
}

export const realtime = new RealtimeClient();
