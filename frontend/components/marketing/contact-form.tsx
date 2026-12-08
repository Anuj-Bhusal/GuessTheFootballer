"use client";

import { CheckCircle2 } from "lucide-react";
import * as React from "react";
import { Field, FormAlert } from "@/components/auth/field";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/input";
import { FieldError, Label } from "@/components/ui/label";
import { ApiError, errorMessage, post } from "@/lib/api";
import { validateEmail } from "@/lib/validation";

const TOPICS = [
  { value: "general", label: "General feedback" },
  { value: "bug", label: "Report a bug" },
  { value: "data", label: "Football data mistake" },
  { value: "account", label: "My account" },
  { value: "privacy", label: "Privacy request" },
  { value: "other", label: "Something else" },
];

type Errors = Partial<Record<"name" | "email" | "message", string>>;

export function ContactForm() {
  const [errors, setErrors] = React.useState<Errors>({});
  const [error, setError] = React.useState<string | null>(null);
  const [sent, setSent] = React.useState(false);
  const [pending, setPending] = React.useState(false);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const body = {
      name: String(form.get("name") ?? "").trim(),
      email: String(form.get("email") ?? "").trim(),
      topic: String(form.get("topic") ?? "general"),
      message: String(form.get("message") ?? "").trim(),
      website: String(form.get("website") ?? ""),
    };
    const local: Errors = {};
    if (!body.name) local.name = "Please tell us your name.";
    const emailError = validateEmail(body.email);
    if (emailError) local.email = emailError;
    if (body.message.length < 10) local.message = "Please write at least 10 characters.";
    setErrors(local);
    if (Object.keys(local).length) return;

    setPending(true);
    setError(null);
    try {
      await post("/contact", body);
      setSent(true);
    } catch (err) {
      if (err instanceof ApiError && err.code === "validation_failed" && Array.isArray(err.details)) {
        const fieldErrors: Errors = {};
        for (const d of err.details as { field?: string; message?: string }[]) {
          const key = d.field?.split(".").pop() as keyof Errors | undefined;
          if (key && ["name", "email", "message"].includes(key)) fieldErrors[key] = d.message ?? "Invalid value.";
        }
        setErrors(fieldErrors);
        if (!Object.keys(fieldErrors).length) setError(errorMessage(err));
      } else {
        setError(errorMessage(err));
      }
    } finally {
      setPending(false);
    }
  }

  if (sent) {
    return (
      <div role="status" className="flex items-start gap-3 rounded-2xl border border-pitch/40 bg-pitch/10 p-5">
        <CheckCircle2 aria-hidden className="mt-0.5 size-5 shrink-0 text-pitch" />
        <div>
          <p className="font-semibold">Thanks, your message has been received.</p>
          <p className="mt-1 text-sm text-muted">We read every message. If you asked a question, we&apos;ll reply by e-mail.</p>
        </div>
      </div>
    );
  }

  return (
    <form onSubmit={onSubmit} noValidate className="relative space-y-4 rounded-2xl border border-line-strong bg-surface p-5 sm:p-6" aria-label="Contact form">
      <FormAlert>{error}</FormAlert>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="name" label="Your name" autoComplete="name" maxLength={80} error={errors.name} required />
        <Field id="email" label="E-mail" type="email" autoComplete="email" maxLength={320} error={errors.email} required />
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="topic">Topic</Label>
        <select
          id="topic"
          name="topic"
          defaultValue="general"
          className="h-11 w-full rounded-xl border border-line-strong bg-surface-2 px-3 text-sm text-fg outline-none focus:border-pitch focus:ring-2 focus:ring-pitch/25"
        >
          {TOPICS.map((t) => (
            <option key={t.value} value={t.value}>
              {t.label}
            </option>
          ))}
        </select>
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="message">Message</Label>
        <Textarea
          id="message"
          name="message"
          maxLength={4000}
          rows={6}
          required
          aria-invalid={Boolean(errors.message)}
          aria-describedby={errors.message ? "message-error" : undefined}
        />
        <div id="message-error">
          <FieldError>{errors.message}</FieldError>
        </div>
      </div>
      {/* Honeypot: hidden from people and assistive technology; bots tend to fill it in. */}
      <div aria-hidden className="absolute -left-[9999px] h-px w-px overflow-hidden">
        <label htmlFor="website">Website</label>
        <input id="website" name="website" type="text" tabIndex={-1} autoComplete="off" />
      </div>
      <Button type="submit" size="lg" loading={pending}>
        Send message
      </Button>
    </form>
  );
}
