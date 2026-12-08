import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { DailyPlay } from "@/components/daily/daily-play";
import { Container } from "@/components/page-header";

const DIFFICULTIES = ["easy", "normal", "hard"];

export const metadata: Metadata = { title: "Daily challenge" };

// Rendered in the browser after the session check (see app/(app)/layout.tsx); the server-side
// prerender is the skeleton, so instant-navigation validation does not apply here.
export const instant = false;

export function generateStaticParams() {
  return DIFFICULTIES.map((difficulty) => ({ difficulty }));
}

export default async function DailyDifficultyPage({ params }: PageProps<"/daily/[difficulty]">) {
  // Only three difficulties exist: anything else is a real 404 (checked before streaming starts).
  const { difficulty } = await params;
  if (!DIFFICULTIES.includes(difficulty)) notFound();
  return (
    <Container>
      <DailyPlay />
    </Container>
  );
}
