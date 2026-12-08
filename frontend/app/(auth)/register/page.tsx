import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { AuthCard, FormSkeleton } from "@/components/auth/auth-card";
import { RegisterForm } from "@/components/auth/register-form";

export const metadata: Metadata = { title: "Create account" };

export default function RegisterPage() {
  return (
    <AuthCard
      title="Join the squad"
      description="Save your daily streak, get on the leaderboards and keep your stats. Playing as a guest works too."
      footer={
        <>
          Already have an account?{" "}
          <Link href="/login" className="font-semibold text-pitch hover:underline">
            Sign in
          </Link>
        </>
      }
    >
      <Suspense fallback={<FormSkeleton />}>
        <RegisterForm />
      </Suspense>
    </AuthCard>
  );
}
