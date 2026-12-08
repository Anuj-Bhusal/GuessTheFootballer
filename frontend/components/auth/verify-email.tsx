"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import * as React from "react";
import { FormAlert } from "@/components/auth/field";
import { Button } from "@/components/ui/button";
import { errorMessage, post } from "@/lib/api";
import { keys } from "@/lib/queries";

type State = { kind: "working" } | { kind: "ok" } | { kind: "error"; message: string };

export function VerifyEmail() {
  const token = useSearchParams().get("token") ?? "";
  const queryClient = useQueryClient();
  const [state, setState] = React.useState<State>(
    token ? { kind: "working" } : { kind: "error", message: "This verification link is incomplete." },
  );
  const started = React.useRef(false);

  React.useEffect(() => {
    if (!token || started.current) return;
    started.current = true;
    post("/auth/verify-email", { token })
      .then(() => {
        setState({ kind: "ok" });
        void queryClient.invalidateQueries({ queryKey: keys.me });
      })
      .catch((err: unknown) => setState({ kind: "error", message: errorMessage(err) }));
  }, [token, queryClient]);

  if (state.kind === "working") return <p className="text-sm text-muted">Verifying your e-mail address…</p>;
  if (state.kind === "error") return <FormAlert>{state.message}</FormAlert>;
  return (
    <div className="space-y-4">
      <FormAlert tone="success">Your e-mail address is verified. Thanks!</FormAlert>
      <Button asChild className="w-full">
        <Link href="/dashboard">Go to dashboard</Link>
      </Button>
    </div>
  );
}
