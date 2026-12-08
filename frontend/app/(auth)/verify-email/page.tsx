import type { Metadata } from "next";
import { Suspense } from "react";
import { AuthCard } from "@/components/auth/auth-card";
import { VerifyEmail } from "@/components/auth/verify-email";

export const metadata: Metadata = { title: "Verify e-mail" };

export default function VerifyEmailPage() {
  return (
    <AuthCard title="Verify e-mail">
      <Suspense fallback={<p className="text-sm text-muted">Verifying your e-mail address…</p>}>
        <VerifyEmail />
      </Suspense>
    </AuthCard>
  );
}
