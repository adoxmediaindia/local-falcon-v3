"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  BookmarkPlus,
  Check,
  ExternalLink,
  Loader2,
  RefreshCw,
  Target,
} from "lucide-react";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { PageHeader } from "@/components/layout/page-header";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useLanguage } from "@/hooks/use-language";
import { ApiHttpError } from "@/lib/api-client";
import {
  apiServices,
  type CompetitorRecord,
  type PaginatedResponse,
} from "@/services/api";

const CLASSIFICATIONS = [
  "",
  "Website Missing in Available Data",
  "Website Improvement Required",
  "Website Opportunity High",
  "Website Opportunity Low",
  "Not Verified",
] as const;

export function OpportunitiesView() {
  const { locale, t } = useLanguage();
  const { refreshSession } = useAuth();
  const [data, setData] = useState<PaginatedResponse<CompetitorRecord> | null>(null);
  const [classification, setClassification] = useState("");
  const [query, setQuery] = useState("");
  const [reloadToken, setReloadToken] = useState(0);
  const [loadedKey, setLoadedKey] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [savedIds, setSavedIds] = useState<Record<string, boolean>>({});
  const [savingId, setSavingId] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const requestKey = `${classification}:${query}:${reloadToken}`;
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
        const res = await withRefresh(() =>
          apiServices.intelligence.listOpportunities({
            page: 1,
            pageSize: 30,
            classification: classification || undefined,
            q: query.trim() || undefined,
          })
        );
        if (!active) return;
        setData(res);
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
  }, [classification, query, requestKey, t.errors.genericDesc, withRefresh]);

  const handleSave = async (item: CompetitorRecord) => {
    setSavingId(item.id);
    setNotice(null);
    try {
      await withRefresh(() =>
        apiServices.crm.createLead({
          competitor_id: item.id,
          business_name: item.business_name,
          phone: item.phone,
          email: item.email,
          address: item.address,
          website: item.website_url,
          status: "new_lead",
        })
      );
      setSavedIds((prev) => ({ ...prev, [item.id]: true }));
      setNotice(`Saved "${item.business_name}" to CRM.`);
    } catch (err) {
      if (err instanceof ApiHttpError && err.status === 409) {
        setSavedIds((prev) => ({ ...prev, [item.id]: true }));
        setNotice(`"${item.business_name}" is already in your CRM.`);
      } else {
        setNotice(err instanceof Error ? err.message : t.errors.genericDesc);
      }
    } finally {
      setSavingId(null);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={t.modules.opportunities.title}
        subtitle={t.modules.opportunities.subtitle}
        badge={data ? <Badge variant="outline">{data.total}</Badge> : null}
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

      <div className="flex flex-wrap items-center gap-3">
        <Input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={locale === "hi" ? "व्यवसाय का नाम खोजें…" : "Search business name…"}
          className="max-w-xs"
        />
        <select
          aria-label="Filter by opportunity classification"
          value={classification}
          onChange={(e) => setClassification(e.target.value)}
          className="h-9 rounded-lg border border-border bg-card px-3 text-xs text-foreground"
        >
          {CLASSIFICATIONS.map((c) => (
            <option key={c || "all"} value={c}>
              {c || (locale === "hi" ? "सभी अवसर" : "All classifications")}
            </option>
          ))}
        </select>
      </div>

      {notice ? (
        <div role="status" className="rounded-lg border border-blue-200 bg-accent-soft px-3.5 py-2 text-xs text-primary">
          {notice}
        </div>
      ) : null}

      <Card>
        <CardContent className="p-0">
          {isLoading ? (
            <div className="space-y-3 p-5">
              <Skeleton className="h-16 w-full" />
              <Skeleton className="h-16 w-full" />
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
          ) : !data || data.items.length === 0 ? (
            <div className="p-6">
              <EmptyState
                icon={Target}
                title={t.modules.opportunities.emptyTitle}
                description={t.modules.opportunities.emptyDesc}
                action={
                  <Button asChild>
                    <Link href="/new-search">{t.common.startNewSearch}</Link>
                  </Button>
                }
              />
            </div>
          ) : (
            <ul className="divide-y divide-border">
              {data.items.map((item) => {
                const isSaved = Boolean(savedIds[item.id]);
                return (
                  <li
                    key={item.id}
                    className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold text-sm text-foreground">
                          {item.business_name}
                        </span>
                        <Badge variant="outline" className="text-[11px]">
                          {item.website_status_label}
                        </Badge>
                        <Badge
                          variant={
                            item.opportunity_classification ===
                              "Website Missing in Available Data" ||
                            item.opportunity_classification === "Website Opportunity High"
                              ? "warning"
                              : "secondary"
                          }
                          className="text-[11px]"
                        >
                          {item.opportunity_classification}
                        </Badge>
                      </div>
                      <p className="text-xs text-muted-foreground">
                        {[item.category, item.city ?? item.address, item.phone, item.source]
                          .filter(Boolean)
                          .join(" · ")}
                      </p>
                      {item.website_url ? (
                        <a
                          href={item.website_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline"
                        >
                          <span>{item.website_url}</span>
                          <ExternalLink className="h-3 w-3" aria-hidden="true" />
                        </a>
                      ) : null}
                      {item.website_analysis?.issues && item.website_analysis.issues.length > 0 ? (
                        <div className="pt-1 text-[11px] text-muted-foreground">
                          <span className="font-medium text-foreground">
                            {locale === "hi" ? "कारण: " : "Evidence: "}
                          </span>
                          {item.website_analysis.issues.join(" · ")}
                        </div>
                      ) : null}
                    </div>
                    <Button
                      type="button"
                      size="sm"
                      variant={isSaved ? "secondary" : "outline"}
                      disabled={savingId === item.id || isSaved}
                      onClick={() => handleSave(item)}
                      className="shrink-0"
                    >
                      {isSaved ? (
                        <>
                          <Check className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>{locale === "hi" ? "सहेजा गया" : "Saved"}</span>
                        </>
                      ) : savingId === item.id ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                      ) : (
                        <>
                          <BookmarkPlus className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>{locale === "hi" ? "CRM में सहेजें" : "Save to CRM"}</span>
                        </>
                      )}
                    </Button>
                  </li>
                );
              })}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
