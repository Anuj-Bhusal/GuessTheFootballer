import type { Metadata } from "next";
import { NOINDEX } from "@/lib/seo";

// Account forms have no search value and some carry one-time tokens in the URL.
export const metadata: Metadata = { robots: NOINDEX };

export default function AuthLayout({ children }: LayoutProps<"/">) {
  return (
    <main className="pitch-lines flex flex-1 items-start justify-center px-4 py-12 sm:py-20">
      <div className="w-full max-w-md animate-rise">{children}</div>
    </main>
  );
}
