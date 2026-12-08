import { ArrowRight, Info } from "lucide-react";
import Link from "next/link";
import { Breadcrumbs } from "@/components/marketing/breadcrumbs";
import { JsonLd } from "@/components/marketing/json-ld";
import { RichText, fillTokens } from "@/components/marketing/rich-text";
import { Button } from "@/components/ui/button";
import type { Block, PageContent } from "@/content/types";
import { getDictionary } from "@/lib/i18n/dictionary";
import { breadcrumbSchema, videoGameSchema, webPageSchema } from "@/lib/structured-data";

function formatUpdated(iso: string): string {
  return new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }).format(
    new Date(`${iso}T00:00:00Z`),
  );
}

export function BlockView({ block }: { block: Block }) {
  switch (block.type) {
    case "p":
      return (
        <p className="leading-relaxed text-muted">
          <RichText text={block.text} />
        </p>
      );
    case "note":
      return (
        <p className="flex gap-3 rounded-xl border border-info/30 bg-info/5 p-4 text-sm leading-relaxed text-muted">
          <Info className="mt-0.5 size-4 shrink-0 text-info" aria-hidden />
          <span>
            <RichText text={block.text} />
          </span>
        </p>
      );
    case "list":
      return (
        <ul className="list-disc space-y-2 pl-5 leading-relaxed text-muted marker:text-pitch">
          {block.items.map((item) => (
            <li key={item}>
              <RichText text={item} />
            </li>
          ))}
        </ul>
      );
    case "steps":
      return (
        <ol className="grid gap-3 sm:grid-cols-2">
          {block.items.map((item, index) => (
            <li key={item.title} className="flex gap-4 rounded-xl border border-line bg-surface p-4">
              <span
                aria-hidden
                className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-pitch/15 font-display font-bold text-pitch"
              >
                {index + 1}
              </span>
              <div>
                <h3 className="font-semibold">{item.title}</h3>
                <p className="mt-1 text-sm leading-relaxed text-muted">
                  <RichText text={item.text} />
                </p>
              </div>
            </li>
          ))}
        </ol>
      );
    case "cards":
      return (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {block.items.map((item) => (
            <div key={item.title} className="rounded-xl border border-line bg-surface p-5">
              <h3 className="font-display text-xl font-bold uppercase">{item.title}</h3>
              <p className="mt-1.5 text-sm leading-relaxed text-muted">
                <RichText text={item.text} />
              </p>
            </div>
          ))}
        </div>
      );
    case "table":
      return (
        <div className="overflow-x-auto rounded-xl border border-line">
          <table className="w-full text-left text-sm">
            <caption className="sr-only">{block.caption}</caption>
            <thead className="bg-surface-2 text-xs tracking-wider text-muted uppercase">
              <tr>
                {block.head.map((h) => (
                  <th key={h} scope="col" className="px-4 py-3 font-semibold">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {block.rows.map((row) => (
                <tr key={row.join("|")} className="border-t border-line">
                  {row.map((cell, i) =>
                    i === 0 ? (
                      <th key={i} scope="row" className="px-4 py-3 font-semibold text-fg">
                        {cell}
                      </th>
                    ) : (
                      <td key={i} className="px-4 py-3 text-muted">
                        <RichText text={cell} />
                      </td>
                    ),
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
  }
}

/** Generic public content page: hero, sections, FAQ, related links and structured data. */
export function ContentPage({ page, children }: { page: PageContent; children?: React.ReactNode }) {
  const { common, pages } = getDictionary();
  const related = (page.related ?? []).map((key) => pages[key]);
  return (
    <main className="pitch-lines">
      <JsonLd data={[webPageSchema(page), breadcrumbSchema(page), videoGameSchema(page)]} />
      <div className="mx-auto w-full max-w-4xl px-4 py-10 sm:px-6 sm:py-14">
        <Breadcrumbs label={page.label} />
        <header>
          {page.eyebrow && <p className="mb-2 text-xs font-semibold tracking-widest text-pitch uppercase">{page.eyebrow}</p>}
          <h1 className="font-display text-4xl leading-none font-extrabold tracking-tight uppercase text-balance sm:text-6xl">
            {page.h1}
          </h1>
          <p className="mt-5 max-w-2xl text-lg leading-relaxed text-muted">{fillTokens(page.intro)}</p>
          {page.updated && (
            <p className="mt-3 text-sm text-faint">
              {common.lastUpdated}: <time dateTime={page.updated}>{formatUpdated(page.updated)}</time>
            </p>
          )}
          {page.ctas && (
            <div className="mt-7 flex flex-wrap gap-3">
              {page.ctas.map((cta) => (
                <Button key={cta.href} asChild size="lg" variant={cta.variant ?? "primary"}>
                  <Link href={cta.href}>{cta.label}</Link>
                </Button>
              ))}
            </div>
          )}
        </header>

        {children && <div className="mt-10">{children}</div>}

        {page.sections.map((section) => (
          <section key={section.id} id={section.id} aria-labelledby={`${section.id}-heading`} className="mt-14 scroll-mt-24 space-y-5">
            <h2 id={`${section.id}-heading`} className="font-display text-3xl font-bold uppercase">
              {section.heading}
            </h2>
            {section.blocks.map((block, index) => (
              <BlockView key={index} block={block} />
            ))}
          </section>
        ))}

        {page.faq && page.faq.length > 0 && (
          <section aria-labelledby="faq-heading" className="mt-14">
            <h2 id="faq-heading" className="font-display text-3xl font-bold uppercase">
              {common.faqHeading}
            </h2>
            <div className="mt-5 divide-y divide-line rounded-2xl border border-line bg-surface">
              {page.faq.map((item) => (
                <div key={item.question} className="p-5">
                  <h3 className="font-semibold">{item.question}</h3>
                  <p className="mt-1.5 text-sm leading-relaxed text-muted">{item.answer}</p>
                </div>
              ))}
            </div>
          </section>
        )}

        {related.length > 0 && (
          <nav aria-labelledby="related-heading" className="mt-14">
            <h2 id="related-heading" className="font-display text-2xl font-bold uppercase">
              {common.relatedHeading}
            </h2>
            <ul className="mt-4 grid gap-3 sm:grid-cols-3">
              {related.map((item) => (
                <li key={item.path}>
                  <Link
                    href={item.path}
                    className="group flex h-full flex-col rounded-xl border border-line bg-surface p-4 transition-colors hover:border-pitch/40"
                  >
                    <span className="flex items-center justify-between gap-2 font-semibold">
                      {item.label}
                      <ArrowRight aria-hidden className="size-4 text-pitch transition-transform group-hover:translate-x-0.5" />
                    </span>
                    <span className="mt-1 text-sm text-muted">{item.meta.description}</span>
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
        )}
      </div>
    </main>
  );
}
