import Link from "next/link";
import { Fragment } from "react";
import { site } from "@/lib/site";

const TOKEN = /\[([^\]]+)\]\(([^)\s]+)\)|\*\*([^*]+)\*\*/g;

export function fillTokens(text: string): string {
  return text.replaceAll("{operator}", site.operator ?? "the team behind this website");
}

/** Renders trusted content strings with [label](href) links and **bold** spans. */
export function RichText({ text }: { text: string }) {
  const value = fillTokens(text);
  const parts: React.ReactNode[] = [];
  let last = 0;
  for (const match of value.matchAll(TOKEN)) {
    if (match.index > last) parts.push(value.slice(last, match.index));
    const [, label, href, bold] = match;
    if (bold) {
      parts.push(
        <strong key={match.index} className="font-semibold text-fg">
          {bold}
        </strong>,
      );
    } else if (href.startsWith("/")) {
      parts.push(
        <Link key={match.index} href={href} className="font-semibold text-pitch underline-offset-4 hover:underline">
          {label}
        </Link>,
      );
    } else {
      parts.push(
        <a key={match.index} href={href} className="font-semibold text-pitch underline-offset-4 hover:underline">
          {label}
        </a>,
      );
    }
    last = match.index + match[0].length;
  }
  if (last < value.length) parts.push(value.slice(last));
  return <>{parts.map((part, i) => <Fragment key={i}>{part}</Fragment>)}</>;
}
