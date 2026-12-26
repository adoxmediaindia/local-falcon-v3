"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Info, Plus, RefreshCw } from "lucide-react";
import { ErrorState } from "@/components/common/error-state";
import { PageHeader } from "@/components/layout/page-header";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useLanguage } from "@/hooks/use-language";
import { ApiHttpError, isBackendConfigured } from "@/lib/api-client";
import { apiServices, type DashboardSummaryResponse } from "@/services/api";
import { ChartsSection } from "./charts-section";
import { KpiGrid } from "./kpi-grid";
import { RecentActivity } from "./recent-activity";

export function DashboardView() {
  const { t } = useLanguage();
  const { refreshSession } = useAuth();
  const backendConnected = isBackendConfigured();

  const [summary, setSummary] = useState<DashboardSummaryResponse | null>(null);
  const [reloadToken, setReloadToken] = useState(0);
  const [loadedKey, setLoadedKey] = useState<string>("");
  const [error, setError] = useState<string | null>(null);

  const requestKey = `${reloadToken}`;
  const isLoading = backendConnected && loadedKey !== requestKey;

  useEffect(() => {
    if (!backendConnected) return;
    let active = true;
    const load = async () => {
      try {
        let data: DashboardSummaryResponse;
        try {
          data = await apiServices.dashboard.getSummary();
        } catch (err) {
          if (err instanceof ApiHttpError && err.status === 401) {
            const refreshed = await refreshSession();
            if (!refreshed) throw err;
            data = await apiServices.dashboard.getSummary();
          } else {
            throw err;
          }
        }
        if (!active) return;
        setSummary(data);
        setError(null);
      } catch (err) {
        if (!active) return;
        setError(err instanceof Error ? err.message : t.errors.genericDesc);
      } finally {
        if (active) setLoadedKey(requestKey);
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, [backendConnected, refreshSession, requestKey, t.errors.genericDesc]);

  const handleRefresh = useCallback(() => {
    setError(null);
    setReloadToken((n) => n + 1);
  }, []);

  return (
    <div className="space-y-6">
      <PageHeader
        title={t.dashboard.title}
        subtitle={t.dashboard.subtitle}
        badge={
          <Badge variant="outline">
            {backendConnected ? t.common.configured : t.common.awaitingBackend}
          </Badge>
        }
        actions={
          <div className="flex items-center gap-2">
            {backendConnected ? (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleRefresh}
                disabled={isLoading}
              >
                <RefreshCw className={`h-3.5 w-3.5 ${isLoading ? "animate-spin" : ""}`} aria-hidden="true" />
                <span>{t.common.retry}</span>
              </Button>
            ) : null}
            <Button asChild>
              <Link href="/new-search">
                <Plus className="h-4 w-4" aria-hidden="true" />
                <span>{t.common.startNewSearch}</span>
              </Link>
            </Button>
          </div>
        }
      />

      {!backendConnected ? (
        <div
          role="status"
          className="flex items-start gap-3 rounded-xl border border-blue-200 bg-accent-soft px-4 py-3.5 text-slate-900"
        >
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent" aria-hidden="true" />
          <div className="space-y-0.5">
            <h2 className="text-xs font-semibold text-primary">
              {t.dashboard.backendBannerTitle}
            </h2>
            <p className="text-xs leading-relaxed text-slate-700">
              {t.dashboard.backendBannerDescription}
            </p>
          </div>
        </div>
      ) : null}

      {error ? (
        <ErrorState
          title={t.errors.genericTitle}
          description={error}
          onRetry={handleRefresh}
          retryLabel={t.common.retry}
        />
      ) : null}

      {isLoading && !summary ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, idx) => (
            <Skeleton key={idx} className="h-28 w-full rounded-xl" />
          ))}
        </div>
      ) : (
        <KpiGrid metrics={summary?.kpis} />
      )}

      <ChartsSection
        searchActivity={summary?.charts.searchActivity}
        opportunityBreakdown={summary?.charts.opportunityBreakdown}
      />
      <RecentActivity
        recentSearches={summary?.recentSearches}
        upcomingFollowUps={summary?.upcomingFollowUps}
      />
    </div>
  );
}
