"use client";

import React from "react";
import {
  Bookmark,
  Building2,
  CalendarClock,
  FileBarChart2,
  Globe,
  Search,
  type LucideIcon,
} from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { useLanguage } from "@/hooks/use-language";
import type { KpiMetric } from "@/types/domain";

interface KpiDefinition {
  id: KpiMetric["id"];
  labelKey: keyof ReturnType<typeof useLanguage>["t"]["dashboard"]["kpis"];
  icon: LucideIcon;
}

const KPI_DEFINITIONS: readonly KpiDefinition[] = [
  { id: "totalSearches", labelKey: "totalSearches", icon: Search },
  { id: "businessesDiscovered", labelKey: "businessesDiscovered", icon: Building2 },
  { id: "websiteOpportunities", labelKey: "websiteOpportunities", icon: Globe },
  { id: "savedLeads", labelKey: "savedLeads", icon: Bookmark },
  { id: "pendingFollowUps", labelKey: "pendingFollowUps", icon: CalendarClock },
  { id: "reportsGenerated", labelKey: "reportsGenerated", icon: FileBarChart2 },
];

interface KpiGridProps {
  metrics?: Partial<Record<KpiMetric["id"], number | null>>;
}

export function KpiGrid({ metrics }: KpiGridProps) {
  const { t } = useLanguage();

  return (
    <section
      aria-label="Key performance indicators"
      className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3"
    >
      {KPI_DEFINITIONS.map(({ id, labelKey, icon: Icon }) => {
        const value = metrics?.[id] ?? null;
        const formatted =
          value === null
            ? t.dashboard.kpis.emptyValue
            : new Intl.NumberFormat("en-IN").format(value);

        return (
          <Card key={id} className="transition-colors hover:border-slate-300">
            <CardContent className="flex items-start justify-between gap-4 p-5">
              <div className="min-w-0 space-y-1.5">
                <p className="truncate text-xs font-medium text-muted-foreground">
                  {t.dashboard.kpis[labelKey]}
                </p>
                <div className="text-3xl font-bold tracking-tight text-foreground tabular-nums">
                  {formatted}
                </div>
                <p className="text-[11px] text-muted-foreground">
                  {value === null ? t.dashboard.kpis.emptyHint : ""}
                </p>
              </div>
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-border bg-muted/60 text-primary">
                <Icon className="h-5 w-5" aria-hidden="true" />
              </div>
            </CardContent>
          </Card>
        );
      })}
    </section>
  );
}
