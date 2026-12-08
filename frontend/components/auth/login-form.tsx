"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import * as React from "react";
import { Field, FormAlert } from "@/components/auth/field";
import { GoogleButton, useGoogleError } from "@/components/auth/google-button";
import { Button } from "@/components/ui/button";
import { errorMessage, post } from "@/lib/api";
import { keys, useMe } from "@/lib/queries";
import type { Me } from "@/lib/types";
import { safeNext } from "@/lib/validation";

export function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const queryClient = useQueryClient();
  const { data: me } = useMe();
  const googleError = useGoogleError();
  const [error, setError] = React.useState<string | null>(null);
  const [pending, setPending] = React.useState(false);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setPending(true);
    setError(null);
    try {
      const user = await post<Me>("/auth/login", {
        identifier: String(form.get("identifier") ?? "").trim(),
        password: String(form.get("password") ?? ""),
      });
      if (me) {
        // Switching from a guest to another account: a full load drops the guest's cached
        // games and reconnects the live socket as the new player.
        window.location.assign(safeNext(params.get("next")));
        return;
      }
      queryClient.setQueryData(keys.me, user);
      router.replace(safeNext(params.get("next")));
    } catch (err) {
      setError(errorMessage(err));
      setPending(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="space-y-4" noValidate>
      {me?.is_guest && (
        <p className="rounded-xl border border-line-strong bg-surface-2 px-3 py-2 text-xs text-muted">
          You&apos;re playing as {me.profile.display_name ?? me.username}. Signing in to an existing account switches to it;
          to keep your guest games instead,{" "}
          <Link href={`/register?next=${encodeURIComponent(safeNext(params.get("next")))}`} className="font-semibold text-pitch hover:underline">
            create an account
          </Link>
          .
        </p>
      )}
      <FormAlert>{error ?? googleError}</FormAlert>
      <GoogleButton />
      <Field id="identifier" label="E-mail or username" autoComplete="username" required autoFocus />
      <Field
        id="password"
        label="Password"
        type="password"
        autoComplete="current-password"
        required
        aside={
          <Link href="/forgot-password" className="text-xs text-muted hover:text-pitch">
            Forgot password?
          </Link>
        }
      />
      <Button type="submit" className="w-full" size="lg" loading={pending}>
        Sign in
      </Button>
    </form>
  );
}
