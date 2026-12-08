import type { Metadata } from "next";
import { Dashboard } from "@/components/app/dashboard";
import { Container } from "@/components/page-header";

export const metadata: Metadata = { title: "Dashboard" };

// Rendered in the browser after the session check (see app/(app)/layout.tsx); the server-side
// prerender is the skeleton, so instant-navigation validation does not apply here.
export const instant = false;

export default function DashboardPage() {
  return (
    <Container>
      <Dashboard />
    </Container>
  );
}
