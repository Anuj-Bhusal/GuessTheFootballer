import type { Metadata } from "next";
import { Container } from "@/components/page-header";
import { PublicProfileView } from "@/components/profile/profile-view";

export const metadata: Metadata = { title: "Player profile" };

// Rendered in the browser after the session check (see app/(app)/layout.tsx); the server-side
// prerender is the skeleton, so instant-navigation validation does not apply here.
export const instant = false;

export default function PublicProfilePage() {
  return (
    <Container>
      <PublicProfileView />
    </Container>
  );
}
