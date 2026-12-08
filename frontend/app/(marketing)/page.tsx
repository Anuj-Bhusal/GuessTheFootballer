import { ArrowRight, CalendarDays, EyeOff, HelpCircle, ShieldCheck, Shuffle, Swords, Users } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { JsonLd } from "@/components/marketing/json-ld";
import { RichText } from "@/components/marketing/rich-text";
import { Button } from "@/components/ui/button";
import type { Block } from "@/content/types";
import { getPage } from "@/lib/i18n/dictionary";
import { pageMetadata } from "@/lib/seo";
import { organizationSchema, videoGameSchema, webPageSchema, websiteSchema } from "@/lib/structured-data";

const page = getPage("home");

export const metadata: Metadata = pageMetadata(page);

// Illustrative only: describes kinds of guesses, never real game data.
const EXAMPLE_GUESSES = [
  { label: "A Dutch centre-back from the 1990s", rank: 642, temp: "Cold", width: 12, color: "#7d93c4" },
  { label: "A Brazilian winger, still playing", rank: 211, temp: "Cool", width: 34, color: "#6fb3ff" },
  { label: "An Argentine forward in La Liga", rank: 38, temp: "Hot", width: 68, color: "#ff9142" },
  { label: "A Spain-based attacking midfielder", rank: 6, temp: "On fire", width: 90, color: "#ff5d3d" },
];

const CHIPS = [
  { label: "Position", state: "close", hint: "Same area of the pitch" },
  { label: "Nationality", state: "miss", hint: "Different nationality" },
  { label: "Leagues", state: "match", hint: "Shares a league" },
  { label: "Era", state: "close", hint: "Played a bit later" },
] as const;

const chipStyle = {
  match: "bg-pitch/15 text-pitch ring-pitch/30",
  close: "bg-gold/15 text-gold ring-gold/30",
  miss: "bg-surface-3 text-muted ring-line-strong",
};

const MODE_ICONS = [<CalendarDays key="d" />, <Shuffle key="s" />, <Users key="u" />];
const FAIR_ICONS = [<EyeOff key="e" />, <HelpCircle key="h" />, <ShieldCheck key="s" />];

function itemsOf(id: string): { title: string; text: string }[] {
  const block = page.sections.find((s) => s.id === id)?.blocks[0] as Extract<Block, { items: unknown }> | undefined;
  return (block?.items ?? []) as { title: string; text: string }[];
}

function headingOf(id: string): string {
  return page.sections.find((s) => s.id === id)?.heading ?? "";
}

