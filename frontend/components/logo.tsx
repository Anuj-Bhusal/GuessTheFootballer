import Link from "next/link";
import { cn } from "@/lib/utils";

export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden className={cn("size-8", className)}>
      <rect x="1" y="1" width="30" height="30" rx="9" fill="#0f2a1c" stroke="#2fd27a" strokeWidth="1.5" />
      <circle cx="16" cy="16" r="5.5" fill="none" stroke="#2fd27a" strokeWidth="1.5" />
      <path d="M16 1v30" stroke="#2fd27a" strokeWidth="1.5" opacity="0.5" />
      <text x="16" y="20.5" textAnchor="middle" fontSize="11" fontWeight="800" fill="#e9eff8" fontFamily="sans-serif">
        ?
      </text>
    </svg>
  );
}

export function Logo({ className }: { className?: string }) {
  return (
    <Link href="/" className={cn("flex items-center gap-2.5", className)}>
      <LogoMark />
      <span className="font-display text-lg leading-none font-extrabold tracking-wide uppercase">
        Guess the <span className="text-pitch">Footballer</span>
      </span>
    </Link>
  );
}
