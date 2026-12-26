import type { Metadata } from "next";
import React, { Suspense } from "react";
import { Loader2 } from "lucide-react";
import { LoginView } from "@/features/auth/login-view";

export const metadata: Metadata = {
  title: "Sign in — LOCAL FALCON V3",
};

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-background">
          <Loader2 className="h-6 w-6 animate-spin text-accent" aria-hidden="true" />
        </div>
      }
    >
      <LoginView />
    </Suspense>
  );
}
