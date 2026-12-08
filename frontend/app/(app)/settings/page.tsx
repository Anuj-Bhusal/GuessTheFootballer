import type { Metadata } from "next";
import { Container, PageHeader } from "@/components/page-header";
import { SettingsView } from "@/components/profile/settings-view";

export const metadata: Metadata = { title: "Settings" };

// Rendered in the browser after the session check (see app/(app)/layout.tsx); the server-side
// prerender is the skeleton, so instant-navigation validation does not apply here.
export const instant = false;

export default function SettingsPage() {
  return (
    <Container className="max-w-3xl">
      <PageHeader eyebrow="Settings" title="Your account" />
      <div className="mt-8">
        <SettingsView />
      </div>
    </Container>
  );
}
