import type { Metadata } from "next";
import { Container } from "@/components/page-header";
import { MyProfile } from "@/components/profile/profile-view";

export const metadata: Metadata = { title: "Your profile" };

// Rendered in the browser after the session check (see app/(app)/layout.tsx); the server-side
// prerender is the skeleton, so instant-navigation validation does not apply here.
export const instant = false;

export default function ProfilePage() {
  return (
    <Container>
      <MyProfile />
    </Container>
  );
}
