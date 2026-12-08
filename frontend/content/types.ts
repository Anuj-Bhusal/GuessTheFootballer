// Shape of the public, translatable page content. Inline text may use [label](/path) links
// and **bold**; nothing else is interpreted.

export type Block =
  | { type: "p"; text: string }
  | { type: "list"; items: string[] }
  | { type: "steps"; items: { title: string; text: string }[] }
  | { type: "cards"; items: { title: string; text: string }[] }
  | { type: "table"; caption: string; head: string[]; rows: string[][] }
  | { type: "note"; text: string };

export interface Section {
  id: string;
  heading: string;
  blocks: Block[];
}

export interface Cta {
  label: string;
  href: string;
  variant?: "primary" | "secondary";
}

export type PageKey =
  | "home"
  | "howToPlay"
  | "daily"
  | "guessingGame"
  | "multiplayer"
  | "privateRooms"
  | "about"
  | "contact"
  | "privacy"
  | "terms";

export interface PageContent {
  /** Canonical path. */
  path: string;
  /** Short label for navigation and breadcrumbs. */
  label: string;
  meta: { title: string; description: string };
  eyebrow?: string;
  h1: string;
  intro: string;
  ctas?: Cta[];
  sections: Section[];
  faq?: { question: string; answer: string }[];
  related?: PageKey[];
  /** Describes the game in structured data (VideoGame) on this page. */
  gameSchema?: { playModes: ("SinglePlayer" | "MultiPlayer")[] };
  /** ISO date shown as "Last updated" (legal pages). */
  updated?: string;
}

export interface CommonContent {
  siteTagline: string;
  nav: { daily: string; multiplayer: string; leaderboard: string; howToPlay: string; signIn: string; playFree: string };
  footer: {
    blurb: string;
    groups: { heading: string; links: { label: string; href: string }[] }[];
    dataNote: string;
  };
  breadcrumbHome: string;
  relatedHeading: string;
  faqHeading: string;
  lastUpdated: string;
  skipToContent: string;
  ogImageAlt: string;
  consent: { text: string; accept: string; reject: string; policy: string };
}
