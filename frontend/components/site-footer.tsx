import Link from "next/link";
import { CookieSettingsButton } from "@/components/analytics-consent-button";
import { Logo } from "@/components/logo";
import { getDictionary } from "@/lib/i18n/dictionary";

export function SiteFooter({ analyticsEnabled }: { analyticsEnabled: boolean }) {
  const { common } = getDictionary();
  return (
    <footer className="mt-auto border-t border-line/70 bg-surface/40">
      <div className="mx-auto grid max-w-6xl gap-10 px-4 py-12 sm:px-6 md:grid-cols-[1.4fr_repeat(3,1fr)]">
        <div>
          <Logo />
          <p className="mt-4 max-w-xs text-sm text-muted">{common.footer.blurb}</p>
        </div>
        {common.footer.groups.map((group) => (
          <nav key={group.heading} aria-label={group.heading}>
            <h2 className="text-xs font-semibold tracking-widest text-muted uppercase">{group.heading}</h2>
            <ul className="mt-3 space-y-2 text-sm">
              {group.links.map((link) => (
                <li key={link.href}>
                  <Link href={link.href} className="text-muted transition-colors hover:text-fg">
                    {link.label}
                  </Link>
                </li>
              ))}
              {analyticsEnabled && group.heading === "Legal" && (
                <li>
                  <CookieSettingsButton />
                </li>
              )}
            </ul>
          </nav>
        ))}
      </div>
      <div className="border-t border-line/70">
        <p className="mx-auto max-w-6xl px-4 py-5 text-xs text-muted sm:px-6">{common.footer.dataNote}</p>
      </div>
    </footer>
  );
}