export default function LandingPage() {
  return (
    <main className="pitch-lines">
      <JsonLd data={[websiteSchema(), organizationSchema(), webPageSchema(page), videoGameSchema(page)]} />
      <section className="mx-auto grid max-w-6xl items-center gap-12 px-4 pt-14 pb-20 sm:px-6 lg:grid-cols-[1.1fr_1fr] lg:pt-24">
        <div>
          <p className="inline-flex items-center gap-2 rounded-full bg-pitch/10 px-3 py-1 text-xs font-semibold tracking-wider text-pitch uppercase ring-1 ring-pitch/25">
            <span aria-hidden className="size-1.5 rounded-full bg-pitch" /> {page.eyebrow}
          </p>
          <h1 className="mt-5 font-display text-5xl leading-[0.95] font-extrabold tracking-tight uppercase text-balance sm:text-7xl">
            {page.h1}
          </h1>
          <p className="mt-5 max-w-xl text-lg text-muted">{page.intro}</p>
          <div className="mt-8 flex flex-wrap gap-3">
            {page.ctas?.map((cta, i) => (
              <Button key={cta.href} asChild size="lg" variant={cta.variant ?? "primary"}>
                <Link href={cta.href}>
                  {i === 0 ? <CalendarDays aria-hidden /> : <Swords aria-hidden />} {cta.label}
                </Link>
              </Button>
            ))}
          </div>
          <p className="mt-4 text-sm text-muted">
            Free to play. New here? Read <Link href="/how-to-play" className="text-pitch underline-offset-4 hover:underline">how to play</Link>.
          </p>
        </div>

        <figure className="relative" aria-label="Example of the feedback shown after each guess">
          <div className="absolute -inset-6 rounded-[2rem] bg-pitch/10 blur-3xl" aria-hidden />
          <div className="relative rounded-2xl border border-line-strong bg-surface/90 p-5 shadow-2xl">
            <div className="flex items-center justify-between">
              <span className="font-display text-sm font-bold tracking-widest text-muted uppercase">Example round</span>
              <span className="rounded-full bg-surface-3 px-2.5 py-0.5 text-xs text-muted">Normal</span>
            </div>
            <ul className="mt-4 space-y-2.5">
              {EXAMPLE_GUESSES.map((g) => (
                <li key={g.label} className="rounded-xl bg-surface-2 p-3 ring-1 ring-line">
                  <div className="flex items-center justify-between gap-3 text-sm">
                    <span className="truncate font-medium">{g.label}</span>
                    <span className="shrink-0 font-display font-bold tracking-wide uppercase" style={{ color: g.color }}>
                      #{g.rank} · {g.temp}
                    </span>
                  </div>
                  <div className="mt-2 h-1.5 rounded-full bg-surface-3" aria-hidden>
                    <div className="h-full rounded-full" style={{ width: `${g.width}%`, backgroundColor: g.color }} />
                  </div>
                </li>
              ))}
            </ul>
            <div className="mt-4 flex flex-wrap gap-2">
              {CHIPS.map((c) => (
                <span key={c.label} className={`rounded-lg px-2.5 py-1 text-xs font-semibold ring-1 ring-inset ${chipStyle[c.state]}`}>
                  {c.label}: <span className="font-normal">{c.hint}</span>
                </span>
              ))}
            </div>
          </div>
        </figure>
      </section>

      <section aria-labelledby="modes-heading" className="border-y border-line/70 bg-surface/50">
        <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6">
          <h2 id="modes-heading" className="font-display text-4xl font-extrabold tracking-tight uppercase">
            {headingOf("modes")}
          </h2>
          <div className="mt-8 grid gap-5 md:grid-cols-3">
            {itemsOf("modes").map((item, i) => (
              <article key={item.title} className="flex flex-col rounded-2xl border border-line bg-surface p-6">
                <span aria-hidden className="flex size-11 items-center justify-center rounded-xl bg-pitch/10 text-pitch ring-1 ring-pitch/25 [&_svg]:size-5">
                  {MODE_ICONS[i]}
                </span>
                <h3 className="mt-4 font-display text-2xl font-bold uppercase">{item.title}</h3>
                <p className="mt-2 flex-1 text-sm text-muted">
                  <RichText text={item.text} />
                </p>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section aria-labelledby="multiplayer-heading" className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
        <h2 id="multiplayer-heading" className="font-display text-4xl font-extrabold tracking-tight uppercase">
          {headingOf("multiplayer")}
        </h2>
        <ol className="mt-8 grid gap-4 md:grid-cols-4">
          {itemsOf("multiplayer").map((step, index) => (
            <li key={step.title} className="rounded-2xl border border-line bg-surface p-5">
              <span aria-hidden className="font-display text-5xl font-extrabold text-pitch">
                {index + 1}
              </span>
              <h3 className="mt-1 font-display text-xl font-bold uppercase">{step.title}</h3>
              <p className="mt-2 text-sm text-muted">{step.text}</p>
            </li>
          ))}
        </ol>

        <h2 className="mt-16 font-display text-4xl font-extrabold tracking-tight uppercase">{headingOf("fair")}</h2>
        <div className="mt-8 grid gap-6 md:grid-cols-3">
          {itemsOf("fair").map((item, i) => (
            <div key={item.title} className="flex gap-4">
              <span aria-hidden className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-surface-3 text-gold [&_svg]:size-5">
                {FAIR_ICONS[i]}
              </span>
              <div>
                <h3 className="font-semibold">{item.title}</h3>
                <p className="mt-1 text-sm text-muted">{item.text}</p>
              </div>
            </div>
          ))}
        </div>

        <div className="mt-16 flex flex-col items-start gap-4 rounded-2xl border border-pitch/30 bg-pitch/5 p-8 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="font-display text-3xl font-extrabold uppercase">Ready for kick-off?</h2>
            <p className="mt-1 text-muted">Play straight away as a guest. Sign in when you want to save your streak.</p>
          </div>
          <Button asChild size="lg">
            <Link href="/daily">
              Play now <ArrowRight aria-hidden />
            </Link>
          </Button>
        </div>
      </section>
    </main>
  );
}
