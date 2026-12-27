"use client";

import React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Bookmark,
  ChevronLeft,
  ChevronRight,
  FileBarChart2,
  Globe2,
  History,
  LayoutDashboard,
  Search,
  Settings,
  ShieldCheck,
  Target,
  TrendingUp,
  Users,
  X,
  type LucideIcon,
} from "lucide-react";
import { useAuth } from "@/components/providers/auth-provider";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { NAVIGATION_ITEMS, type NavIconKey } from "@/config/navigation";
import { useLanguage } from "@/hooks/use-language";
import { cn } from "@/lib/utils";

const ICON_MAP: Record<NavIconKey, LucideIcon> = {
  LayoutDashboard,
  Globe2,
  Search,
  History,
  TrendingUp,
  Target,
  Bookmark,
  Users,
  FileBarChart2,
  Settings,
};

interface SidebarProps {
  isCollapsed: boolean;
  isMobileOpen: boolean;
  onToggleCollapse: () => void;
  onCloseMobile: () => void;
}

function BrandMark() {
  return (
    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-accent text-white shadow-sm ring-1 ring-white/15">
      <svg
        width="20"
        height="20"
        viewBox="0 0 24 24"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
      >
        <circle cx="12" cy="12" r="8.5" stroke="currentColor" strokeWidth="1.75" strokeOpacity="0.45" />
        <circle cx="12" cy="12" r="4.5" stroke="currentColor" strokeWidth="1.75" strokeOpacity="0.8" />
        <path d="M12 12L18 6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
        <circle cx="12" cy="12" r="1.75" fill="currentColor" />
      </svg>
    </div>
  );
}

