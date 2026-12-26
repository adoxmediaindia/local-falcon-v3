"use client";

import React, { useCallback, useMemo, useState } from "react";
import { AlertCircle, Loader2, Search } from "lucide-react";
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
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { MAP_CONFIG } from "@/config/map";
import { useLanguage } from "@/hooks/use-language";
import {
  ApiHttpError,
  ApiNotConfiguredError,
  isBackendConfigured,
} from "@/lib/api-client";
import {
  buildGeodesicCircle,
  clampRadiusKm,
  formatCoordinate,
  getCircleAreaKm2,
} from "@/lib/geo";
import { buildCreateSearchPayload } from "@/lib/search-validation";
import { apiServices, type SearchRecordResponse } from "@/services/api";
import type { GeocodingResult } from "@/services/geocoding";
import type {
  AdministrativeLevel,
  BusinessMode,
  GeoPoint,
  TargetingScopeType,
} from "@/types/domain";
import { BusinessModeToggle } from "./components/business-mode-toggle";
import { LocationSearchInput } from "./components/location-search-input";
import { RadiusControl } from "./components/radius-control";
import { SearchSummaryCard } from "./components/search-summary-card";
import { TargetingScopeControl } from "./components/targeting-scope-control";
import { CoverageMap } from "./map/coverage-map";
import { MapErrorBoundary } from "./map/map-error-boundary";

