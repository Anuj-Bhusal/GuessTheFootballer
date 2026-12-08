import type { Metadata } from "next";
import { PlayHub } from "@/components/multiplayer/play-hub";
import { Container, PageHeader } from "@/components/page-header";

export const metadata: Metadata = { title: "Multiplayer" };

// Rendered in the browser after the session check (see app/(app)/layout.tsx); the server-side
// prerender is the skeleton, so instant-navigation validation does not apply here.
export const instant = false;

export default function PlayPage() {
  return (
    <Container>
      <PageHeader
        eyebrow="Multiplayer"
        title="Play live"
        description="2–5 players. Everyone secretly picks a footballer for someone else, then you take turns asking questions to unmask your own."
      />
      <div className="mt-8">
        <PlayHub />
      </div>
    </Container>
  );
}
