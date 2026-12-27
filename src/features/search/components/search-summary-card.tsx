"use client";

import React from "react";
import Link from "next/link";
import { ArrowRight, CheckCircle2, Loader2, Play } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useLanguage } from "@/hooks/use-language";
import { formatAreaKm2, formatCoordinate } from "@/lib/geo";
import type { SearchRecordResponse } from "@/services/api";

interface SearchSummaryCardProps {
  record: SearchRecordResponse;
  areaKm2: number | null;
  onRunAnalysis?: () => void;
  isRunning?: boolean;
  runError?: string | null;
}

export function SearchSummaryCard({
  record,
  areaKm2,
  onRunAnalysis,
  isRunning = false,
  runError = null,
}: SearchSummaryCardProps) {
  const { locale, t } = useLanguage();

  const modeLabel =
    record.business_type === "auto"
      ? t.search.modeAuto
      : record.business_type === "b2b"
        ? t.search.modeB2B
        : t.search.modeB2C;

  const scopeLabel =
    record.targeting_mode === "radius"
      ? t.search.scopeRadius
      : `${t.search.scopeAdministrative}${
          record.location ? ` · ${record.location.location_type}` : ""
        }`;

  return (
    <div
      role="status"
      className={`space-y-3 rounded-xl border p-4 ${
        record.status === "failed"
          ? "border-red-200 bg-red-50"
          : "border-blue-200 bg-accent-soft"
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-start gap-2">
          <CheckCircle2
            className={`mt-0.5 h-4 w-4 shrink-0 ${
              record.status === "failed" ? "text-red-700" : "text-accent"
            }`}
            aria-hidden="true"
          />
          <div className="min-w-0">
            <h3 className="text-xs font-semibold text-primary">
              {record.status === "failed"
                ? locale === "hi"
                  ? "व्यवसाय खोज विफल रही"
                  : "Discovery failed"
                : t.search.summarySavedTitle}
            </h3>
            <p className="mt-0.5 text-[11px] leading-relaxed text-slate-700">
              {record.status_message}
            </p>
          </div>
        </div>
        <Badge
          variant={
            record.status === "completed"
              ? "success"
              : record.status === "failed"
                ? "destructive"
                : "warning"
          }
          className="shrink-0 capitalize"
        >
          {record.status}
        </Badge>
      </div>

      <dl className="grid grid-cols-2 gap-2.5 rounded-lg border border-blue-100 bg-white/95 p-3 text-[11px]">
        <div className="col-span-2">
          <dt className="text-muted-foreground">{t.search.summaryId}</dt>
          <dd className="break-all font-mono font-semibold text-foreground">
            {record.id}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">{t.search.summaryStatus}</dt>
          <dd className="font-semibold capitalize text-foreground">
            {record.status}
            {typeof record.progress_percent === "number" ? ` (${record.progress_percent}%)` : ""}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">{t.search.summaryProvider}</dt>
          <dd className="font-semibold capitalize text-amber-800">
            {record.provider_status}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">{t.search.summaryMode}</dt>
          <dd className="font-semibold text-foreground">
            {modeLabel}
            {record.classified_business_type && record.business_type === "auto" ? (
              <span className="ml-1 font-normal uppercase text-muted-foreground">
                → {record.classified_business_type}
              </span>
            ) : null}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">{t.search.summaryScope}</dt>
          <dd className="font-semibold text-foreground">{scopeLabel}</dd>
        </div>
        {record.targeting_mode === "radius" &&
        record.latitude !== null &&
        record.longitude !== null &&
        record.radius_km !== null ? (
          <>
            <div>
              <dt className="text-muted-foreground">{t.search.summaryCenter}</dt>
              <dd className="font-mono font-medium text-foreground">
                {formatCoordinate(record.latitude)}, {formatCoordinate(record.longitude)}
              </dd>
            </div>
            <div>
              <dt className="text-muted-foreground">{t.search.summaryRadius}</dt>
              <dd className="font-semibold text-foreground tabular-nums">
                {record.radius_km} {t.common.km}
                {areaKm2 !== null ? (
                  <span className="ml-1 font-normal text-muted-foreground">
                    (≈ {formatAreaKm2(areaKm2)} {t.common.kmSq})
                  </span>
                ) : null}
              </dd>
            </div>
          </>
        ) : record.location ? (
          <div className="col-span-2">
            <dt className="text-muted-foreground">{t.search.summaryLocation}</dt>
            <dd className="font-semibold text-foreground">
              {record.location.name}{" "}
              <span className="font-normal text-muted-foreground">
                ({record.location.location_type} · {t.search.history.boundaryPending})
              </span>
            </dd>
          </div>
        ) : null}
        {record.related_keywords && record.related_keywords.length > 0 ? (
          <div className="col-span-2">
            <dt className="text-muted-foreground">
              {locale === "hi" ? "संबंधित कीवर्ड" : "Related keywords"}
            </dt>
            <dd className="mt-1 flex flex-wrap gap-1">
              {record.related_keywords.map((kw) => (
                <Badge key={kw} variant="outline" className="text-[10px] font-normal">
                  {kw}
                </Badge>
              ))}
            </dd>
          </div>
        ) : null}
        <div>
          <dt className="text-muted-foreground">
            {locale === "hi" ? "मिले व्यवसाय" : "Businesses found"}
          </dt>
          <dd className="font-semibold text-foreground tabular-nums">
            {record.competitors_count}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">
            {locale === "hi" ? "डिमांड मेट्रिक्स" : "Keyword Volume"}
          </dt>
          <dd className="font-semibold text-foreground">
            {record.metrics_available
              ? locale === "hi"
                ? "उपलब्ध"
                : "Available"
              : record.keyword_provider_message ||
                (locale === "hi"
                  ? "कीवर्ड वॉल्यूम प्रदाता कॉन्फ़िगर नहीं है"
                  : "Keyword volume provider not configured")}
          </dd>
        </div>
      </dl>

      {runError ? (
        <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[11px] text-red-900">
          {runError}
        </p>
      ) : null}

      <div className="flex flex-wrap items-center justify-end gap-2">
        {onRunAnalysis ? (
          <Button
            type="button"
            size="sm"
            onClick={onRunAnalysis}
            disabled={isRunning}
          >
            {isRunning ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                <span>{locale === "hi" ? "विश्लेषण चल रहा है…" : "Running providers…"}</span>
              </>
            ) : (
              <>
                <Play className="h-3.5 w-3.5" aria-hidden="true" />
                <span>
                  {record.status === "failed"
                    ? locale === "hi"
                      ? "पुनः प्रयास करें"
                      : "Retry Discovery"
                    : record.status === "completed"
                      ? locale === "hi"
                        ? "पुनः विश्लेषण चलाएँ"
                        : "Re-run Discovery"
                      : locale === "hi"
                        ? "डेटा प्रोवाइडर चलाएँ"
                        : "Run Discovery"}
                </span>
              </>
            )}
          </Button>
        ) : null}
        <Button asChild size="sm" variant="outline" className="bg-white">
          <Link href={`/search-history?id=${encodeURIComponent(record.id)}`}>
            <span>{t.search.viewInHistory}</span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </Button>
      </div>
    </div>
  );
}
