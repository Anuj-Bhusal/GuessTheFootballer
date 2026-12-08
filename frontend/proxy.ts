import { type NextRequest, NextResponse } from "next/server";

// 1. URL hygiene: /daily/<x> only exists for the three difficulties; anything else is a
//    real 404 (answered here, before any page streaming could fix the status at 200).
// 2. API forwarding when the API runs on another host (free hosting: this site on Vercel,
//    the API on Render). Requests stay same-origin for the browser, so the session cookie is
//    first-party, and the proxy adds a shared secret plus the visitor's IP address. The API
//    refuses /api requests without the secret, so its per-IP rate limits cannot be dodged
//    by calling it directly with a forged X-Forwarded-For.
//    Without API_PROXY_SECRET (local development, the Docker stack), the rewrite in
//    next.config.ts or the reverse proxy handles /api instead.
//
// Game pages need no gate here: a visitor without a session plays as a guest, and every
// API call is authorised by the backend.
const DAILY = /^\/daily\/([^/]+)\/?$/;
const DIFFICULTIES = new Set(["easy", "normal", "hard"]);

/** The visitor's IP as the hosting edge saw it (Vercel overwrites these headers; clients cannot forge them there). */
function visitorIp(request: NextRequest): string | null {
  const real = request.headers.get("x-real-ip");
  if (real) return real.trim();
  const forwarded = request.headers.get("x-forwarded-for");
  return forwarded ? forwarded.split(",")[0].trim() : null;
}

export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;

  if (pathname.startsWith("/api/")) {
    const secret = process.env.API_PROXY_SECRET;
    const backend = process.env.BACKEND_INTERNAL_URL;
    if (!secret || !backend) return NextResponse.next();
    const headers = new Headers(request.headers);
    headers.set("x-gtf-proxy-secret", secret);
    const ip = visitorIp(request);
    if (ip) headers.set("x-gtf-client-ip", ip);
    else headers.delete("x-gtf-client-ip");
    return NextResponse.rewrite(new URL(`${pathname}${search}`, backend), { request: { headers } });
  }

  const daily = DAILY.exec(pathname);
  if (daily && !DIFFICULTIES.has(daily[1])) {
    // Rewriting to a path no route matches renders the not-found page with a 404 status.
    return NextResponse.rewrite(new URL("/_404", request.url));
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/api/:path*", "/daily/:path*"],
};
