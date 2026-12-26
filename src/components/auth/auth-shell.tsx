"use client";

import React from "react";
import { CheckCircle2, Globe, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useLanguage } from "@/hooks/use-language";

function BrandMark() {
  return (
    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-accent text-white shadow-sm ring-1 ring-white/20">
      <svg
        width="22"
        height="22"
        viewBox="0 0 24 24"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
      >
        <circle cx="12" cy="12" r="8.5" stroke="currentColor" strokeWidth="1.75" strokeOpacity="0.45" />
        <circle cx="12" cy="12" r="4.5" stroke="currentColor" strokeWidth="1.75" strokeOpacity="0.85" />
        <path d="M12 12L18 6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
        <circle cx="12" cy="12" r="1.75" fill="currentColor" />
      </svg>
    </div>
  );
}

export function AuthShell({ children }: { children: React.ReactNode }) {
  const { locale, setLocale, t } = useLanguage();

  return (
    <div className="grid min-h-screen w-full grid-cols-1 bg-background lg:grid-cols-12">
      {/* Deep navy enterprise brand column */}
      <aside className="relative hidden flex-col justify-between bg-sidebar p-10 text-sidebar-foreground lg:col-span-5 lg:flex xl:p-14">
        <div className="flex items-center gap-3">
          <BrandMark />
          <div>
            <div className="text-base font-bold tracking-wider text-white">
              {t.brand.name}
            </div>
            <div className="text-xs text-sidebar-muted">{t.brand.company}</div>
          </div>
        </div>

        <div className="space-y-6">
          <div className="space-y-3">
            <h1 className="text-3xl font-bold leading-tight tracking-tight text-white xl:text-4xl">
              {t.brand.tagline}
            </h1>
            <p className="max-w-md text-sm leading-relaxed text-sidebar-muted">
              {t.auth.loginSubtitle}
            </p>
          </div>

          <ul className="space-y-3 text-sm text-sidebar-foreground/90">
            {t.auth.brandPoints.map((point) => (
              <li key={point} className="flex items-start gap-2.5">
                <CheckCircle2
                  className="mt-0.5 h-4 w-4 shrink-0 text-blue-300"
                  aria-hidden="true"
                />
                <span>{point}</span>
              </li>
            ))}
          </ul>
        </div>

        <div className="flex items-start gap-3 rounded-xl border border-sidebar-border bg-white/[0.04] p-4">
          <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-blue-300" aria-hidden="true" />
          <div className="space-y-0.5">
            <div className="text-xs font-semibold text-white">
              {t.auth.securityNoteTitle}
            </div>
            <p className="text-[11px] leading-relaxed text-sidebar-muted">
              {t.auth.securityNoteDesc}
            </p>
          </div>
        </div>
      </aside>

      {/* Form column */}
      <main className="flex min-h-screen flex-col justify-between px-4 py-6 sm:px-8 lg:col-span-7 lg:px-12">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 lg:invisible">
            <BrandMark />
            <div>
              <div className="text-sm font-bold tracking-wider text-primary">
                {t.brand.name}
              </div>
              <div className="text-[11px] text-muted-foreground">{t.brand.company}</div>
            </div>
          </div>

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
        </div>

        <div className="mx-auto my-8 w-full max-w-md">{children}</div>

        <p className="text-center text-[11px] text-muted-foreground">
          © {new Date().getFullYear()} {t.brand.company} · {t.brand.name}
        </p>
      </main>
    </div>
  );
}
