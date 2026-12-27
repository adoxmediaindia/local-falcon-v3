"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  BookmarkPlus,
  Check,
  ChevronLeft,
  ChevronRight,
  CircleDot,
  ExternalLink,
  Eye,
  FileBarChart2,
  History,
  Info,
  Loader2,
  Map,
  Play,
  Plus,
  X,
} from "lucide-react";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { PageHeader } from "@/components/layout/page-header";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useLanguage } from "@/hooks/use-language";
import { ApiHttpError } from "@/lib/api-client";
import { formatCoordinate } from "@/lib/geo";
import {
  apiServices,
  type CompetitorRecord,
  type SearchHistoryResponse,
  type SearchResultsResponse,
} from "@/services/api";
import type { TargetingScopeType } from "@/types/domain";

const PAGE_SIZE = 10;

const OPPORTUNITY_FILTERS = [
  "",
  "Website Missing in Available Data",
  "Website Improvement Required",
  "Website Opportunity High",
  "Website Opportunity Low",
  "Not Verified",
] as const;

function formatTimestamp(iso: string, locale: "en" | "hi"): string {
  try {
    return new Intl.DateTimeFormat(locale === "hi" ? "hi-IN" : "en-IN", {
      dateStyle: "medium",
      timeStyle: "short",
    }).format(new Date(iso));
  } catch {
    return iso;
  }
}

