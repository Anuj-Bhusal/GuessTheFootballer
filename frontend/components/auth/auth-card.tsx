import { LogoMark } from "@/components/logo";

export function AuthCard({ title, description, children, footer }: {
  title: string;
  description?: React.ReactNode;
  children: React.ReactNode;
  footer?: React.ReactNode;
}) {
  return (
    <div className="rounded-2xl border border-line-strong bg-surface/95 p-6 shadow-2xl sm:p-8">
      <LogoMark className="size-10" />
      <h1 className="mt-5 font-display text-3xl font-extrabold tracking-tight uppercase">{title}</h1>
      {description && <p className="mt-1.5 text-sm text-muted">{description}</p>}
      <div className="mt-6">{children}</div>
      {footer && <div className="mt-6 border-t border-line pt-5 text-sm text-muted">{footer}</div>}
    </div>
  );
}

export function FormSkeleton() {
  return (
    <div className="space-y-4" aria-hidden>
      <div className="h-11 animate-pulse rounded-xl bg-surface-3/60" />
      <div className="h-11 animate-pulse rounded-xl bg-surface-3/60" />
      <div className="h-10 animate-pulse rounded-xl bg-surface-3/60" />
    </div>
  );
}
