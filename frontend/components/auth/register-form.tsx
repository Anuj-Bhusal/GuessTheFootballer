"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter, useSearchParams } from "next/navigation";
import * as React from "react";
import { Field, FormAlert } from "@/components/auth/field";
import { GoogleButton, useGoogleError } from "@/components/auth/google-button";
import { Button } from "@/components/ui/button";
import { ApiError, errorMessage, post } from "@/lib/api";
import { keys, useMe } from "@/lib/queries";
import type { Me } from "@/lib/types";
import { safeNext, validateEmail, validatePassword, validateUsername } from "@/lib/validation";

type Errors = Partial<Record<"email" | "username" | "password", string | null>>;

export function RegisterForm() {
  const router = useRouter();
  const params = useSearchParams();
  const queryClient = useQueryClient();
  const { data: me } = useMe();
  const googleError = useGoogleError();
  const [errors, setErrors] = React.useState<Errors>({});
  const [error, setError] = React.useState<string | null>(null);
  const [pending, setPending] = React.useState(false);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const email = String(form.get("email") ?? "").trim();
    const username = String(form.get("username") ?? "").trim();
    const password = String(form.get("password") ?? "");
    const next: Errors = {
      email: validateEmail(email),
      username: validateUsername(username),
      password: validatePassword(password),
    };
    setErrors(next);
    if (Object.values(next).some(Boolean)) return;

    setPending(true);
    setError(null);
    try {
      const user = await post<Me>("/auth/register", { email, username, password });
      queryClient.setQueryData(keys.me, user);
      // A guest who signs up keeps their games, but the streak and stats change: refresh them.
      void queryClient.invalidateQueries();
      router.replace(safeNext(params.get("next")));
    } catch (err) {
      if (err instanceof ApiError && err.code === "validation_failed" && Array.isArray(err.details)) {
        const fieldErrors: Errors = {};
        for (const detail of err.details as { field?: string; message?: string }[]) {
          const field = detail.field?.split(".").pop() as keyof Errors | undefined;
          if (field && ["email", "username", "password"].includes(field)) fieldErrors[field] = detail.message ?? "Invalid value.";
        }
        if (Object.keys(fieldErrors).length) setErrors(fieldErrors);
        else setError(errorMessage(err));
      } else {
        setError(errorMessage(err));
      }
      setPending(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="space-y-4" noValidate>
      {me?.is_guest && (
        <p className="rounded-xl border border-pitch/30 bg-pitch/5 px-3 py-2 text-xs text-muted">
          You&apos;re playing as {me.profile.display_name ?? me.username}. Your guest games, including today&apos;s
          daily results, move to your new account and start your streak.
        </p>
      )}
      <FormAlert>{error ?? googleError}</FormAlert>
      <GoogleButton />
      <Field id="email" label="E-mail" type="email" autoComplete="email" error={errors.email} required autoFocus />
      <Field
        id="username"
        label="Username"
        autoComplete="username"
        error={errors.username}
        hint="Shown on leaderboards. Letters, numbers and _."
        maxLength={20}
        required
      />
      <Field
        id="password"
        label="Password"
        type="password"
        autoComplete="new-password"
        error={errors.password}
        hint="At least 10 characters."
        required
      />
      <Button type="submit" className="w-full" size="lg" loading={pending}>
        Create account
      </Button>
      <p className="text-center text-xs text-faint">We&apos;ll send a link to verify your e-mail address.</p>
    </form>
  );
}
