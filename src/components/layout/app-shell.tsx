"use client";

import React, { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { Sidebar } from "@/components/layout/sidebar";
import { TopNav } from "@/components/layout/top-nav";
import { useAuth } from "@/components/providers/auth-provider";
import { useLanguage } from "@/hooks/use-language";
import { useSidebar } from "@/hooks/use-sidebar";

const PUBLIC_AUTH_ROUTES = new Set(["/login", "/register"]);

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { status } = useAuth();
  const { t } = useLanguage();
  const { isCollapsed, isMobileOpen, toggleCollapsed, openMobile, closeMobile } =
    useSidebar();

  const isPublicAuthRoute = PUBLIC_AUTH_ROUTES.has(pathname);

  useEffect(() => {
    if (isPublicAuthRoute) return;
    if (status === "unauthenticated") {
      const nextParam =
        pathname && pathname !== "/" ? `?next=${encodeURIComponent(pathname)}` : "";
      router.replace(`/login${nextParam}`);
    }
  }, [isPublicAuthRoute, pathname, router, status]);

  // Standalone public auth pages (/login, /register) render without dashboard chrome.
  if (isPublicAuthRoute) {
    return <>{children}</>;
  }

  // Protected workspace routes wait for /auth/me verification before rendering.
  if (status !== "authenticated") {
    return (
      <div className="flex min-h-screen w-full flex-col items-center justify-center gap-3 bg-background text-foreground">
        <Loader2 className="h-6 w-6 animate-spin text-accent" aria-hidden="true" />
        <p className="text-sm font-medium text-muted-foreground">
          {status === "unauthenticated" ? t.auth.redirecting : t.auth.checkingSession}
        </p>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen w-full bg-background text-foreground">
      <Sidebar
        isCollapsed={isCollapsed}
        isMobileOpen={isMobileOpen}
        onToggleCollapse={toggleCollapsed}
        onCloseMobile={closeMobile}
      />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopNav onOpenMobileMenu={openMobile} />
        <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 sm:px-6 lg:px-8">
          {children}
        </main>
      </div>
    </div>
  );
}
