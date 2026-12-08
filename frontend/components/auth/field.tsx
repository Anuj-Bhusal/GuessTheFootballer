"use client";

import * as React from "react";
import { Input } from "@/components/ui/input";
import { FieldError, Label } from "@/components/ui/label";

export function Field({
  id,
  label,
  error,
  hint,
  aside,
  ...props
}: React.InputHTMLAttributes<HTMLInputElement> & {
  id: string;
  label: string;
  error?: string | null;
  hint?: string;
  aside?: React.ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between">
        <Label htmlFor={id}>{label}</Label>
        {aside}
      </div>
      <Input id={id} name={id} aria-invalid={Boolean(error)} aria-describedby={error ? `${id}-error` : undefined} {...props} />
      {error ? (
        <div id={`${id}-error`}>
          <FieldError>{error}</FieldError>
        </div>
      ) : (
        hint && <p className="text-xs text-faint">{hint}</p>
      )}
    </div>
  );
}

export function FormAlert({ tone = "danger", children }: { tone?: "danger" | "success"; children: React.ReactNode }) {
  if (!children) return null;
  const style = tone === "danger" ? "border-danger/40 bg-danger/10 text-danger" : "border-pitch/40 bg-pitch/10 text-pitch";
  return (
    <div role={tone === "danger" ? "alert" : "status"} className={`rounded-xl border px-3.5 py-2.5 text-sm ${style}`}>
      {children}
    </div>
  );
}
