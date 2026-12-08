"use client";

import { Toaster } from "sonner";
import { TooltipProvider } from "@/components/ui/tooltip";

/**
 * Providers only the signed-in app needs. Kept out of the root layout so the public pages
 * don't ship the tooltip positioning engine or the toast library.
 */
export function AppProviders({ children }: { children: React.ReactNode }) {
  return (
    <TooltipProvider>
      {children}
      <Toaster
        theme="dark"
        position="top-center"
        toastOptions={{
          classNames: {
            toast: "!bg-surface-2 !border-line-strong !text-fg !rounded-xl",
            description: "!text-muted",
          },
        }}
      />
    </TooltipProvider>
  );
}
