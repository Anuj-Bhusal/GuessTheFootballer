"use client";

import { AlertTriangle, SearchX } from "lucide-react";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { errorMessage } from "@/lib/api";

export function PageSkeleton() {
  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-12 sm:px-6" aria-busy>
      <Skeleton className="h-4 w-28" />
      <Skeleton className="mt-3 h-12 w-72" />
      <Skeleton className="mt-3 h-5 w-96 max-w-full" />
      <div className="mt-10 grid gap-4 md:grid-cols-3">
        <Skeleton className="h-40" />
        <Skeleton className="h-40" />
        <Skeleton className="h-40" />
      </div>
    </main>
  );
}

export function ErrorState({ error, onRetry }: { error?: unknown; onRetry?: () => void }) {
  return (
    <div className="mx-auto my-16 flex max-w-md flex-col items-center gap-4 px-4 text-center">
      <span className="flex size-12 items-center justify-center rounded-2xl bg-danger/10 text-danger">
        <AlertTriangle className="size-6" />
      </span>
      <h2 className="font-display text-2xl font-bold uppercase">Something went wrong</h2>
      <p className="text-sm text-muted">{errorMessage(error, "We couldn't load this page. Check your connection and try again.")}</p>
      {onRetry && (
        <Button variant="secondary" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  );
}

export function NotFoundState({ title, body, href = "/dashboard", cta = "Back to dashboard" }: {
  title: string;
  body: string;
  href?: string;
  cta?: string;
}) {
  return (
    <div className="mx-auto my-16 flex max-w-md flex-col items-center gap-4 px-4 text-center">
      <span className="flex size-12 items-center justify-center rounded-2xl bg-surface-3 text-muted">
        <SearchX className="size-6" />
      </span>
      <h2 className="font-display text-2xl font-bold uppercase">{title}</h2>
      <p className="text-sm text-muted">{body}</p>
      <Button asChild variant="secondary">
        <Link href={href}>{cta}</Link>
      </Button>
    </div>
  );
}

export function EmptyState({ icon, title, body, action }: {
  icon?: React.ReactNode;
  title: string;
  body?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-2xl border border-dashed border-line-strong px-6 py-10 text-center">
      {icon && <span className="text-faint [&_svg]:size-7">{icon}</span>}
      <p className="font-semibold">{title}</p>
      {body && <p className="max-w-sm text-sm text-muted">{body}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}
