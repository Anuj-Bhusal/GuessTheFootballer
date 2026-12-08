"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { MailCheck } from "lucide-react";
import Link from "next/link";
import * as React from "react";
import { toast } from "sonner";
import { useSignedInUser } from "@/components/app/auth-gate";
import { Field, FormAlert } from "@/components/auth/field";
import { AVATAR_PRESETS, Avatar } from "@/components/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, errorMessage, patch, post } from "@/lib/api";
import { keys } from "@/lib/queries";
import type { Me } from "@/lib/types";
import { cn } from "@/lib/utils";
import { validatePassword, validateUsername } from "@/lib/validation";

const COLORS = ["#2fd27a", "#22c55e", "#6fb3ff", "#a78bfa", "#f472b6", "#f0545c", "#ff9142", "#f6c344", "#2dd4bf", "#e9eff8"];

export function SettingsView() {
  const me = useSignedInUser();
  return (
    <div className="grid gap-6">
      <ProfileForm />
      <AccountCard />
      {!me.is_guest && (me.has_password ? <PasswordForm /> : <NoPasswordCard />)}
    </div>
  );
}

function ProfileForm() {
  const me = useSignedInUser();
  const queryClient = useQueryClient();
  const [preset, setPreset] = React.useState(me.profile.avatar_preset);
  const [color, setColor] = React.useState(me.profile.avatar_color);
  const [errors, setErrors] = React.useState<Record<string, string>>({});

  const save = useMutation({
    mutationFn: (body: Record<string, unknown>) => patch<Me>("/users/me", body),
    onSuccess: (next) => {
      queryClient.setQueryData(keys.me, next);
      setErrors({});
      toast.success("Profile saved.");
    },
    onError: (err) => {
      if (err instanceof ApiError && Array.isArray(err.details)) {
        const map: Record<string, string> = {};
        for (const d of err.details as { field?: string; message?: string }[]) {
          if (d.field) map[d.field.split(".").pop()!] = d.message ?? "Invalid value.";
        }
        setErrors(map);
      }
      toast.error(errorMessage(err));
    },
  });

  function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const value = (k: string) => String(form.get(k) ?? "").trim();
    // Guests keep their footballer name until they create an account (the field is disabled).
    const username = me.is_guest ? me.username : value("username");
    const country = value("country_code").toUpperCase();
    const local: Record<string, string> = {};
    const usernameError = validateUsername(username);
    if (usernameError) local.username = usernameError;
    if (country && !/^[A-Z]{2}$/.test(country)) local.country_code = "Use a two-letter code such as GB or BR.";
    setErrors(local);
    if (Object.keys(local).length) return;
    save.mutate({
      username: username !== me.username ? username : undefined,
      display_name: value("display_name") || null,
      bio: value("bio") || null,
      country_code: country || null,
      favorite_club: value("favorite_club") || null,
      avatar_preset: preset,
      avatar_color: color,
    });
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Profile</CardTitle>
        <CardDescription>Your public profile is visible to other players on leaderboards and in games.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={onSubmit} className="space-y-5" noValidate>
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
            <Avatar preset={preset} color={color} size="xl" />
            <div className="space-y-3">
              <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label="Avatar icon">
                {AVATAR_PRESETS.map((p) => (
                  <button
                    key={p}
                    type="button"
                    role="radio"
                    aria-checked={preset === p}
                    aria-label={p}
                    onClick={() => setPreset(p)}
                    className={cn("rounded-full p-0.5 ring-2", preset === p ? "ring-pitch" : "ring-transparent")}
                  >
                    <Avatar preset={p} color={color} size="sm" />
                  </button>
                ))}
              </div>
              <div className="flex flex-wrap gap-1.5" role="radiogroup" aria-label="Avatar colour">
                {COLORS.map((c) => (
                  <button
                    key={c}
                    type="button"
                    role="radio"
                    aria-checked={color === c}
                    aria-label={c}
                    onClick={() => setColor(c)}
                    className={cn("size-6 rounded-full ring-2 ring-offset-2 ring-offset-surface", color === c ? "ring-fg" : "ring-transparent")}
                    style={{ backgroundColor: c }}
                  />
                ))}
              </div>
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              id="username"
              label="Username"
              defaultValue={me.username}
              error={errors.username}
              maxLength={20}
              disabled={me.is_guest}
              hint={me.is_guest ? "Create an account to choose your own username." : undefined}
            />
            <Field id="display_name" label="Display name" defaultValue={me.profile.display_name ?? ""} error={errors.display_name} maxLength={48} />
            <Field
              id="country_code"
              label="Country (2-letter code)"
              defaultValue={me.profile.country_code ?? ""}
              error={errors.country_code}
              maxLength={2}
              className="uppercase"
            />
            <Field id="favorite_club" label="Favourite club" defaultValue={me.profile.favorite_club ?? ""} error={errors.favorite_club} maxLength={64} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="bio">Bio</Label>
            <Textarea id="bio" name="bio" defaultValue={me.profile.bio ?? ""} maxLength={280} />
            {errors.bio && <p className="text-sm text-danger">{errors.bio}</p>}
          </div>
          <Button type="submit" loading={save.isPending}>
            Save profile
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}

