import type { CommonContent } from "@/content/types";

export const common: CommonContent = {
  siteTagline: "The daily football guessing game",
  nav: {
    daily: "Daily",
    multiplayer: "Multiplayer",
    leaderboard: "Leaderboard",
    howToPlay: "How to play",
    signIn: "Sign in",
    playFree: "Play free",
  },
  footer: {
    blurb: "A free, fan-made football guessing game: a new mystery footballer every day, plus live games with friends.",
    groups: [
      {
        heading: "Play",
        links: [
          { label: "Daily footballer quiz", href: "/daily-footballer-quiz" },
          { label: "Football guessing game", href: "/football-guessing-game" },
          { label: "Multiplayer football game", href: "/multiplayer-football-game" },
          { label: "Private game rooms", href: "/private-football-game" },
        ],
      },
      {
        heading: "Learn",
        links: [
          { label: "How to play", href: "/how-to-play" },
          { label: "About", href: "/about" },
          { label: "Contact", href: "/contact" },
        ],
      },
      {
        heading: "Legal",
        links: [
          { label: "Privacy policy", href: "/privacy" },
          { label: "Terms and conditions", href: "/terms" },
        ],
      },
    ],
    dataNote:
      "Not affiliated with any club, league, federation or player. Football facts come from Wikidata and Wikipedia.",
  },
  breadcrumbHome: "Home",
  relatedHeading: "Keep exploring",
  faqHeading: "Frequently asked questions",
  lastUpdated: "Last updated",
  skipToContent: "Skip to content",
  ogImageAlt: "Guess the Footballer: a daily football guessing game and live multiplayer quiz",
  consent: {
    text: "We'd like to use analytics cookies to understand how the game is used. They're only set if you accept.",
    accept: "Accept analytics",
    reject: "Reject",
    policy: "Privacy policy",
  },
};
