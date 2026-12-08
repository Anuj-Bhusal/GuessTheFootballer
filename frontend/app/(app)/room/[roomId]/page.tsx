import type { Metadata } from "next";
import { RoomLobby } from "@/components/multiplayer/room-lobby";
import { Container } from "@/components/page-header";

export const metadata: Metadata = { title: "Room lobby" };

// Rendered in the browser after the session check (see app/(app)/layout.tsx); the server-side
// prerender is the skeleton, so instant-navigation validation does not apply here.
export const instant = false;

export default function RoomPage() {
  return (
    <Container className="max-w-4xl">
      <RoomLobby />
    </Container>
  );
}
