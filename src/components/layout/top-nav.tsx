"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ChevronDown, Globe, LogOut, Menu, Settings, Shield, User } from "lucide-react";
import { useAuth } from "@/components/providers/auth-provider";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useLanguage } from "@/hooks/use-language";
import { getUserInitials } from "@/lib/auth-validation";

interface TopNavProps {
  onOpenMobileMenu: () => void;
}

export function TopNav({ onOpenMobileMenu }: TopNavProps) {
  const { locale, setLocale, t } = useLanguage();
  const { user, logout } = useAuth();
  const router = useRouter();
  const [isSigningOut, setIsSigningOut] = useState(false);

  const displayName = user?.name ?? t.topbar.workspaceOwner;
  const displayEmail = user?.email ?? "";
  const displayRole = user?.role ?? "member";
  const initials = getUserInitials(user?.name);

  const handleSignOut = async () => {
    setIsSigningOut(true);
    try {
      await logout();
      router.replace("/login");
    } finally {
      setIsSigningOut(false);
    }
  };

  return (
    <header className="sticky top-0 z-30 flex h-16 shrink-0 items-center justify-between gap-3 border-b border-border bg-card/95 px-4 backdrop-blur supports-[backdrop-filter]:bg-card/85 sm:px-6">
      <div className="flex min-w-0 items-center gap-3">
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={onOpenMobileMenu}
          aria-label={t.nav.openMenu}
          className="lg:hidden"
        >
          <Menu className="h-5 w-5" aria-hidden="true" />
        </Button>

        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="truncate text-sm font-bold tracking-wide text-primary lg:hidden">
              {t.brand.shortName}
            </span>
            <span className="hidden truncate text-xs font-medium text-muted-foreground sm:inline">
              {t.brand.tagline}
            </span>
          </div>
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-2 sm:gap-3">
        <Badge variant="outline" className="hidden sm:inline-flex">
          <Shield className="h-3 w-3 text-accent" aria-hidden="true" />
          <span className="capitalize">{displayRole}</span>
        </Badge>

        {/* Language selector (EN / HI) */}
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button
              variant="outline"
              size="sm"
              className="gap-1.5 px-2.5 text-xs font-medium"
              aria-label={t.topbar.language}
            >
              <Globe className="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
              <span className="uppercase">{locale}</span>
              <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-44">
            <DropdownMenuLabel>{t.topbar.language}</DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuCheckboxItem
              checked={locale === "en"}
              onCheckedChange={() => setLocale("en")}
            >
              {t.topbar.english}
            </DropdownMenuCheckboxItem>
            <DropdownMenuCheckboxItem
              checked={locale === "hi"}
              onCheckedChange={() => setLocale("hi")}
            >
              {t.topbar.hindi}
            </DropdownMenuCheckboxItem>
          </DropdownMenuContent>
        </DropdownMenu>

        {/* User profile area */}
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button
              type="button"
              className="flex items-center gap-2 rounded-lg border border-transparent p-1 pr-2 text-left transition-colors hover:border-border hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring cursor-pointer"
              aria-label={t.topbar.profile}
            >
              <Avatar className="h-8 w-8">
                <AvatarFallback aria-hidden="true">{initials}</AvatarFallback>
              </Avatar>
              <div className="hidden leading-tight md:block">
                <div className="max-w-[140px] truncate text-xs font-semibold text-foreground">
                  {displayName}
                </div>
                <div className="max-w-[140px] truncate text-[11px] capitalize text-muted-foreground">
                  {displayRole}
                </div>
              </div>
              <ChevronDown
                className="hidden h-3.5 w-3.5 text-muted-foreground md:block"
                aria-hidden="true"
              />
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-64">
            <DropdownMenuLabel className="space-y-0.5">
              <div className="flex items-center gap-1.5 text-foreground">
                <User className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span className="truncate">{displayName}</span>
              </div>
              {displayEmail ? (
                <div className="truncate text-[11px] font-normal text-muted-foreground">
                  {displayEmail}
                </div>
              ) : null}
              <div className="pt-0.5 text-[10px] font-medium uppercase tracking-wide text-accent">
                {t.topbar.roleLabel}: {displayRole}
              </div>
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuItem asChild>
              <Link href="/settings" className="flex w-full items-center gap-2">
                <Settings className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{t.nav.settings}</span>
              </Link>
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem
              disabled={isSigningOut}
              onSelect={(e) => {
                e.preventDefault();
                void handleSignOut();
              }}
              className="text-red-700 focus:bg-red-50 focus:text-red-800"
            >
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{isSigningOut ? t.topbar.signingOut : t.topbar.signOut}</span>
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}