export function NewSearchView() {
  const { locale, t } = useLanguage();
  const { refreshSession } = useAuth();

  const [keyword, setKeyword] = useState("");
  const [category, setCategory] = useState("");
  const [businessMode, setBusinessMode] = useState<BusinessMode>("auto");
  const [targetingScope, setTargetingScope] = useState<TargetingScopeType>("radius");
  const [adminLevel, setAdminLevel] = useState<AdministrativeLevel>("district");
  const [adminLocationName, setAdminLocationName] = useState("");

  const [fieldErrors, setFieldErrors] = useState<{
    keyword?: string;
    radiusKm?: string;
    adminLocationName?: string;
    coordinates?: string;
  }>({});

  const [center, setCenter] = useState<GeoPoint>(MAP_CONFIG.defaultCenter);
  const [locationLabel, setLocationLabel] = useState<string>(
    MAP_CONFIG.defaultCenterLabel
  );
  const [radiusKm, setRadiusKm] = useState<number>(MAP_CONFIG.defaultRadiusKm);

  const [flyToSignal, setFlyToSignal] = useState(0);

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isRunningProviders, setIsRunningProviders] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [createdSearch, setCreatedSearch] = useState<SearchRecordResponse | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const handleRunAnalysis = useCallback(async () => {
    if (!createdSearch) return;
    setIsRunningProviders(true);
    setRunError(null);
    try {
      let updated: SearchRecordResponse;
      try {
        updated = await apiServices.search.runSearch(createdSearch.id, {
          analyze_websites: true,
          max_businesses: 20,
          max_website_checks: 5,
        });
      } catch (err) {
        if (err instanceof ApiHttpError && err.status === 401) {
          const refreshed = await refreshSession();
          if (!refreshed) throw err;
          updated = await apiServices.search.runSearch(createdSearch.id, {
            analyze_websites: true,
            max_businesses: 20,
            max_website_checks: 5,
          });
        } else {
          throw err;
        }
      }
      setCreatedSearch(updated);
    } catch (err) {
      setRunError(err instanceof Error ? err.message : t.search.summaryErrorTitle);
    } finally {
      setIsRunningProviders(false);
    }
  }, [createdSearch, refreshSession, t.search.summaryErrorTitle]);

  const areaKm2 = useMemo(() => {
    const circle = buildGeodesicCircle(center, radiusKm);
    return getCircleAreaKm2(circle);
  }, [center, radiusKm]);

  const handleSelectLocation = useCallback(
    (result: GeocodingResult) => {
      if (targetingScope === "administrative") {
        setAdminLocationName(result.secondaryLabel || result.label.split(",")[0] || result.label);
        setFieldErrors((prev) => ({ ...prev, adminLocationName: undefined }));
      }
      setCenter(result.point);
      setLocationLabel(result.label);
      setFlyToSignal((prev) => prev + 1);
    },
    [targetingScope]
  );

  const handleMarkerCenterChange = useCallback((nextPoint: GeoPoint) => {
    setCenter(nextPoint);
    setLocationLabel(
      `${formatCoordinate(nextPoint.lat)}, ${formatCoordinate(nextPoint.lng)}`
    );
  }, []);

  const handleRadiusChange = useCallback((nextKm: number) => {
    setRadiusKm(clampRadiusKm(nextKm));
    setFieldErrors((prev) => ({ ...prev, radiusKm: undefined }));
  }, []);

  const handleResetCenter = useCallback(() => {
    setCenter(MAP_CONFIG.defaultCenter);
    setLocationLabel(MAP_CONFIG.defaultCenterLabel);
    setRadiusKm(MAP_CONFIG.defaultRadiusKm);
    setFlyToSignal((prev) => prev + 1);
  }, []);

  const handleAnalyse = async (event: React.FormEvent) => {
    event.preventDefault();
    setSubmitError(null);
    setCreatedSearch(null);

    const validated = buildCreateSearchPayload({
      keyword,
      category,
      businessType: businessMode,
      targetingMode: targetingScope,
      language: locale,
      center,
      radiusKm,
      adminLevel,
      adminLocationName,
    });

    if (!validated.ok) {
      setFieldErrors(validated.fieldErrors);
      return;
    }

    setFieldErrors({});
    setIsSubmitting(true);

    try {
      let record: SearchRecordResponse;
      try {
        record = await apiServices.search.createSearch(validated.payload);
      } catch (err) {
        if (err instanceof ApiHttpError && err.status === 401) {
          const refreshedUser = await refreshSession();
          if (!refreshedUser) throw err;
          record = await apiServices.search.createSearch(validated.payload);
        } else {
          throw err;
        }
      }
      setCreatedSearch(record);
    } catch (error) {
      if (error instanceof ApiNotConfiguredError) {
        setSubmitError(t.search.backendNoticeDesc);
      } else if (error instanceof ApiHttpError) {
        setSubmitError(error.message);
      } else {
        setSubmitError(
          error instanceof Error ? error.message : t.search.summaryErrorTitle
        );
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={t.search.title}
        subtitle={t.search.subtitle}
        badge={
          <Badge variant="outline">
            {isBackendConfigured() ? t.common.configured : t.common.awaitingBackend}
          </Badge>
        }
      />

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        {/* Left control panel */}
        <div className="space-y-4 xl:col-span-5 2xl:col-span-4">
          <Card>
            <CardHeader>
              <CardTitle>{t.search.formTitle}</CardTitle>
              <CardDescription>{t.search.formDesc}</CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleAnalyse} className="space-y-5" noValidate>
                {/* Business keyword */}
                <div className="space-y-2">
                  <Label htmlFor="business-keyword-input">
                    {t.search.keywordLabel}
                  </Label>
                  <Input
                    id="business-keyword-input"
                    type="text"
                    value={keyword}
                    onChange={(e) => {
                      setKeyword(e.target.value);
                      if (fieldErrors.keyword) {
                        setFieldErrors((prev) => ({ ...prev, keyword: undefined }));
                      }
                    }}
                    placeholder={t.search.keywordPlaceholder}
                    aria-invalid={Boolean(fieldErrors.keyword)}
                    aria-describedby="keyword-helper"
                    required
                  />
                  {fieldErrors.keyword ? (
                    <p role="alert" className="text-[11px] font-medium text-red-700">
                      {fieldErrors.keyword}
                    </p>
                  ) : (
                    <p id="keyword-helper" className="text-[11px] text-muted-foreground">
                      {t.search.keywordHelper}
                    </p>
                  )}
                </div>

                {/* Optional category */}
                <div className="space-y-2">
                  <Label htmlFor="business-category-input">
                    {t.search.categoryLabel}
                  </Label>
                  <Input
                    id="business-category-input"
                    type="text"
                    value={category}
                    onChange={(e) => setCategory(e.target.value)}
                    placeholder={t.search.categoryPlaceholder}
                  />
                </div>

                {/* Auto / Manual B2B / B2C */}
                <BusinessModeToggle value={businessMode} onChange={setBusinessMode} />

                {/* Location search (geocoding provider abstraction) */}
                <LocationSearchInput onSelectLocation={handleSelectLocation} />

                {/* Targeting scope: Radius vs Administrative boundary */}
                <TargetingScopeControl
                  scope={targetingScope}
                  adminLevel={adminLevel}
                  adminLocationName={adminLocationName}
                  adminLocationError={fieldErrors.adminLocationName}
                  onScopeChange={(nextScope) => {
                    setTargetingScope(nextScope);
                    setFieldErrors({});
                  }}
                  onAdminLevelChange={(nextLevel) => {
                    setAdminLevel(nextLevel);
                    if (nextLevel === "country" && !adminLocationName.trim()) {
                      setAdminLocationName("India");
                    }
                    setFieldErrors((prev) => ({ ...prev, adminLocationName: undefined }));
                  }}
                  onAdminLocationNameChange={(name) => {
                    setAdminLocationName(name);
                    if (fieldErrors.adminLocationName) {
                      setFieldErrors((prev) => ({
                        ...prev,
                        adminLocationName: undefined,
                      }));
                    }
                  }}
                />

                {/* Radius controls (hidden for administrative targeting) */}
                {targetingScope === "radius" ? (
                  <>
                    <RadiusControl
                      value={radiusKm}
                      areaKm2={areaKm2}
                      onChange={handleRadiusChange}
                    />

                    {/* Coordinates readout (only shown for radius targeting) */}
                    <div className="grid grid-cols-2 gap-3 rounded-lg border border-border bg-card px-3 py-2.5 text-xs">
                      <div>
                        <div className="text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">
                          {t.search.latitude}
                        </div>
                        <div className="mt-0.5 font-mono font-medium text-foreground">
                          {formatCoordinate(center.lat, 6)}
                        </div>
                      </div>
                      <div>
                        <div className="text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">
                          {t.search.longitude}
                        </div>
                        <div className="mt-0.5 font-mono font-medium text-foreground">
                          {formatCoordinate(center.lng, 6)}
                        </div>
                      </div>
                    </div>
                  </>
                ) : null}

                {/* Submit error */}
                {submitError ? (
                  <div
                    role="alert"
                    className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-900"
                  >
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-700" aria-hidden="true" />
                    <div>
                      <div className="font-semibold">{t.search.summaryErrorTitle}</div>
                      <p className="mt-0.5 leading-relaxed">{submitError}</p>
                    </div>
                  </div>
                ) : null}

                {/* Analyse action */}
                <Button
                  type="submit"
                  size="lg"
                  className="w-full"
                  disabled={isSubmitting}
                >
                  {isSubmitting ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      <span>{t.search.analysing}</span>
                    </>
                  ) : (
                    <>
                      <Search className="h-4 w-4" aria-hidden="true" />
                      <span>{t.search.analyseButton}</span>
                    </>
                  )}
                </Button>
              </form>
            </CardContent>
          </Card>

          {createdSearch ? (
            <SearchSummaryCard
              record={createdSearch}
              areaKm2={createdSearch.targeting_mode === "radius" ? areaKm2 : null}
              onRunAnalysis={handleRunAnalysis}
              isRunning={isRunningProviders}
              runError={runError}
            />
          ) : null}
        </div>

        {/* Right interactive MapLibre canvas */}
        <div className="xl:col-span-7 2xl:col-span-8">
          <MapErrorBoundary
            title={t.search.mapErrorTitle}
            description={t.search.mapErrorDesc}
            retryLabel={t.common.retry}
          >
            <CoverageMap
              center={center}
              radiusKm={radiusKm}
              targetingScope={targetingScope}
              locationLabel={
                targetingScope === "administrative"
                  ? adminLocationName.trim() || t.search.scopeAdministrative
                  : locationLabel
              }
              onCenterChange={handleMarkerCenterChange}
              onResetCenter={handleResetCenter}
              flyToSignal={flyToSignal}
              fitSignal={0}
            />
          </MapErrorBoundary>
        </div>
      </div>
    </div>
  );
}
