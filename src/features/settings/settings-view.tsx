"use client";

import React from "react";
import { AlertTriangle, CheckCircle2, Globe, MapPin, Server, ShieldCheck } from "lucide-react";
import { PageHeader } from "@/components/layout/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { publicEnv } from "@/config/env";
import { useLanguage } from "@/hooks/use-language";
import { isBackendConfigured } from "@/lib/api-client";

export function SettingsView() {
  const { locale, setLocale, t } = useLanguage();
  const backendConnected = isBackendConfigured();

  return (
    <div className="space-y-6">
      <PageHeader title={t.settings.title} subtitle={t.settings.subtitle} />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* Language selector */}
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Globe className="h-4 w-4 text-primary" aria-hidden="true" />
              <CardTitle>{t.settings.languageTitle}</CardTitle>
            </div>
            <CardDescription>{t.settings.languageDesc}</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            <Button
              variant={locale === "en" ? "default" : "outline"}
              size="sm"
              onClick={() => setLocale("en")}
              aria-pressed={locale === "en"}
            >
              {t.topbar.english}
            </Button>
            <Button
              variant={locale === "hi" ? "default" : "outline"}
              size="sm"
              onClick={() => setLocale("hi")}
              aria-pressed={locale === "hi"}
            >
              {t.topbar.hindi}
            </Button>
          </CardContent>
        </Card>

        {/* Backend API status */}
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Server className="h-4 w-4 text-primary" aria-hidden="true" />
                <CardTitle>{t.settings.apiConfigTitle}</CardTitle>
              </div>
              <Badge variant={backendConnected ? "accent" : "warning"}>
                {backendConnected ? t.common.configured : t.common.notConnected}
              </Badge>
            </div>
            <CardDescription>{t.settings.apiConfigDesc}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-xs">
            <div className="rounded-lg border border-border bg-muted/40 p-3">
              <div className="font-semibold text-muted-foreground">
                {t.settings.backendUrlLabel}
              </div>
              <div className="mt-1 break-all font-mono text-foreground">
                {publicEnv.apiBaseUrl ?? t.common.notConfigured}
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Map provider */}
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <MapPin className="h-4 w-4 text-primary" aria-hidden="true" />
              <CardTitle>{t.settings.mapConfigTitle}</CardTitle>
            </div>
            <CardDescription>{t.settings.mapConfigDesc}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="rounded-lg border border-border bg-muted/40 p-3">
              <div className="font-semibold text-muted-foreground">
                {t.settings.styleUrlLabel}
              </div>
              <div className="mt-1 break-all font-mono text-foreground">
                {publicEnv.mapStyleUrl}
              </div>
            </div>
            <div className="rounded-lg border border-border bg-muted/40 p-3">
              <div className="font-semibold text-muted-foreground">
                {t.settings.attributionLabel}
              </div>
              <div className="mt-1 text-foreground">{publicEnv.mapAttribution}</div>
            </div>
          </CardContent>
        </Card>

        {/* Geocoding & env validation */}
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-primary" aria-hidden="true" />
                <CardTitle>{t.settings.geocodingTitle}</CardTitle>
              </div>
              <Badge
                variant={publicEnv.validationIssues.length === 0 ? "accent" : "destructive"}
              >
                {publicEnv.validationIssues.length === 0
                  ? t.common.configured
                  : "Validation warning"}
              </Badge>
            </div>
            <CardDescription>{t.settings.geocodingDesc}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="rounded-lg border border-border bg-muted/40 p-3">
              <div className="font-semibold text-muted-foreground">
                {t.settings.providerLabel}
              </div>
              <div className="mt-1 font-mono text-foreground">
                {publicEnv.geocodingProvider} · {publicEnv.geocodingBaseUrl}
              </div>
            </div>
            {publicEnv.validationIssues.length > 0 ? (
              <div className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-red-900">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <ul className="space-y-1">
                  {publicEnv.validationIssues.map((issue) => (
                    <li key={issue} className="font-mono text-[11px]">
                      {issue}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </CardContent>
        </Card>
      </div>

      {/* RBAC note */}
      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-primary" aria-hidden="true" />
            <CardTitle>{t.settings.accessTitle}</CardTitle>
          </div>
          <CardDescription>{t.settings.accessDesc}</CardDescription>
        </CardHeader>
        <CardContent>
          <p className="text-xs leading-relaxed text-muted-foreground">
            {t.settings.accessNote}
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
