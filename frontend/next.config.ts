import type { NextConfig } from "next";
import { AUTH_PATHS, PRIVATE_PREFIXES } from "./lib/routes";

// Where the Next.js server forwards `/api/*`: in development and in any deployment without a
// reverse proxy in front. With the Docker production stack Caddy routes `/api` and `/ws`
// straight to the backend; on Vercel (API_PROXY_SECRET set) proxy.ts forwards `/api` itself.
const backend = (process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8000").replace(/\/$/, "");

const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
  // Script-independent CSP directives: no plugins, no <base> hijacking, no framing, and forms
  // only post to this site. (A script-src policy would need per-request nonces, which static
  // prerendering cannot provide.)
  { key: "Content-Security-Policy", value: "object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'" },
];

// Docker Desktop (Windows/macOS) often fails to deliver file-change events into containers.
// Polling is opt-in for that case only; running `npm run dev` on the host is faster.
const pollIntervalMs = Number(process.env.NEXT_WATCH_POLL_MS ?? "") || undefined;

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  // A self-contained server for the Docker image; Vercel builds and serves the app its own way.
  ...(process.env.VERCEL ? {} : { output: "standalone" as const }),
  poweredByHeader: false,
  ...(pollIntervalMs ? { watchOptions: { pollIntervalMs } } : {}),
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
  },
  async redirects() {
    // Old URL folded into /about: keep links and bookmarks working with a permanent redirect.
    return [{ source: "/about-data", destination: "/about", permanent: true }];
  },
  async headers() {
    const noindex = [{ key: "X-Robots-Tag", value: "noindex, nofollow" }];
    return [
      { source: "/:path*", headers: securityHeaders },
      // Defence in depth next to the <meta name="robots"> tags on personal and account pages.
      ...PRIVATE_PREFIXES.map((prefix) => ({ source: `${prefix}/:path*`, headers: noindex })),
      ...AUTH_PATHS.map((path) => ({ source: path, headers: noindex })),
    ];
  },
};

export default nextConfig;
