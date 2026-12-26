"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Download, FileBarChart2, Loader2, Plus, RefreshCw } from "lucide-react";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { PageHeader } from "@/components/layout/page-header";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useLanguage } from "@/hooks/use-language";
import { ApiHttpError } from "@/lib/api-client";
import {
  apiServices,
  type ReportApiRecord,
  type SearchRecordResponse,
} from "@/services/api";

export function ReportsView() {
  const { locale, t } = useLanguage();
  const { refreshSession } = useAuth();

  const [reports, setReports] = useState<ReportApiRecord[]>([]);
  const [searches, setSearches] = useState<SearchRecordResponse[]>([]);
  const [selectedSearchId, setSelectedSearchId] = useState("");
  const [reportLang, setReportLang] = useState<"en" | "hi">(locale);
  const [reloadToken, setReloadToken] = useState(0);
  const [loadedKey, setLoadedKey] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isGenerating, setIsGenerating] = useState(false);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const requestKey = `${reloadToken}`;
  const isLoading = loadedKey !== requestKey;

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
    const load = async () => {
      try {
        const [repRes, searchRes] = await Promise.all([
          withRefresh(() => apiServices.reports.listReports()),
          withRefresh(() => apiServices.search.listHistory({ page: 1, pageSize: 50 })),
        ]);
        if (!active) return;
        setReports(repRes.items);
        setSearches(searchRes.items);
        setSelectedSearchId((prev) => prev || searchRes.items[0]?.id || "");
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
  }, [requestKey, t.errors.genericDesc, withRefresh]);

  const handleGenerate = async () => {
    if (!selectedSearchId) return;
    setIsGenerating(true);
    setNotice(null);
    try {
      const created = await withRefresh(() =>
        apiServices.reports.createReport({
          search_id: selectedSearchId,
          language: reportLang,
        })
      );
      setNotice(`Generated "${created.title}".`);
      setReloadToken((n) => n + 1);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : t.errors.genericDesc);
    } finally {
      setIsGenerating(false);
    }
  };

  const handleDownload = async (report: ReportApiRecord) => {
    setDownloadingId(report.id);
    setNotice(null);
    try {
      const { blob, filename } = await apiServices.reports.downloadReport(report.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename ?? `local-falcon-report-${report.id}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : t.errors.genericDesc);
    } finally {
      setDownloadingId(null);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={t.modules.reports.title}
        subtitle={t.modules.reports.subtitle}
        badge={<Badge variant="outline">{reports.length}</Badge>}
        actions={
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => setReloadToken((n) => n + 1)}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isLoading ? "animate-spin" : ""}`} aria-hidden="true" />
            <span>{t.common.retry}</span>
          </Button>
        }
      />

      {/* Generate report panel */}
      <Card>
        <CardHeader>
          <CardTitle className="text-sm">
            {locale === "hi" ? "नई PDF रिपोर्ट बनाएँ" : "Generate Branded PDF Report"}
          </CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap items-center gap-3">
          <select
            aria-label="Select search for report"
            value={selectedSearchId}
            onChange={(e) => setSelectedSearchId(e.target.value)}
            className="h-9 min-w-[240px] flex-1 rounded-lg border border-border bg-card px-3 text-xs text-foreground"
            disabled={searches.length === 0}
          >
            {searches.length === 0 ? (
              <option value="">No searches available</option>
            ) : (
              searches.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.keyword} ({s.targeting_mode === "radius" ? `${s.radius_km} km` : s.location?.name ?? "admin"})
                </option>
              ))
            )}
          </select>

          <select
            aria-label="Select report language"
            value={reportLang}
            onChange={(e) => setReportLang(e.target.value === "hi" ? "hi" : "en")}
            className="h-9 rounded-lg border border-border bg-card px-3 text-xs text-foreground"
          >
            <option value="en">English (EN)</option>
            <option value="hi">Hindi (HI)</option>
          </select>

          <Button
            type="button"
            size="sm"
            disabled={!selectedSearchId || isGenerating}
            onClick={handleGenerate}
          >
            {isGenerating ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <Plus className="h-4 w-4" aria-hidden="true" />
            )}
            <span>{locale === "hi" ? "PDF बनाएँ" : "Generate PDF"}</span>
          </Button>
        </CardContent>
      </Card>

      {notice ? (
        <div role="status" className="rounded-lg border border-blue-200 bg-accent-soft px-3.5 py-2 text-xs text-primary">
          {notice}
        </div>
      ) : null}

      <Card>
        <CardContent className="p-0">
          {isLoading ? (
            <div className="space-y-3 p-5">
              <Skeleton className="h-14 w-full" />
              <Skeleton className="h-14 w-full" />
            </div>
          ) : error ? (
            <div className="p-5">
              <ErrorState
                title={t.errors.genericTitle}
                description={error}
                onRetry={() => setReloadToken((n) => n + 1)}
                retryLabel={t.common.retry}
              />
            </div>
          ) : reports.length === 0 ? (
            <div className="p-6">
              <EmptyState
                icon={FileBarChart2}
                title={t.modules.reports.emptyTitle}
                description={t.modules.reports.emptyDesc}
              />
            </div>
          ) : (
            <ul className="divide-y divide-border">
              {reports.map((report) => (
                <li
                  key={report.id}
                  className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-sm text-foreground">
                        {report.title}
                      </span>
                      <Badge variant="outline" className="uppercase text-[10px]">
                        {report.language}
                      </Badge>
                      <Badge variant="success" className="capitalize text-[10px]">
                        {report.status}
                      </Badge>
                    </div>
                    <p className="text-xs text-muted-foreground">
                      {new Date(report.created_at).toLocaleString()} · {report.report_format.toUpperCase()}
                    </p>
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={downloadingId === report.id}
                    onClick={() => handleDownload(report)}
                  >
                    {downloadingId === report.id ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                    ) : (
                      <Download className="h-3.5 w-3.5" aria-hidden="true" />
                    )}
                    <span>{locale === "hi" ? "डाउनलोड PDF" : "Download PDF"}</span>
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
