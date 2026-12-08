import type { Metadata } from "next";
import { Container, PageHeader } from "@/components/page-header";
import { LeaderboardView } from "@/components/profile/leaderboard-view";

export const metadata: Metadata = { title: "Leaderboards" };

// Rendered in the browser after the session check (see app/(app)/layout.tsx); the server-side
// prerender is the skeleton, so instant-navigation validation does not apply here.
export const instant = false;

export default function LeaderboardPage() {
  return (
    <Container className="max-w-4xl">
      <PageHeader eyebrow="Leaderboards" title="Top of the table" description="Rankings refresh every few minutes." />
      <div className="mt-8">
        <LeaderboardView />
      </div>
    </Container>
  );
}