export function Sidebar({
  isCollapsed,
  isMobileOpen,
  onToggleCollapse,
  onCloseMobile,
}: SidebarProps) {
  const pathname = usePathname();
  const { locale, t } = useLanguage();
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";

  const renderNavContent = (collapsed: boolean, isMobile: boolean) => (
    <div className="flex h-full flex-col bg-sidebar text-sidebar-foreground">
      {/* Brand header */}
      <div
        className={cn(
          "flex h-16 shrink-0 items-center border-b border-sidebar-border px-4",
          collapsed ? "justify-center px-2" : "justify-between gap-3"
        )}
      >
        <Link
          href="/"
          onClick={isMobile ? onCloseMobile : undefined}
          className={cn("flex min-w-0 items-center gap-3 focus-visible:outline-none")}
          aria-label={t.brand.name}
        >
          <BrandMark />
          {!collapsed ? (
            <div className="min-w-0">
              <div className="truncate text-sm font-bold tracking-wider text-white">
                {t.brand.name}
              </div>
              <div className="truncate text-[11px] text-sidebar-muted">
                {t.brand.company}
              </div>
            </div>
          ) : null}
        </Link>

        {isMobile ? (
          <button
            type="button"
            onClick={onCloseMobile}
            aria-label={t.nav.closeMenu}
            className="flex h-8 w-8 items-center justify-center rounded-md text-sidebar-muted hover:bg-sidebar-active hover:text-white cursor-pointer"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        ) : null}
      </div>

      {/* Navigation list */}
      <nav
        aria-label={t.nav.mainNavigation}
        className="flex-1 space-y-1 overflow-y-auto px-3 py-4"
      >
        {!collapsed ? (
          <div className="mb-2 px-2.5 text-[10px] font-semibold uppercase tracking-widest text-sidebar-muted">
            {t.nav.workspace}
          </div>
        ) : null}

        {NAVIGATION_ITEMS.map((item) => {
          const Icon = ICON_MAP[item.icon];
          const isActive =
            item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
          const label = t.nav[item.labelKey];

          const linkElement = (
            <Link
              href={item.href}
              onClick={isMobile ? onCloseMobile : undefined}
              aria-current={isActive ? "page" : undefined}
              className={cn(
                "group flex items-center gap-3 rounded-lg px-2.5 py-2.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-400",
                collapsed ? "justify-center px-0" : "",
                isActive
                  ? "bg-sidebar-active text-sidebar-active-foreground shadow-xs"
                  : "text-sidebar-foreground/85 hover:bg-white/8 hover:text-white"
              )}
            >
              <Icon
                className={cn(
                  "h-[18px] w-[18px] shrink-0 transition-colors",
                  isActive ? "text-blue-300" : "text-sidebar-muted group-hover:text-white"
                )}
                aria-hidden="true"
              />
              {!collapsed ? <span className="truncate">{label}</span> : null}
            </Link>
          );

          if (collapsed && !isMobile) {
            return (
              <Tooltip key={item.id}>
                <TooltipTrigger asChild>{linkElement}</TooltipTrigger>
                <TooltipContent side="right">{label}</TooltipContent>
              </Tooltip>
            );
          }

          return <React.Fragment key={item.id}>{linkElement}</React.Fragment>;
        })}
        {isAdmin ? (
          (() => {
            const isActive = pathname.startsWith("/admin");
            const label = locale === "hi" ? "एडमिन पैनल" : "Admin Panel";
            const linkElement = (
              <Link
                href="/admin"
                onClick={isMobile ? onCloseMobile : undefined}
                aria-current={isActive ? "page" : undefined}
                className={cn(
                  "group mt-2 flex items-center gap-3 rounded-lg border-t border-sidebar-border/60 px-2.5 py-2.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-400",
                  collapsed ? "justify-center px-0" : "",
                  isActive
                    ? "bg-sidebar-active text-sidebar-active-foreground shadow-xs"
                    : "text-sidebar-foreground/85 hover:bg-white/8 hover:text-white"
                )}
              >
                <ShieldCheck
                  className={cn(
                    "h-[18px] w-[18px] shrink-0 transition-colors",
                    isActive ? "text-blue-300" : "text-sidebar-muted group-hover:text-white"
                  )}
                  aria-hidden="true"
                />
                {!collapsed ? <span className="truncate">{label}</span> : null}
              </Link>
            );
            if (collapsed && !isMobile) {
              return (
                <Tooltip key="admin">
                  <TooltipTrigger asChild>{linkElement}</TooltipTrigger>
                  <TooltipContent side="right">{label}</TooltipContent>
                </Tooltip>
              );
            }
            return linkElement;
          })()
        ) : null}
      </nav>

      {/* Role status & Collapse button */}
      <div className="shrink-0 border-t border-sidebar-border p-3">
        {!collapsed ? (
          <div className="mb-3 rounded-lg border border-sidebar-border bg-white/[0.03] px-3 py-2.5">
            <div className="flex items-center gap-2 text-[11px] font-semibold text-sidebar-foreground">
              <ShieldCheck className="h-3.5 w-3.5 text-blue-300" aria-hidden="true" />
              <span>{isAdmin ? "Admin Access" : "LOCAL FALCON V3"}</span>
            </div>
            <p className="mt-1 text-[11px] leading-relaxed text-sidebar-muted">
              {isAdmin
                ? locale === "hi"
                  ? "सिस्टम सेटिंग्स और ऑडिट लॉग सक्रिय।"
                  : "System settings and audit controls enabled."
                : locale === "hi"
                  ? "सत्यापित सत्र और डेटा अलगाव सक्रिय।"
                  : "Authenticated session with strict data isolation."}
            </p>
          </div>
        ) : null}

        {!isMobile ? (
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label={collapsed ? t.nav.expandSidebar : t.nav.collapseSidebar}
            className={cn(
              "flex w-full items-center gap-2 rounded-lg border border-sidebar-border bg-white/[0.04] px-2.5 py-2 text-xs font-medium text-sidebar-foreground transition-colors hover:bg-white/10 hover:text-white cursor-pointer",
              collapsed ? "justify-center px-0" : "justify-between"
            )}
          >
            {!collapsed ? <span>{t.nav.collapseSidebar}</span> : null}
            {collapsed ? (
              <ChevronRight className="h-4 w-4" aria-hidden="true" />
            ) : (
              <ChevronLeft className="h-4 w-4" aria-hidden="true" />
            )}
          </button>
        ) : null}
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop sidebar */}
      <aside
        className={cn(
          "hidden shrink-0 border-r border-sidebar-border lg:sticky lg:top-0 lg:block lg:h-screen transition-[width] duration-200 ease-out",
          isCollapsed ? "lg:w-[68px]" : "lg:w-[256px]"
        )}
      >
        {renderNavContent(isCollapsed, false)}
      </aside>

      {/* Mobile overlay drawer */}
      {isMobileOpen ? (
        <div
          className="fixed inset-0 z-50 flex lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label={t.nav.mainNavigation}
        >
          <div
            className="fixed inset-0 bg-slate-950/60 backdrop-blur-[1px]"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative z-10 h-full w-[272px] max-w-[82vw] shadow-2xl">
            {renderNavContent(false, true)}
          </aside>
        </div>
      ) : null}
    </>
  );
}
