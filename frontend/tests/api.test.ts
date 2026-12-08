import { describe, expect, it, vi } from "vitest";
import { ApiError, api, errorMessage } from "@/lib/api";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("api client", () => {
  it("sends the CSRF cookie value on unsafe requests only", async () => {
    document.cookie = "gtf_csrf=token-1; path=/";
    const fetchMock = vi.fn().mockResolvedValue(json(200, { ok: true }));
    vi.stubGlobal("fetch", fetchMock);

    await api("/things", { method: "POST", body: { a: 1 } });
    await api("/things");

    const [postUrl, postInit] = fetchMock.mock.calls[0];
    expect(postUrl).toBe("/api/v1/things");
    expect(postInit.headers["X-CSRF-Token"]).toBe("token-1");
    expect(postInit.credentials).toBe("same-origin");
    expect(fetchMock.mock.calls[1][1].headers["X-CSRF-Token"]).toBeUndefined();
  });

  it("retries once when the CSRF token rotated", async () => {
    document.cookie = "gtf_csrf=stale; path=/";
    const fetchMock = vi
      .fn()
      .mockImplementationOnce(async () => {
        document.cookie = "gtf_csrf=fresh; path=/";
        return json(403, { error: { code: "csrf_failed", message: "CSRF" } });
      })
      .mockResolvedValueOnce(json(200, { done: true }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(api("/x", { method: "POST" })).resolves.toEqual({ done: true });
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(fetchMock.mock.calls[1][1].headers["X-CSRF-Token"]).toBe("fresh");
  });

  it("turns error bodies into ApiError", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json(409, { error: { code: "room_full", message: "This room is full." } })));
    const error = await api("/rooms/join", { method: "GET" }).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(409);
    expect((error as ApiError).code).toBe("room_full");
    expect(errorMessage(error)).toBe("This room is full.");
  });

  it("shows the first field error for validation failures", () => {
    const error = new ApiError(422, "validation_failed", "The submitted data is invalid.", [
      { field: "username", message: "String should match pattern" },
    ]);
    expect(errorMessage(error)).toBe("username: String should match pattern");
    expect(errorMessage(new Error("boom"))).toMatch(/Something went wrong/);
  });

  it("builds query strings without empty values", async () => {
    const fetchMock = vi.fn().mockResolvedValue(json(200, []));
    vi.stubGlobal("fetch", fetchMock);
    await api("/daily/search", { query: { q: "messi", limit: 8, date: undefined, x: "" } });
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/daily/search?q=messi&limit=8");
  });
});
