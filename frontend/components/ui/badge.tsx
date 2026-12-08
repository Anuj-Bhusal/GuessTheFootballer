import { cva, type VariantProps } from "class-variance-authority";
import * as React from "react";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold uppercase tracking-wider [&_svg]:size-3",
  {
    variants: {
      tone: {
        neutral: "bg-surface-3 text-muted ring-1 ring-inset ring-line-strong",
        pitch: "bg-pitch/15 text-pitch ring-1 ring-inset ring-pitch/30",
        gold: "bg-gold/15 text-gold ring-1 ring-inset ring-gold/30",
        danger: "bg-danger/15 text-danger ring-1 ring-inset ring-danger/30",
        info: "bg-info/15 text-info ring-1 ring-inset ring-info/30",
      },
    },
    defaultVariants: { tone: "neutral" },
  },
);

export function Badge({
  className,
  tone,
  ...props
}: React.HTMLAttributes<HTMLSpanElement> & VariantProps<typeof badgeVariants>) {
  return <span className={cn(badgeVariants({ tone }), className)} {...props} />;
}
