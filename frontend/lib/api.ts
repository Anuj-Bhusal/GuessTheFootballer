// Thin fetch wrapper for the backend API.
//
// Requests go to the same origin (`/api/v1/...`); Next.js rewrites them to the backend in
// development and the reverse proxy routes them in production, so the session cookie is
// first-party. Unsafe methods send the double-submit CSRF token from the `gtf_csrf` cookie.

import type { ApiErrorBody } from "./types";

export const API_BASE = "/api/v1";
const CSRF_COOKIE = "gtf_csrf";
const UNSAFE = new Set(["POST", "PUT", "PATCH", "DELETE"]);

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;
  readonly requestId?: string;

  constructor(status: number, code: string, message: string, details?: unknown, requestId?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }
}

export function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.split("; ").find((part) => part.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.slice(name.length + 1)) : null;
}

let csrfPromise: Promise<string> | null = null;

async function csrfToken(): Promise<string> {
  const existing = readCookie(CSRF_COOKIE);
  if (existing) return existing;
  csrfPromise ??= fetch(`${API_BASE}/auth/csrf`, { credentials: "same-origin" })
    .then((r) => r.json())
    .then((body: { csrf_token: string }) => body.csrf_token)
    .finally(() => {
      csrfPromise = null;
    });
  return csrfPromise;
}

export interface RequestOptions {
  method?: string;
  body?: unknown;
  query?: Record<string, string | number | boolean | null | undefined>;
  signal?: AbortSignal;
}

function buildUrl(path: string, query?: RequestOptions["query"]): string {
  const url = `${API_BASE}${path}`;
  if (!query) return url;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
  }
  const qs = params.toString();
  return qs ? `${url}?${qs}` : url;
}

export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const headers: Record<string, string> = { Accept: "application/json" };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (UNSAFE.has(method)) headers["X-CSRF-Token"] = await csrfToken();

  const send = () =>
    fetch(buildUrl(path, options.query), {
      method,
      headers,
      credentials: "same-origin",
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      signal: options.signal,
    });

  let response = await send();
  if (response.status === 403 && UNSAFE.has(method)) {
    // The CSRF cookie may have rotated (e.g. after sign-in); retry once with a fresh token.
    const body = (await response.clone().json().catch(() => null)) as ApiErrorBody | null;
    if (body?.error?.code === "csrf_failed") {
      headers["X-CSRF-Token"] = await csrfToken();
      response = await send();
    }
  }
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const error = (data as ApiErrorBody | null)?.error;
    throw new ApiError(
      response.status,
      error?.code ?? "http_error",
      error?.message ?? `Request failed (${response.status}).`,
      error?.details,
      error?.request_id,
    );
  }
  return data as T;
}

export const get = <T>(path: string, query?: RequestOptions["query"], signal?: AbortSignal) =>
  api<T>(path, { query, signal });
export const post = <T>(path: string, body?: unknown) => api<T>(path, { method: "POST", body: body ?? {} });
export const patch = <T>(path: string, body: unknown) => api<T>(path, { method: "PATCH", body });

export function errorMessage(error: unknown, fallback = "Something went wrong. Please try again."): string {
  if (error instanceof ApiError) {
    if (error.code === "validation_failed" && Array.isArray(error.details) && error.details.length) {
      const first = error.details[0] as { field?: string; message?: string };
      return first.message ? `${first.field ? `${first.field}: ` : ""}${first.message}` : error.message;
    }
    if (error.code === "rate_limited") return "You're going a bit fast — please wait a moment.";
    return error.message;
  }
  return fallback;
}

export function newActionId(): string {
  return crypto.randomUUID();
}
