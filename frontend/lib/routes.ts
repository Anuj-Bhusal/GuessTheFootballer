// Route groups used by robots.txt, the sitemap, X-Robots-Tag headers and the auth proxy.

/** Signed-in application areas: personal, never indexed. */
export const PRIVATE_PREFIXES = [
  "/dashboard",
  "/daily",
  "/play",
  "/room",
  "/join",
  "/game",
  "/profile",
  "/u",
  "/leaderboard",
  "/settings",
] as const;

/** Account forms: crawlable (so the noindex is seen) but never indexed. */
export const AUTH_PATHS = ["/login", "/register", "/forgot-password", "/reset-password", "/verify-email"] as const;

/** Paths crawlers have no reason to fetch: the API, the WebSocket and per-game/per-invite URLs. */
export const CRAWL_BLOCKED = ["/api/", "/ws", "/join/", "/room/", "/game/"] as const;
