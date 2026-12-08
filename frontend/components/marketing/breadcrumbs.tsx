import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { getDictionary } from "@/lib/i18n/dictionary";

export function Breadcrumbs({ label }: { label: string }) {
  const { common } = getDictionary();
  return (
    <nav aria-label="Breadcrumb" className="mb-6 text-sm text-muted">
      <ol className="flex flex-wrap items-center gap-1.5">
        <li>
          <Link href="/" className="hover:text-fg">
            {common.breadcrumbHome}
          </Link>
        </li>
        <li aria-hidden>
          <ChevronRight className="size-3.5" />
        </li>
        <li aria-current="page" className="text-fg">
          {label}
        </li>
      </ol>
    </nav>
  );
}
