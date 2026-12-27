"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { RefreshCw, TrendingUp } from "lucide-react";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { PageHeader } from "@/components/layout/page-header";
import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useLanguage } from "@/hooks/use-language";
import { ApiHttpError } from "@/lib/api-client";
import {
  apiServices,
  type PaginatedResponse,
  type SearchMetricPublic,
} from "@/services/api";

export function MarketDemandView() {
  const { locale, t } = useLanguage();
  const { refreshSession } = useAuth();
  const [data, setData] = useState<PaginatedResponse<SearchMetricPublic> | null>(null);
  const [reloadToken, setReloadToken] = useState(0);
  const [loadedKey, setLoadedKey] = useState("");
  const [error, setError] = useState<string | null>(null);

  const requestKey = `${reloadToken}`;
  const isLoading = loadedKey !== requestKey;

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        let res: PaginatedResponse<SearchMetricPublic>;
        try {
          res = await apiServices.intelligence.listMarketDemand({ page: 1, pageSize: 25 });
        } catch (err) {
          if (err instanceof ApiHttpError && err.status === 401) {
            const refreshed = await refreshSession();
            if (!refreshed) throw err;
            res = await apiServices.intelligence.listMarketDemand({ page: 1, pageSize: 25 });
          } else {
            throw err;
          }
        }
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
  }, [refreshSession, requestKey, t.errors.genericDesc]);

  const handleRefresh = useCallback(() => {
    setError(null);
    setReloadToken((n) => n + 1);
  }, []);

  return (
    <div className="space-y-6">
      <PageHeader
        title={t.modules.marketDemand.title}
        subtitle={t.modules.marketDemand.subtitle}
        badge={data ? <Badge variant="outline">{data.total}</Badge> : null}
        actions={
          <Button type="button" variant="outline" size="sm" onClick={handleRefresh}>
            <RefreshCw className={`h-3.5 w-3.5 ${isLoading ? "animate-spin" : ""}`} aria-hidden="true" />
            <span>{t.common.retry}</span>
          </Button>
        }
      />

      <Card>
        <CardContent className="p-0">
          {isLoading ? (
            <div className="space-y-3 p-5">
              <Skeleton className="h-12 w-full" />
              <Skeleton className="h-12 w-full" />
            </div>
          ) : error ? (
            <div className="p-5">
              <ErrorState
                title={t.errors.genericTitle}
                description={error}
                onRetry={handleRefresh}
                retryLabel={t.common.retry}
              />
            </div>
          ) : !data || data.items.length === 0 ? (
            <div className="p-6">
              <EmptyState
                icon={TrendingUp}
                title={
                  locale === "hi"
                    ? "कीवर्ड वॉल्यूम प्रदाता कॉन्फ़िगर नहीं है"
                    : "Keyword volume provider not configured"
                }
                description={
                  locale === "hi"
                    ? "कोई सत्यापित कीवर्ड खोज मात्रा उपलब्ध नहीं है। DataForSEO क्रेडेंशियल कॉन्फ़िगर होने पर वास्तविक मासिक खोज मात्रा और अनुमानित वेबसाइट मांग यहाँ दिखेंगे।"
                    : "Keyword volume provider not configured. Add DataForSEO credentials in the backend environment to retrieve real monthly search volume and estimated website demand ranges. Values are never fabricated."
                }
                action={
                  <Button asChild>
                    <Link href="/new-search">{t.common.startNewSearch}</Link>
                  </Button>
                }
              />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border bg-muted/40 text-[11px] uppercase tracking-wide text-muted-foreground">
                  <tr>
                    <th className="px-4 py-3">{locale === "hi" ? "कीवर्ड" : "Keyword"}</th>
                    <th className="px-4 py-3">{locale === "hi" ? "मासिक खोज मात्रा" : "Est. Search Volume"}</th>
                    <th className="px-4 py-3">{locale === "hi" ? "अनुमानित वेबसाइट मांग" : "Est. Website Demand"}</th>
                    <th className="px-4 py-3">{locale === "hi" ? "मालिक की मंशा" : "Owner Buying Intent"}</th>
                    <th className="px-4 py-3">{locale === "hi" ? "विश्वसनीयता" : "Confidence"}</th>
                    <th className="px-4 py-3">{locale === "hi" ? "स्रोत" : "Source"}</th>
                    <th className="px-4 py-3">{locale === "hi" ? "अवधि" : "Period"}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {data.items.map((m) => (
                    <tr key={m.id} className="hover:bg-muted/30">
                      <td className="px-4 py-3 font-medium text-foreground">
                        <Link
                          href={`/search-history?id=${encodeURIComponent(m.search_id)}`}
                          className="hover:text-accent"
                        >
                          {m.keyword ?? m.search_id}
                        </Link>
                      </td>
                      <td className="px-4 py-3 tabular-nums">
                        {m.search_volume_min !== null && m.search_volume_max !== null
                          ? `${m.search_volume_min.toLocaleString("en-IN")} – ${m.search_volume_max.toLocaleString("en-IN")}`
                          : "—"}
                      </td>
                      <td className="px-4 py-3 font-semibold tabular-nums text-primary">
                        {m.website_demand_min !== null && m.website_demand_max !== null
                          ? `${m.website_demand_min.toLocaleString("en-IN")} – ${m.website_demand_max.toLocaleString("en-IN")}`
                          : "—"}
                      </td>
                      <td className="px-4 py-3 text-muted-foreground">
                        {locale === "hi" ? "असत्यापित (प्रत्यक्ष पुष्टि आवश्यक)" : "Not verified"}
                      </td>
                      <td className="px-4 py-3">
                        <Badge variant="outline" className="capitalize">{m.confidence}</Badge>
                      </td>
                      <td className="px-4 py-3 text-muted-foreground">{m.provider}</td>
                      <td className="px-4 py-3 text-muted-foreground">{m.source_period ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
