import type { Metadata } from "next";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { getDictionary } from "@/lib/i18n/dictionary";
import { NOINDEX } from "@/lib/seo";

export const metadata: Metadata = { title: "Page not found", robots: NOINDEX };

export default function NotFound() {
  const { pages } = getDictionary();
  const suggestions = [pages.daily, pages.howToPlay, pages.multiplayer];
  return (
    <main className="pitch-lines flex flex-1 flex-col items-center justify-center gap-4 px-4 py-24 text-center">
      <p aria-hidden className="font-display text-8xl font-extrabold text-pitch">
        404
      </p>
      <h1 className="font-display text-3xl font-extrabold uppercase">Off the pitch</h1>
      <p className="max-w-md text-muted">That page doesn&apos;t exist. Maybe it was offside.</p>
      <Button asChild>
        <Link href="/">Back to kick-off</Link>
      </Button>
      <nav aria-label="Popular pages" className="mt-4 flex flex-wrap justify-center gap-x-5 gap-y-2 text-sm">
        {suggestions.map((page) => (
          <Link key={page.path} href={page.path} className="text-muted hover:text-fg">
            {page.label}
          </Link>
        ))}
      </nav>
    </main>
  );
}
