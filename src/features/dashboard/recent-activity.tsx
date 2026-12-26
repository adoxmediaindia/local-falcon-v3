"use client";

import React from "react";
import Link from "next/link";
import { ArrowRight, CalendarClock, History } from "lucide-react";
import { EmptyState } from "@/components/common/empty-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useLanguage } from "@/hooks/use-language";
import type { SearchRecordResponse, UpcomingFollowUp } from "@/services/api";

interface RecentActivityProps {
  recentSearches?: SearchRecordResponse[];
  upcomingFollowUps?: UpcomingFollowUp[];
}

export function RecentActivity({
  recentSearches = [],
  upcomingFollowUps = [],
}: RecentActivityProps) {
  const { locale, t } = useLanguage();

  const fmtDate = (iso: string | null) => {
    if (!iso) return "—";
    try {
      return new Intl.DateTimeFormat(locale === "hi" ? "hi-IN" : "en-IN", {
        dateStyle: "medium",
      }).format(new Date(iso));
    } catch {
      return iso;
    }
  };

  return (
    <section className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader className="flex flex-row items-center justify-between gap-2">
          <div>
            <CardTitle>{t.dashboard.recent.searchesTitle}</CardTitle>
            <CardDescription>{t.dashboard.recent.searchesDesc}</CardDescription>
          </div>
          {recentSearches.length > 0 ? (
            <Button asChild variant="outline" size="sm">
              <Link href="/search-history">{locale === "hi" ? "सभी देखें" : "View all"}</Link>
            </Button>
          ) : null}
        </CardHeader>
        <CardContent>
          {recentSearches.length === 0 ? (
            <EmptyState
              compact
              icon={History}
              title={t.dashboard.recent.searchesEmptyTitle}
              description={t.dashboard.recent.searchesEmptyDesc}
              action={
                <Button asChild size="sm">
                  <Link href="/new-search">
                    <span>{t.common.startNewSearch}</span>
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Link>
                </Button>
              }
            />
          ) : (
            <ul className="divide-y divide-border">
              {recentSearches.map((item) => (
                <li key={item.id} className="flex items-center justify-between gap-3 py-3">
                  <div className="min-w-0">
                    <Link
                      href={`/search-history?id=${encodeURIComponent(item.id)}`}
                      className="truncate text-sm font-medium text-foreground hover:text-accent"
                    >
                      {item.keyword}
                    </Link>
                    <p className="text-xs text-muted-foreground">
                      {item.targeting_mode === "radius" && item.radius_km !== null
                        ? `${item.radius_km} ${t.common.km}`
                        : item.location?.name ?? t.search.scopeAdministrative}{" "}
                      · {fmtDate(item.created_at)}
                    </p>
                  </div>
                  <Badge variant="outline" className="shrink-0 capitalize">
                    {item.status}
                  </Badge>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between gap-2">
          <div>
            <CardTitle>{t.dashboard.recent.followUpsTitle}</CardTitle>
            <CardDescription>{t.dashboard.recent.followUpsDesc}</CardDescription>
          </div>
          {upcomingFollowUps.length > 0 ? (
            <Button asChild variant="outline" size="sm">
              <Link href="/crm">{locale === "hi" ? "CRM खोलें" : "Open CRM"}</Link>
            </Button>
          ) : null}
        </CardHeader>
        <CardContent>
          {upcomingFollowUps.length === 0 ? (
            <EmptyState
              compact
              icon={CalendarClock}
              title={t.dashboard.recent.followUpsEmptyTitle}
              description={t.dashboard.recent.followUpsEmptyDesc}
              action={
                <Button asChild variant="outline" size="sm">
                  <Link href="/crm">
                    <span>{t.nav.crm}</span>
                  </Link>
                </Button>
              }
            />
          ) : (
            <ul className="divide-y divide-border">
              {upcomingFollowUps.map((item) => (
                <li key={item.id} className="flex items-center justify-between gap-3 py-3">
                  <div className="min-w-0">
                    <div className="truncate text-sm font-medium text-foreground">
                      {item.business_name}
                    </div>
                    <p className="text-xs text-muted-foreground">
                      {fmtDate(item.follow_up_date)}
                    </p>
                  </div>
                  <Badge variant="secondary" className="shrink-0 capitalize">
                    {item.status.replaceAll("_", " ")}
                  </Badge>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </section>
  );
}
