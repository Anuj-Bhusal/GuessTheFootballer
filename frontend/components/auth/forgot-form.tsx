"use client";

import * as React from "react";
import { Field, FormAlert } from "@/components/auth/field";
import { Button } from "@/components/ui/button";
import { errorMessage, post } from "@/lib/api";
import { validateEmail } from "@/lib/validation";

export function ForgotPasswordForm() {
  const [sent, setSent] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [pending, setPending] = React.useState(false);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const email = String(new FormData(event.currentTarget).get("email") ?? "").trim();
    const invalid = validateEmail(email);
    if (invalid) return setError(invalid);
    setPending(true);
    setError(null);
    try {
      await post("/auth/forgot-password", { email });
      setSent(true);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  if (sent) {
    return (
      <FormAlert tone="success">
        If an account exists for that address, a reset link is on its way. The link expires soon, so check your
        inbox.
      </FormAlert>
    );
  }
  return (
    <form onSubmit={onSubmit} className="space-y-4" noValidate>
      <FormAlert>{error}</FormAlert>
      <Field id="email" label="E-mail" type="email" autoComplete="email" required autoFocus />
      <Button type="submit" className="w-full" size="lg" loading={pending}>
        Send reset link
      </Button>
    </form>
  );
}