export function SearchHistoryView() {
  const { locale, t } = useLanguage();
  const { refreshSession } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const selectedIdParam = searchParams.get("id");

  const [page, setPage] = useState(1);
  const [targetingFilter, setTargetingFilter] = useState<TargetingScopeType | "all">(
    "all"
  );
  const [historyData, setHistoryData] = useState<SearchHistoryResponse | null>(null);
  const [loadedHistoryKey, setLoadedHistoryKey] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [historyReloadToken, setHistoryReloadToken] = useState(0);

  const [selectedId, setSelectedId] = useState<string | null>(selectedIdParam);
  const [opportunityFilter, setOpportunityFilter] = useState<string>("");
  const [resultsData, setResultsData] = useState<SearchResultsResponse | null>(null);
  const [loadedDetailKey, setLoadedDetailKey] = useState<string>("");
  const [detailError, setDetailError] = useState<string | null>(null);
  const [detailReloadToken, setDetailReloadToken] = useState(0);

  const [isRunning, setIsRunning] = useState(false);
  const [isGeneratingReport, setIsGeneratingReport] = useState(false);
  const [actionMessage, setActionMessage] = useState<{ kind: "ok" | "err"; text: string } | null>(null);
  const [savedCompIds, setSavedCompIds] = useState<Record<string, boolean>>({});
  const [savingCompId, setSavingCompId] = useState<string | null>(null);

  const activeDetailId = selectedIdParam ?? selectedId;
  const historyKey = `${page}:${targetingFilter}:${historyReloadToken}`;
  const isLoading = loadedHistoryKey !== historyKey;
  const detailKey = activeDetailId
    ? `${activeDetailId}:${opportunityFilter}:${detailReloadToken}`
    : "";
  const isDetailLoading = Boolean(activeDetailId) && loadedDetailKey !== detailKey;

  const withRefresh = useCallback(
    async <T,>(fn: () => Promise<T>): Promise<T> => {
      try {
        return await fn();
      } catch (err) {
        if (err instanceof ApiHttpError && err.status === 401) {
          const refreshed = await refreshSession();
          if (!refreshed) throw err;
          return await fn();
        }
        throw err;
      }
    },
    [refreshSession]
  );

  useEffect(() => {
    let active = true;
    const params = {
      page,
      pageSize: PAGE_SIZE,
      targetingMode: targetingFilter === "all" ? undefined : targetingFilter,
    };

    const run = async () => {
      try {
        const result = await withRefresh(() => apiServices.search.listHistory(params));
        if (!active) return;
        setHistoryData(result);
        setError(null);
      } catch (err) {
        if (!active) return;
        setError(
          err instanceof Error ? err.message : t.search.history.errorTitle
        );
      } finally {
        if (active) setLoadedHistoryKey(historyKey);
      }
    };

    void run();
    return () => {
      active = false;
    };
  }, [historyKey, page, t.search.history.errorTitle, targetingFilter, withRefresh]);

  useEffect(() => {
    if (!activeDetailId) return;
    let active = true;

    const run = async () => {
      try {
        const result = await withRefresh(() =>
          apiServices.search.getResults(activeDetailId, {
            page: 1,
            pageSize: 50,
            opportunity: opportunityFilter || undefined,
          })
        );
        if (!active) return;
        setResultsData(result);
        setDetailError(null);
      } catch (err) {
        if (!active) return;
        setResultsData(null);
        setDetailError(
          err instanceof Error ? err.message : t.search.history.detailsError
        );
      } finally {
        if (active) setLoadedDetailKey(detailKey);
      }
    };

    void run();
    return () => {
      active = false;
    };
  }, [activeDetailId, detailKey, opportunityFilter, t.search.history.detailsError, withRefresh]);

  const handleReloadHistory = useCallback(() => {
    setError(null);
    setHistoryReloadToken((prev) => prev + 1);
  }, []);

  const handleReloadDetail = useCallback(() => {
    setDetailError(null);
    setDetailReloadToken((prev) => prev + 1);
  }, []);

  const handleOpenDetail = (id: string) => {
    setSelectedId(id);
    setOpportunityFilter("");
    setActionMessage(null);
    setDetailError(null);
    router.replace(`/search-history?id=${encodeURIComponent(id)}`, { scroll: false });
  };

  const handleCloseDetail = () => {
    setSelectedId(null);
    setResultsData(null);
    setDetailError(null);
    setActionMessage(null);
    router.replace("/search-history", { scroll: false });
  };

  const handleRunDiscovery = async () => {
    if (!activeDetailId) return;
    setIsRunning(true);
    setActionMessage(null);
    try {
      const updated = await withRefresh(() =>
        apiServices.search.runSearch(activeDetailId, {
          analyze_websites: true,
          max_businesses: 20,
          max_website_checks: 5,
        })
      );
      setActionMessage({
        kind: updated.status === "failed" ? "err" : "ok",
        text:
          updated.status_message ||
          (locale === "hi"
            ? "डेटा प्रोवाइडर विश्लेषण पूर्ण हुआ।"
            : "Provider analysis completed."),
      });
      setDetailReloadToken((prev) => prev + 1);
      setHistoryReloadToken((prev) => prev + 1);
    } catch (err) {
      setActionMessage({
        kind: "err",
        text: err instanceof Error ? err.message : t.errors.genericDesc,
      });
    } finally {
      setIsRunning(false);
    }
  };

  const handleGenerateReport = async () => {
    if (!activeDetailId) return;
    setIsGeneratingReport(true);
    setActionMessage(null);
    try {
      const report = await withRefresh(() =>
        apiServices.reports.createReport({
          search_id: activeDetailId,
          language: locale,
        })
      );
      setActionMessage({
        kind: "ok",
        text:
          locale === "hi"
            ? `PDF रिपोर्ट तैयार है: ${report.title}`
            : `PDF report generated: ${report.title}. Download from Reports.`,
      });
    } catch (err) {
      setActionMessage({
        kind: "err",
        text: err instanceof Error ? err.message : t.errors.genericDesc,
      });
    } finally {
      setIsGeneratingReport(false);
    }
  };

  const handleSaveToCrm = async (comp: CompetitorRecord) => {
    setSavingCompId(comp.id);
    setActionMessage(null);
    try {
      await withRefresh(() =>
        apiServices.crm.createLead({
          competitor_id: comp.id,
          business_name: comp.business_name,
          phone: comp.phone,
          email: comp.email,
          address: comp.address,
          website: comp.website_url,
          status: "new_lead",
        })
      );
      setSavedCompIds((prev) => ({ ...prev, [comp.id]: true }));
      setActionMessage({
        kind: "ok",
        text:
          locale === "hi"
            ? `"${comp.business_name}" CRM में सहेजा गया।`
            : `Saved "${comp.business_name}" to CRM.`,
      });
    } catch (err) {
      if (err instanceof ApiHttpError && err.status === 409) {
        setSavedCompIds((prev) => ({ ...prev, [comp.id]: true }));
        setActionMessage({
          kind: "ok",
          text:
            locale === "hi"
              ? "यह व्यवसाय पहले से CRM में मौजूद है।"
              : "This business is already saved in your CRM.",
        });
      } else {
        setActionMessage({
          kind: "err",
          text: err instanceof Error ? err.message : t.errors.genericDesc,
        });
      }
    } finally {
      setSavingCompId(null);
    }
  };

  const filterButtons: Array<{ id: TargetingScopeType | "all"; label: string }> = [
    { id: "all", label: t.search.history.filterAll },
    { id: "radius", label: t.search.history.filterRadius },
    { id: "administrative", label: t.search.history.filterAdmin },
  ];

  const detailRecord = resultsData?.search ?? null;

  return (
    <div className="space-y-6">
      <PageHeader
        title={t.modules.searchHistory.title}
        subtitle={t.modules.searchHistory.subtitle}
        badge={
          historyData ? (
            <Badge variant="outline">
              {t.search.history.totalLabel}: {historyData.total}
            </Badge>
          ) : null
        }
        actions={
          <Button asChild>
            <Link href="/new-search">
              <Plus className="h-4 w-4" aria-hidden="true" />
              <span>{t.common.startNewSearch}</span>
            </Link>
          </Button>
        }
      />

      {/* Filter bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-lg border border-border bg-card p-1">
          {filterButtons.map((btn) => (
            <button
              key={btn.id}
              type="button"
              onClick={() => {
                setTargetingFilter(btn.id);
                setPage(1);
              }}
              aria-pressed={targetingFilter === btn.id}
              className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                targetingFilter === btn.id
                  ? "bg-primary text-primary-foreground shadow-xs"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              {btn.label}
            </button>
          ))}
        </div>

        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={handleReloadHistory}
          disabled={isLoading}
        >
          {t.common.retry}
        </Button>
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Paginated list */}
        <div className={activeDetailId ? "lg:col-span-5" : "lg:col-span-12"}>
          <Card>
            <CardContent className="p-0">
              {isLoading ? (
                <div className="space-y-3 p-5">
                  <Skeleton className="h-14 w-full" />
                  <Skeleton className="h-14 w-full" />
                  <Skeleton className="h-14 w-full" />
                </div>
              ) : error ? (
                <div className="p-5">
                  <ErrorState
                    title={t.search.history.errorTitle}
                    description={error}
                    onRetry={handleReloadHistory}
                    retryLabel={t.common.retry}
                  />
                </div>
              ) : !historyData || historyData.items.length === 0 ? (
                <div className="p-6">
                  <EmptyState
                    icon={History}
                    title={t.modules.searchHistory.emptyTitle}
                    description={t.modules.searchHistory.emptyDesc}
                    action={
                      <Button asChild>
                        <Link href="/new-search">{t.common.startNewSearch}</Link>
                      </Button>
                    }
                  />
                </div>
              ) : (
                <>
                  <ul className="divide-y divide-border">
                    {historyData.items.map((item) => {
                      const isSelected = activeDetailId === item.id;
                      const ModeIcon =
                        item.targeting_mode === "radius" ? CircleDot : Map;
                      return (
                        <li
                          key={item.id}
                          className={`flex flex-col gap-3 px-5 py-4 transition-colors sm:flex-row sm:items-center sm:justify-between ${
                            isSelected ? "bg-accent-soft/70" : "hover:bg-muted/40"
                          }`}
                        >
                          <div className="min-w-0 space-y-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="truncate text-sm font-semibold text-foreground">
                                {item.keyword}
                              </span>
                              <Badge variant="secondary" className="uppercase">
                                {item.business_type}
                              </Badge>
                              <Badge
                                variant={
                                  item.status === "completed"
                                    ? "success"
                                    : item.status === "failed"
                                      ? "destructive"
                                      : "warning"
                                }
                                className="capitalize"
                              >
                                {item.status}
                              </Badge>
                            </div>
                            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
                              <span className="inline-flex items-center gap-1">
                                <ModeIcon className="h-3.5 w-3.5" aria-hidden="true" />
                                {item.targeting_mode === "radius" && item.radius_km !== null
                                  ? `${item.radius_km} ${t.common.km}`
                                  : item.location
                                    ? `${item.location.name} (${item.location.location_type})`
                                    : t.search.scopeAdministrative}
                              </span>
                              <span>{item.competitors_count} {locale === "hi" ? "व्यवसाय" : "businesses"}</span>
                              <span>{formatTimestamp(item.created_at, locale)}</span>
                            </div>
                          </div>

                          <Button
                            type="button"
                            variant={isSelected ? "default" : "outline"}
                            size="sm"
                            onClick={() => handleOpenDetail(item.id)}
                            className="shrink-0"
                          >
                            <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>{t.search.history.viewDetails}</span>
                          </Button>
                        </li>
                      );
                    })}
                  </ul>

                  {historyData.total_pages > 1 ? (
                    <div className="flex items-center justify-between border-t border-border px-5 py-3 text-xs text-muted-foreground">
                      <span>
                        {t.search.history.pageLabel} {historyData.page} /{" "}
                        {historyData.total_pages} ({historyData.total})
                      </span>
                      <div className="flex items-center gap-2">
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          disabled={page <= 1}
                          onClick={() => setPage((p) => Math.max(1, p - 1))}
                        >
                          <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>{t.search.history.previous}</span>
                        </Button>
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          disabled={page >= historyData.total_pages}
                          onClick={() =>
                            setPage((p) =>
                              Math.min(historyData.total_pages, p + 1)
                            )
                          }
                        >
                          <span>{t.search.history.next}</span>
                          <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                        </Button>
                      </div>
                    </div>
                  ) : null}
                </>
              )}
            </CardContent>
          </Card>
        </div>

        {/* Full results detail panel loaded via GET /api/v1/search/{search_id}/results */}
        {activeDetailId ? (
          <div className="lg:col-span-7">
            <Card className="sticky top-20">
              <CardHeader className="flex flex-row items-start justify-between gap-2 space-y-0">
                <div className="min-w-0">
                  <CardTitle>{t.search.history.detailsTitle}</CardTitle>
                  <CardDescription className="mt-1 break-all font-mono text-[11px]">
                    {activeDetailId}
                  </CardDescription>
                </div>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  onClick={handleCloseDetail}
                  aria-label={t.search.history.closeDetails}
                >
                  <X className="h-4 w-4" aria-hidden="true" />
                </Button>
              </CardHeader>

              <CardContent className="space-y-4">
                {isDetailLoading ? (
                  <div className="flex items-center gap-2 py-8 text-xs text-muted-foreground">
                    <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
                    <span>{t.search.history.detailsLoading}</span>
                  </div>
                ) : detailError ? (
                  <ErrorState
                    title={t.search.history.detailsError}
                    description={detailError}
                    onRetry={handleReloadDetail}
                    retryLabel={t.common.retry}
                  />
                ) : detailRecord && resultsData ? (
                  <>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge variant="default">{detailRecord.keyword}</Badge>
                        <Badge
                          variant={
                            detailRecord.status === "completed"
                              ? "success"
                              : detailRecord.status === "failed"
                                ? "destructive"
                                : "warning"
                          }
                          className="capitalize"
                        >
                          {detailRecord.status}
                        </Badge>
                        <Badge variant="outline" className="capitalize">
                          {t.search.summaryProvider}: {detailRecord.provider_status}
                        </Badge>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        <Button
                          type="button"
                          size="sm"
                          onClick={handleRunDiscovery}
                          disabled={isRunning}
                        >
                          {isRunning ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                          ) : (
                            <Play className="h-3.5 w-3.5" aria-hidden="true" />
                          )}
                          <span>{locale === "hi" ? "विश्लेषण चलाएँ" : "Run Discovery"}</span>
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          onClick={handleGenerateReport}
                          disabled={isGeneratingReport}
                        >
                          {isGeneratingReport ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                          ) : (
                            <FileBarChart2 className="h-3.5 w-3.5" aria-hidden="true" />
                          )}
                          <span>{locale === "hi" ? "PDF रिपोर्ट" : "Generate PDF"}</span>
                        </Button>
                      </div>
                    </div>

                    {actionMessage ? (
                      <div
                        role={actionMessage.kind === "err" ? "alert" : "status"}
                        className={`rounded-lg border px-3 py-2 text-xs ${
                          actionMessage.kind === "err"
                            ? "border-red-200 bg-red-50 text-red-900"
                            : "border-emerald-200 bg-emerald-50 text-emerald-900"
                        }`}
                      >
                        {actionMessage.text}
                      </div>
                    ) : null}

                    {/* Search metadata */}
                    <dl className="grid grid-cols-2 gap-3 rounded-lg border border-border bg-muted/30 p-3.5 text-xs sm:grid-cols-3">
                      <div>
                        <dt className="text-[11px] text-muted-foreground">{t.search.summaryMode}</dt>
                        <dd className="font-medium uppercase text-foreground">
                          {detailRecord.business_type}
                          {detailRecord.classified_business_type &&
                          detailRecord.business_type === "auto"
                            ? ` → ${detailRecord.classified_business_type}`
                            : ""}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[11px] text-muted-foreground">{t.search.summaryScope}</dt>
                        <dd className="font-medium capitalize text-foreground">
                          {detailRecord.targeting_mode}
                        </dd>
                      </div>
                      <div>
                        <dt className="text-[11px] text-muted-foreground">{t.search.history.languageLabel}</dt>
                        <dd className="font-medium uppercase text-foreground">{detailRecord.language}</dd>
                      </div>
                      {detailRecord.targeting_mode === "radius" &&
                      detailRecord.latitude !== null &&
                      detailRecord.longitude !== null &&
                      detailRecord.radius_km !== null ? (
                        <>
                          <div>
                            <dt className="text-[11px] text-muted-foreground">{t.search.summaryRadius}</dt>
                            <dd className="font-semibold text-foreground tabular-nums">
                              {detailRecord.radius_km} {t.common.km}
                            </dd>
                          </div>
                          <div className="col-span-2">
                            <dt className="text-[11px] text-muted-foreground">{t.search.summaryCenter}</dt>
                            <dd className="font-mono text-[11px] font-medium text-foreground">
                              {formatCoordinate(detailRecord.latitude)}, {formatCoordinate(detailRecord.longitude)}
                            </dd>
                          </div>
                        </>
                      ) : detailRecord.location ? (
                        <div className="col-span-3">
                          <dt className="text-[11px] text-muted-foreground">{t.search.summaryLocation}</dt>
                          <dd className="font-semibold text-foreground">
                            {detailRecord.location.name} ({detailRecord.location.location_type})
                          </dd>
                        </div>
                      ) : null}
                    </dl>

                    {/* Market Demand Estimates */}
                    <div className="space-y-2">
                      <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                        {locale === "hi" ? "बाजार मांग अनुमान" : "Market Demand Estimates"}
                      </h3>
                      {resultsData.metrics.length > 0 ? (
                        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                          {resultsData.metrics.map((m) => (
                            <div
                              key={m.id}
                              className="rounded-lg border border-border bg-card p-3 text-xs"
                            >
                              <div className="flex items-center justify-between gap-2">
                                <span className="font-semibold text-primary">{m.provider}</span>
                                <Badge variant="outline" className="capitalize">
                                  {m.confidence}
                                </Badge>
                              </div>
                              <div className="mt-2 space-y-1">
                                <div className="flex justify-between">
                                  <span className="text-muted-foreground">
                                    {locale === "hi" ? "मासिक खोज मात्रा" : "Est. Search Volume"}
                                  </span>
                                  <span className="font-semibold tabular-nums">
                                    {m.search_volume_min !== null && m.search_volume_max !== null
                                      ? `${m.search_volume_min.toLocaleString("en-IN")}–${m.search_volume_max.toLocaleString("en-IN")}`
                                      : "—"}
                                  </span>
                                </div>
                                <div className="flex justify-between">
                                  <span className="text-muted-foreground">
                                    {locale === "hi" ? "अनुमानित वेबसाइट मांग" : "Est. Website Demand"}
                                  </span>
                                  <span className="font-semibold tabular-nums">
                                    {m.website_demand_min !== null && m.website_demand_max !== null
                                      ? `${m.website_demand_min.toLocaleString("en-IN")}–${m.website_demand_max.toLocaleString("en-IN")}`
                                      : "—"}
                                  </span>
                                </div>
                                <div className="flex justify-between border-t border-border/60 pt-1 text-[10px]">
                                  <span className="text-muted-foreground">
                                    {locale === "hi" ? "मालिक की खरीद मंशा" : "Verified Owner Intent"}
                                  </span>
                                  <span className="font-medium text-muted-foreground">
                                    {locale === "hi" ? "असत्यापित" : "Not verified"}
                                  </span>
                                </div>
                              </div>
                            </div>
                          ))}
                        </div>
                      ) : (
                        <div className="flex items-start gap-2 rounded-lg border border-blue-200 bg-accent-soft p-3 text-xs text-slate-800">
                          <Info className="mt-0.5 h-4 w-4 shrink-0 text-accent" aria-hidden="true" />
                          <div className="space-y-1">
                            <p className="font-semibold text-primary">
                              {detailRecord.keyword_provider_message ||
                                (locale === "hi"
                                  ? "कीवर्ड वॉल्यूम प्रदाता कॉन्फ़िगर नहीं है"
                                  : "Keyword volume provider not configured")}
                            </p>
                            <p className="text-[11px] leading-relaxed text-slate-700">
                              {locale === "hi"
                                ? "अनुमानित मासिक खोज मात्रा और अनुमानित वेबसाइट मांग केवल सत्यापित डेटा प्रोवाइडर (DataForSEO) से ही दिखाई जाती है। कोई भी मान मनगढ़ंत नहीं बनाया जाता।"
                                : "Estimated Monthly Search Volume and Estimated Website Demand require verified keyword provider data (DataForSEO). No values are fabricated."}
                            </p>
                          </div>
                        </div>
                      )}
                    </div>

                    {/* Discovered Businesses & Opportunity Filter */}
                    <div className="space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                          {locale === "hi"
                            ? `खोजे गए व्यवसाय (${resultsData.competitors_total})`
                            : `Discovered Businesses (${resultsData.competitors_total})`}
                        </h3>
                        <select
                          aria-label="Filter by opportunity classification"
                          value={opportunityFilter}
                          onChange={(e) => setOpportunityFilter(e.target.value)}
                          className="h-8 rounded-md border border-border bg-card px-2 text-xs text-foreground"
                        >
                          {OPPORTUNITY_FILTERS.map((opt) => (
                            <option key={opt || "all"} value={opt}>
                              {opt || (locale === "hi" ? "सभी अवसर" : "All opportunities")}
                            </option>
                          ))}
                        </select>
                      </div>

                      {resultsData.competitors.length === 0 ? (
                        <div className={`rounded-lg border border-dashed p-4 text-center text-xs ${
                          detailRecord.status === "failed"
                            ? "border-red-200 bg-red-50 text-red-900"
                            : "border-border text-muted-foreground"
                        }`}>
                          {detailRecord.discovery_provider_message
                            ? detailRecord.discovery_provider_message
                            : detailRecord.status === "failed"
                              ? locale === "hi"
                                ? "व्यवसाय खोज विफल रही। कृपया 'विश्लेषण चलाएँ' पर क्लिक कर पुनः प्रयास करें।"
                                : "Business discovery failed. Click 'Run Discovery' to retry."
                              : locale === "hi"
                                ? "अभी कोई व्यवसाय परिणाम नहीं मिला। 'विश्लेषण चलाएँ' पर क्लिक करें।"
                                : "No matching businesses found yet. Click 'Run Discovery' to query OpenStreetMap."}
                        </div>
                      ) : (
                        <div className="max-h-[420px] space-y-2 overflow-y-auto pr-1">
                          {resultsData.competitors.map((comp) => {
                            const isSaved = Boolean(savedCompIds[comp.id]);
                            return (
                              <div
                                key={comp.id}
                                className="rounded-lg border border-border bg-card p-3 text-xs"
                              >
                                <div className="flex flex-wrap items-start justify-between gap-2">
                                  <div className="min-w-0">
                                    <div className="font-semibold text-foreground">
                                      {comp.business_name}
                                    </div>
                                    <div className="mt-0.5 text-[11px] text-muted-foreground">
                                      {[
                                        comp.category,
                                        comp.address || comp.city,
                                        comp.city && comp.address && !comp.address.toLowerCase().includes(comp.city.toLowerCase())
                                          ? comp.city
                                          : null,
                                        comp.source,
                                      ]
                                        .filter(Boolean)
                                        .join(" · ")}
                                    </div>
                                  </div>
                                  <Button
                                    type="button"
                                    size="sm"
                                    variant={isSaved ? "secondary" : "outline"}
                                    disabled={savingCompId === comp.id || isSaved}
                                    onClick={() => handleSaveToCrm(comp)}
                                    className="h-7 shrink-0 text-[11px]"
                                  >
                                    {isSaved ? (
                                      <>
                                        <Check className="h-3 w-3" aria-hidden="true" />
                                        <span>{locale === "hi" ? "सहेजा गया" : "Saved"}</span>
                                      </>
                                    ) : savingCompId === comp.id ? (
                                      <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
                                    ) : (
                                      <>
                                        <BookmarkPlus className="h-3 w-3" aria-hidden="true" />
                                        <span>{locale === "hi" ? "CRM में सहेजें" : "Save to CRM"}</span>
                                      </>
                                    )}
                                  </Button>
                                </div>

                                <div className="mt-2 flex flex-wrap gap-1.5">
                                  <Badge variant="outline" className="text-[10px]">
                                    {comp.website_status_label}
                                  </Badge>
                                  <Badge
                                    variant={
                                      comp.opportunity_classification ===
                                        "Website Missing in Available Data" ||
                                      comp.opportunity_classification ===
                                        "Website Opportunity High"
                                        ? "warning"
                                        : "secondary"
                                    }
                                    className="text-[10px]"
                                  >
                                    {comp.opportunity_classification}
                                  </Badge>
                                  {comp.website_url ? (
                                    <a
                                      href={comp.website_url}
                                      target="_blank"
                                      rel="noreferrer"
                                      className="inline-flex items-center gap-1 text-[10px] font-medium text-accent hover:underline"
                                    >
                                      <span>Website</span>
                                      <ExternalLink className="h-2.5 w-2.5" aria-hidden="true" />
                                    </a>
                                  ) : null}
                                </div>

                                {comp.phone || comp.email ? (
                                  <div className="mt-1.5 flex flex-wrap gap-x-3 text-[11px] text-muted-foreground">
                                    {comp.phone ? <span>{comp.phone}</span> : null}
                                    {comp.email ? <span>{comp.email}</span> : null}
                                  </div>
                                ) : null}

                                {comp.website_analysis?.issues &&
                                comp.website_analysis.issues.length > 0 ? (
                                  <div className="mt-2 rounded-md border border-border/70 bg-muted/30 px-2.5 py-2 text-[11px]">
                                    <div className="font-semibold text-foreground">
                                      {locale === "hi" ? "जांच साक्ष्य / कारण:" : "Inspection evidence:"}
                                    </div>
                                    <ul className="mt-1 list-disc space-y-0.5 pl-4 text-muted-foreground">
                                      {comp.website_analysis.issues.map((reason) => (
                                        <li key={reason}>{reason}</li>
                                      ))}
                                    </ul>
                                    <p className="mt-1 text-[10px] italic text-muted-foreground">
                                      {locale === "hi"
                                        ? "नोट: तकनीकी वेबसाइट अवसर का अर्थ यह नहीं है कि मालिक ने वेबसाइट की मांग की है।"
                                        : "Note: Technical opportunity signals do not confirm owner buying intent."}
                                    </p>
                                  </div>
                                ) : null}
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  </>
                ) : null}
              </CardContent>
            </Card>
          </div>
        ) : null}
      </div>
    </div>
  );
}
