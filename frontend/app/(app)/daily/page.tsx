import type { Metadata } from "next";
import { DailyHistoryList, DailyOverviewPanel } from "@/components/daily/daily-overview";
import { Container, PageHeader } from "@/components/page-header";

export const metadata: Metadata = { title: "Daily challenge" };

// Rendered in the browser after the session check (see app/(app)/layout.tsx); the server-side
// prerender is the skeleton, so instant-navigation validation does not apply here.
export const instant = false;

export default function DailyPage() {
  return (
    <Container>
      <PageHeader
        eyebrow="Daily challenge"
        title="Today's footballers"
        description="Three hidden footballers, one per difficulty. Every guess is ranked by how similar it is to the answer."
      />
      <div className="mt-8">
        <DailyOverviewPanel />
      </div>
      <h2 className="mt-14 mb-4 font-display text-2xl font-bold uppercase">Recent results</h2>
      <DailyHistoryList />
    </Container>
  );
}