function AccountCard() {
  const me = useSignedInUser();
  const resend = useMutation({
    mutationFn: () => post<{ message: string }>("/auth/resend-verification"),
    onSuccess: (r) => toast.success(r.message),
    onError: (err) => toast.error(errorMessage(err)),
  });
  if (me.is_guest) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Account</CardTitle>
          <CardDescription>
            You&apos;re playing as a guest. Your games are tied to this browser, and guests don&apos;t keep a daily streak or
            appear on leaderboards. Create a free account (or continue with Google) to keep everything you&apos;ve played.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-2">
          <Button asChild>
            <Link href="/register?next=/settings">Create account</Link>
          </Button>
          <Button asChild variant="secondary">
            <Link href="/login?next=/settings">Sign in</Link>
          </Button>
        </CardContent>
      </Card>
    );
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle>Account</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-muted">Sign-in</span>
          {me.has_password && <Badge tone="neutral">Password</Badge>}
          {me.providers.includes("google") && <Badge tone="neutral">Google</Badge>}
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-muted">E-mail</span>
          <span className="font-semibold">{me.email}</span>
          {me.email_verified ? (
            <Badge tone="pitch">
              <MailCheck /> Verified
            </Badge>
          ) : (
            <>
              <Badge tone="gold">Not verified</Badge>
              <Button size="sm" variant="secondary" onClick={() => resend.mutate()} loading={resend.isPending}>
                Resend verification e-mail
              </Button>
            </>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

function NoPasswordCard() {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Password</CardTitle>
        <CardDescription>
          You sign in with Google, so this account has no password. To be able to sign in with your e-mail address too,
          use{" "}
          <Link href="/forgot-password" className="font-semibold text-pitch hover:underline">
            Forgot password
          </Link>
          : we&apos;ll e-mail you a link to set one.
        </CardDescription>
      </CardHeader>
    </Card>
  );
}

function PasswordForm() {
  const [error, setError] = React.useState<string | null>(null);
  const [done, setDone] = React.useState<string | null>(null);
  const formRef = React.useRef<HTMLFormElement>(null);
  const change = useMutation({
    mutationFn: (body: { current_password: string; new_password: string }) => post<{ message: string }>("/users/me/password", body),
    onSuccess: (r) => {
      setDone(r.message);
      setError(null);
      formRef.current?.reset();
    },
    onError: (err) => setError(errorMessage(err)),
  });
  return (
    <Card>
      <CardHeader>
        <CardTitle>Password</CardTitle>
        <CardDescription>Changing your password signs out your other sessions.</CardDescription>
      </CardHeader>
      <CardContent>
        <form
          ref={formRef}
          className="max-w-md space-y-4"
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            const form = new FormData(e.currentTarget);
            const current = String(form.get("current_password") ?? "");
            const next = String(form.get("new_password") ?? "");
            const invalid = validatePassword(next) ?? (next !== String(form.get("confirm_password") ?? "") ? "The new passwords don't match." : null);
            setDone(null);
            if (invalid) return setError(invalid);
            change.mutate({ current_password: current, new_password: next });
          }}
        >
          <FormAlert>{error}</FormAlert>
          {done && <FormAlert tone="success">{done}</FormAlert>}
          <Field id="current_password" label="Current password" type="password" autoComplete="current-password" />
          <Field id="new_password" label="New password" type="password" autoComplete="new-password" hint="At least 10 characters." />
          <Field id="confirm_password" label="Confirm new password" type="password" autoComplete="new-password" />
          <Button type="submit" loading={change.isPending}>
            Change password
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
