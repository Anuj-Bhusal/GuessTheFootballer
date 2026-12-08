// Client-side checks mirroring the backend rules, for instant feedback.
// The backend re-validates everything.

export const USERNAME_RE = /^[A-Za-z0-9_]{3,20}$/;
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function validateUsername(value: string): string | null {
  if (!USERNAME_RE.test(value)) return "3–20 characters: letters, numbers and underscores only.";
  return null;
}

export function validateEmail(value: string): string | null {
  return EMAIL_RE.test(value.trim()) ? null : "Enter a valid e-mail address.";
}

export function validatePassword(value: string): string | null {
  if (value.length < 10) return "Use at least 10 characters.";
  if (value.length > 128) return "Use at most 128 characters.";
  if (/^\d+$/.test(value)) return "Don't use only digits.";
  if (new Set(value).size < 4) return "That password is too repetitive.";
  return null;
}

/** Only allow same-site relative redirects after sign-in. */
export function safeNext(value: string | null | undefined, fallback = "/dashboard"): string {
  if (!value || !value.startsWith("/") || value.startsWith("//") || value.startsWith("/\\")) return fallback;
  return value;
}
