import type { Metadata } from "next";
import { GameScreen } from "@/components/game/game-screen";
import { Container } from "@/components/page-header";

export const metadata: Metadata = { title: "Game", robots: { index: false } };

// Rendered in the browser after the session check (see app/(app)/layout.tsx); the server-side
// prerender is the skeleton, so instant-navigation validation does not apply here.
export const instant = false;

export default function GamePage() {
  return (
    <Container>
      <GameScreen />
    </Container>
  );
}
