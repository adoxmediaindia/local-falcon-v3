"use client";

import React from "react";
import { BarChart3, TrendingUp } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { EmptyState } from "@/components/common/empty-state";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useLanguage } from "@/hooks/use-language";
import type { ChartBucket } from "@/services/api";

interface ChartsSectionProps {
  searchActivity?: ChartBucket[];
  opportunityBreakdown?: ChartBucket[];
}

export function ChartsSection({
  searchActivity = [],
  opportunityBreakdown = [],
}: ChartsSectionProps) {
  const { t } = useLanguage();
  const hasSearchData = searchActivity.some((b) => b.count > 0);
  const hasOpportunityData = opportunityBreakdown.some((b) => b.count > 0);

  return (
    <section className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>{t.dashboard.charts.searchActivityTitle}</CardTitle>
          <CardDescription>{t.dashboard.charts.searchActivityDesc}</CardDescription>
        </CardHeader>
        <CardContent>
          <div className="relative h-[260px] w-full">
            <div className={`h-full w-full ${hasSearchData ? "" : "opacity-35"}`}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={searchActivity}
                  margin={{ top: 8, right: 12, left: -12, bottom: 4 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#cbd5e1" />
                  <XAxis
                    dataKey="label"
                    tick={{ fontSize: 11, fill: "#64748b" }}
                    stroke="#cbd5e1"
                  />
                  <YAxis
                    tick={{ fontSize: 11, fill: "#64748b" }}
                    stroke="#cbd5e1"
                    allowDecimals={false}
                  />
                  {hasSearchData ? <Tooltip /> : null}
                  <Bar dataKey="count" fill="#0f2547" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            {!hasSearchData ? (
              <div className="absolute inset-0 flex items-center justify-center p-2">
                <EmptyState
                  compact
                  icon={TrendingUp}
                  title={t.dashboard.charts.emptyChartTitle}
                  description={t.dashboard.charts.emptyChartDesc}
                  className="w-full max-w-sm bg-card/95 backdrop-blur-[1px]"
                />
              </div>
            ) : null}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>{t.dashboard.charts.opportunityBreakdownTitle}</CardTitle>
          <CardDescription>
            {t.dashboard.charts.opportunityBreakdownDesc}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="relative h-[260px] w-full">
            <div className={`h-full w-full ${hasOpportunityData ? "" : "opacity-35"}`}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={opportunityBreakdown}
                  margin={{ top: 8, right: 12, left: -12, bottom: 4 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#cbd5e1" />
                  <XAxis
                    dataKey="label"
                    tick={{ fontSize: 10, fill: "#64748b" }}
                    stroke="#cbd5e1"
                  />
                  <YAxis
                    tick={{ fontSize: 11, fill: "#64748b" }}
                    stroke="#cbd5e1"
                    allowDecimals={false}
                  />
                  {hasOpportunityData ? <Tooltip /> : null}
                  <Bar dataKey="count" fill="#1d4ed8" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
            {!hasOpportunityData ? (
              <div className="absolute inset-0 flex items-center justify-center p-2">
                <EmptyState
                  compact
                  icon={BarChart3}
                  title={t.dashboard.charts.emptyChartTitle}
                  description={t.dashboard.charts.emptyChartDesc}
                  className="w-full max-w-sm bg-card/95 backdrop-blur-[1px]"
                />
              </div>
            ) : null}
          </div>
        </CardContent>
      </Card>
    </section>
  );
}
