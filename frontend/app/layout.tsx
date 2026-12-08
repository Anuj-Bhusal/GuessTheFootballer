import type { Metadata, Viewport } from "next";
import { Barlow_Condensed, Inter } from "next/font/google";
import { Suspense } from "react";
import { Analytics } from "@/components/analytics";
import { Providers } from "@/components/providers";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { defaultLocale, localeMeta } from "@/lib/i18n/config";
import { getDictionary } from "@/lib/i18n/dictionary";
import { rootMetadata } from "@/lib/seo";
import { site } from "@/lib/site";
import "./globals.css";

// `subsets` only controls which files are preloaded: the generated @font-face rules keep their
// unicode-range, so accented names (latin-ext) still render with the web font, loaded on demand.
const inter = Inter({ variable: "--font-inter", subsets: ["latin"], display: "swap" });
const display = Barlow_Condensed({
  variable: "--font-display-face",
  subsets: ["latin"],
  weight: ["700", "800"],
  display: "swap",
});

export const metadata: Metadata = rootMetadata();

export const viewport: Viewport = {
  themeColor: site.themeColor,
  colorScheme: "dark",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  const { common } = getDictionary();
  const analyticsEnabled = Boolean(site.gaMeasurementId || site.gtmId);
  return (
    <html lang={localeMeta[defaultLocale].htmlLang} className={`${inter.variable} ${display.variable} h-full`}>
      <body className="flex min-h-full flex-col">
        <a
          href="#main"
          className="sr-only z-50 rounded-lg bg-pitch px-4 py-2 font-semibold text-pitch-fg focus:not-sr-only focus:fixed focus:top-3 focus:left-3"
        >
          {common.skipToContent}
        </a>
        <Providers>
          <SiteHeader />
          <div id="main" tabIndex={-1} className="flex flex-1 flex-col outline-none">
            {children}
          </div>
          <SiteFooter analyticsEnabled={analyticsEnabled} />
        </Providers>
        {analyticsEnabled && (
          <Suspense fallback={null}>
            <Analytics />
          </Suspense>
        )}
      </body>
    </html>
  );
}
