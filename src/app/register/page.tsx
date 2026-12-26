import type { Metadata } from "next";
import React, { Suspense } from "react";
import { Loader2 } from "lucide-react";
import { RegisterView } from "@/features/auth/register-view";

export const metadata: Metadata = {
  title: "Create account — LOCAL FALCON V3",
};

export default function RegisterPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-background">
          <Loader2 className="h-6 w-6 animate-spin text-accent" aria-hidden="true" />
        </div>
      }
    >
      <RegisterView />
    </Suspense>
  );
}
