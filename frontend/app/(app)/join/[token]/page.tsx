import type { Metadata } from "next";
import { JoinInvite } from "@/components/multiplayer/join-invite";
import { Container } from "@/components/page-header";

export const metadata: Metadata = { title: "Join room", robots: { index: false } };

// Rendered in the browser after the session check (see app/(app)/layout.tsx); the server-side
// prerender is the skeleton, so instant-navigation validation does not apply here.
export const instant = false;

export default function JoinPage() {
  return (
    <Container>
      <JoinInvite />
    </Container>
  );
}
