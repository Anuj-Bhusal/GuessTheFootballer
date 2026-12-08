import Link from "next/link";
import { Suspense } from "react";
import { HeaderSession } from "@/components/header-session";
import { Logo } from "@/components/logo";
import { getDictionary } from "@/lib/i18n/dictionary";

/** Public navigation, rendered on the server so crawlers and signed-out visitors always get it. */
function PublicNav() {
  const { common, pages } = getDictionary();
  const links = [
    { href: pages.daily.path, label: "Daily quiz" },
    { href: pages.multiplayer.path, label: common.nav.multiplayer },
    { href: pages.howToPlay.path, label: common.nav.howToPlay },
  ];
  return (
    <nav aria-label="Main" className="hidden items-center gap-1 md:flex">
      {links.map((link) => (
        <Link key={link.href} href={link.href} className="rounded-lg px-3 py-2 text-sm font-semibold text-muted transition-colors hover:text-fg">
          {link.label}
        </Link>
      ))}
    </nav>
  );
}

function SignedOutActions() {
  const { common } = getDictionary();
  return (
    <div className="ml-auto flex shrink-0 items-center gap-2">
      <Link href="/login" className="rounded-lg px-3 py-2 text-sm font-semibold whitespace-nowrap text-muted hover:text-fg">
        {common.nav.signIn}
      </Link>
      <Link
        href="/daily"
        className="inline-flex h-8 items-center rounded-xl bg-pitch px-3 text-sm font-semibold whitespace-nowrap text-pitch-fg hover:bg-[#45e08d]"
      >
        {common.nav.playFree}
      </Link>
    </div>
  );
}

export function SiteHeader() {
  return (
    <header className="sticky top-0 z-40 border-b border-line/70 bg-bg/80 backdrop-blur-xl">
      <div className="mx-auto flex h-16 max-w-6xl items-center gap-6 px-4 sm:px-6">
        <Logo />
        <Suspense
          fallback={
            <>
              <PublicNav />
              <SignedOutActions />
            </>
          }
        >
          <HeaderSession publicNav={<PublicNav />} signedOut={<SignedOutActions />} />
        </Suspense>
      </div>
    </header>
  );
}
