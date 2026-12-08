"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import * as React from "react";
import { Field, FormAlert } from "@/components/auth/field";
import { Button } from "@/components/ui/button";
import { errorMessage, post } from "@/lib/api";
import { validatePassword } from "@/lib/validation";

export function ResetPasswordForm() {
  const token = useSearchParams().get("token") ?? "";
  const [done, setDone] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [fieldError, setFieldError] = React.useState<string | null>(null);
  const [pending, setPending] = React.useState(false);

  if (!token) return <FormAlert>This reset link is incomplete. Request a new one.</FormAlert>;

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const password = String(form.get("password") ?? "");
    const confirm = String(form.get("confirm") ?? "");
    const invalid = validatePassword(password) ?? (password !== confirm ? "The passwords don't match." : null);
    setFieldError(invalid);
    if (invalid) return;
    setPending(true);
    setError(null);
    try {
      await post("/auth/reset-password", { token, new_password: password });
      setDone(true);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setPending(false);
    }
  }

  if (done) {
    return (
      <div className="space-y-4">
        <FormAlert tone="success">Your password has been changed. All other sessions were signed out.</FormAlert>
        <Button asChild className="w-full">
          <Link href="/login">Sign in</Link>
        </Button>
      </div>
    );
  }
  return (
    <form onSubmit={onSubmit} className="space-y-4" noValidate>
      <FormAlert>{error}</FormAlert>
      <Field id="password" label="New password" type="password" autoComplete="new-password" required autoFocus />
      <Field id="confirm" label="Confirm new password" type="password" autoComplete="new-password" error={fieldError} required />
      <Button type="submit" className="w-full" size="lg" loading={pending}>
        Set new password
      </Button>
    </form>
  );
}
