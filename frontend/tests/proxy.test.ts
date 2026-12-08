// @vitest-environment node
import { NextRequest } from "next/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { config, proxy } from "@/proxy";

function request(path: string, headers: Record<string, string> = {}) {
  return new NextRequest(`https://site.example${path}`, { headers });
}

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("proxy", () => {
  it("lets anyone open the game pages (guests are created in the browser)", () => {
    expect(config.matcher).not.toContain("/dashboard/:path*");
    const res = proxy(request("/daily/easy"));
    expect(res.headers.get("location")).toBeNull();
    expect(res.headers.get("x-middleware-rewrite")).toBeNull();
  });

  it("answers unknown difficulties with a real 404", () => {
    const res = proxy(request("/daily/legendary"));
    expect(res.headers.get("x-middleware-rewrite")).toBe("https://site.example/_404");
  });

  it("leaves /api to next.config rewrites when no proxy secret is configured", () => {
    const res = proxy(request("/api/v1/auth/session"));
    expect(res.headers.get("x-middleware-rewrite")).toBeNull();
  });

  it("forwards /api to the API host with the shared secret and the visitor IP", () => {
    vi.stubEnv("API_PROXY_SECRET", "s3cret");
    vi.stubEnv("BACKEND_INTERNAL_URL", "https://api.example.onrender.com");
    const res = proxy(
      request("/api/v1/daily?x=1", {
        cookie: "gtf_session=abc",
        "x-real-ip": "203.0.113.7",
        "x-gtf-client-ip": "6.6.6.6", // forged by the client: replaced
      }),
    );
    expect(res.headers.get("x-middleware-rewrite")).toBe("https://api.example.onrender.com/api/v1/daily?x=1");
    expect(res.headers.get("x-middleware-request-x-gtf-proxy-secret")).toBe("s3cret");
    expect(res.headers.get("x-middleware-request-x-gtf-client-ip")).toBe("203.0.113.7");
    expect(res.headers.get("x-middleware-request-cookie")).toBe("gtf_session=abc");
  });
});
